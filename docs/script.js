{
  const $ = (id) => document.getElementById(id);
  const PRICES = { IOTA: 0.0224, SUI: 0.52, SOL: 55, XRP: 0.71 }; // example prices, not live
  const YEAR = 365 * 86400;
  const lang = document.documentElement.lang;
  const texts = JSON.parse($("texts").textContent);
  const say = (key, values = {}) => texts[key].replace(/{(\w+)}/g, (_, name) => values[name]);
  let ends = 0, total = 0;

  const num = (value, digits = 9) => value.toLocaleString(lang, { maximumFractionDigits: digits });
  const eur = (value) =>
    value.toLocaleString(lang, {
      style: "currency",
      currency: "EUR",
      ...(value > 0 && value < 0.01 ? { maximumSignificantDigits: 3 } : { maximumFractionDigits: 4 }),
    });
  const clock = (seconds) => {
    const s = Math.ceil(seconds), h = Math.floor(s / 3600);
    const pad = (n) => String(n).padStart(2, "0");
    return (h ? h + ":" : "") + pad(Math.floor((s % 3600) / 60)) + ":" + pad(s % 60);
  };
  const time = (seconds) => {
    if (seconds < 60) return say(seconds === 1 ? "second" : "seconds", { time: num(seconds, 2) });
    return say(seconds < 3600 ? "minutes" : "hours", { time: clock(seconds) });
  };

  const coin = () => $("net").value;
  const price = () => PRICES[coin()];
  const coins = (value) => `${num(value)} ${coin()}`;

  // Accepts "0,1234" as well as "0.1234". A number field would drop the comma in
  // browsers with another language and turn 0,5 into 5.
  const parse = (text) => {
    let t = text.replace(/\s/g, "");
    const decimal = t.lastIndexOf(",") > t.lastIndexOf(".") ? "," : ".";
    t = t.replaceAll(decimal === "," ? "." : ",", "").replace(decimal, ".");
    return /^(\d+\.?\d*|\.\d+)$/.test(t) ? Number(t) : NaN;
  };
  const value = (id) => parse($(id).value);

  // Running time of the payment, 0 if it is below the minimum. Same limits as the
  // integration: at least a second to start a timer, at most 365 days.
  const bought = (running) => {
    const worth = value("pay") * ($("cur").value === "eur" ? price() : 1);
    if (worth < value("min")) return 0;
    const seconds = (worth / value("rate")) * value("mins") * 60;
    return Math.min(Math.max(seconds, running ? 0 : 1), YEAR);
  };

  const check = () => {
    let valid = true;
    for (const id of ["rate", "mins", "min", "pay"]) {
      const ok = id === "min" ? value(id) >= 0 : value(id) > 0;
      $(id).setCustomValidity(ok ? "" : say("number", { example: num(0.0001) }));
      valid &&= ok;
    }
    const seconds = valid && bought(false);
    $("rule").textContent = !valid
      ? say("invalid")
      : seconds
        ? say("rule", { amount: coins(value("pay")), time: time(seconds) })
        : say("below", { amount: coins(value("pay")) });
  };

  const draw = () => {
    const left = Math.max(0, (ends - Date.now()) / 1000);
    document.querySelector(".demo").classList.toggle("live", left > 0);
    $("state").textContent = say(left > 0 ? "on" : "off");
    $("clock").textContent = clock(left);
  };

  // Another network is another wallet: with its own coin, timer and income.
  const restart = () => {
    ends = total = 0;
    $("coin").textContent = coin();
    document.querySelector("[data-coin]").textContent = coin();
    $("price").textContent = `${coins(1)} = ${eur(price())}`;
    $("sum").textContent = coins(0);
    $("note").textContent = say("send");
    check();
    draw();
  };
  const reset = () => {
    $("form").reset();
    restart();
  };
  const examples = () => {
    const euro = $("cur").value === "eur";
    $("rate").value = euro ? num(0.1) : "1";
    $("pay").value = !euro ? "1" : coin() === "IOTA" ? "5" : num(0.2);
    $("min").value = "0";
    check();
  };

  $("cur").addEventListener("change", examples);
  $("net").addEventListener("change", () => {
    examples();
    restart();
  });
  $("form").addEventListener("input", check);
  $("clear").addEventListener("click", reset);
  $("form").addEventListener("submit", (event) => {
    event.preventDefault();
    const paid = value("pay");
    const running = ends > Date.now();
    const seconds = bought(running);
    total += paid;
    $("sum").textContent = `${coins(total)} (${eur(total * price())})`;
    let result = say("no_timer");
    if (seconds) {
      ends = Math.min((running ? ends : Date.now()) + seconds * 1000, Date.now() + YEAR * 1000);
      result = say(running ? "extended" : "started", { time: time(seconds) });
    }
    $("note").textContent = `${say("received", { amount: coins(paid), value: eur(paid * price()) })} ${result}`;
    draw();
  });

  document.querySelectorAll("[data-copy]").forEach((button) => {
    const label = button.textContent;
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($(button.dataset.copy).textContent);
        button.textContent = say("copied");
      } catch {
        getSelection().selectAllChildren($(button.dataset.copy));
        button.textContent = say("marked");
      }
      setTimeout(() => (button.textContent = label), 2000);
    });
  });

  // Point to the visitor's language instead of forwarding, once at most: nobody gets
  // a page they did not ask for. Storage can be blocked, then the notice comes again.
  const chosen = () => {
    document.querySelectorAll(".hint").forEach((hint) => (hint.hidden = true));
    try {
      localStorage.setItem("language-chosen", "1");
    } catch {}
  };
  const asked = () => {
    try {
      return localStorage.getItem("language-chosen");
    } catch {}
  };
  const hints = [...document.querySelectorAll(".hint")];
  const offered = [lang, ...hints.map((hint) => hint.lang)];
  const wanted = navigator.languages.map((l) => l.slice(0, 2)).find((l) => offered.includes(l)) ?? "en";
  if (!asked()) hints.filter((hint) => hint.lang === wanted).forEach((hint) => (hint.hidden = false));
  document.querySelectorAll(".langs a, .hint a, .hint button").forEach((e) => e.addEventListener("click", chosen));

  reset(); // browsers may restore old entries when the page is loaded again
  setInterval(draw, 250);
}
