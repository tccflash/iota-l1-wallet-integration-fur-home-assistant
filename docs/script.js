{
  const $ = (id) => document.getElementById(id);
  const PRICES = { IOTA: 0.0224, SUI: 0.52 }; // example prices, not live
  const YEAR = 365 * 86400;
  let ends = 0, total = 0;

  const num = (value, digits = 9) => value.toLocaleString("de-DE", { maximumFractionDigits: digits });
  const eur = (value) =>
    value.toLocaleString("de-DE", value < 0.01 ? { maximumSignificantDigits: 3 } : { maximumFractionDigits: 4 });
  const clock = (seconds) => {
    const s = Math.ceil(seconds), h = Math.floor(s / 3600);
    const pad = (n) => String(n).padStart(2, "0");
    return (h ? h + ":" : "") + pad(Math.floor((s % 3600) / 60)) + ":" + pad(s % 60);
  };
  const time = (seconds) => {
    if (seconds < 60) return `${num(seconds, 2)} ${seconds === 1 ? "Sekunde" : "Sekunden"}`;
    return `${clock(seconds)} ${seconds < 3600 ? "Minuten" : "Stunden"}`;
  };

  const coin = () => $("net").value;
  const price = () => PRICES[coin()];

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
      $(id).setCustomValidity(ok ? "" : "Bitte eine Zahl eingeben, zum Beispiel 0,0001");
      valid &&= ok;
    }
    const seconds = valid && bought(false);
    $("rule").textContent = !valid
      ? "Bitte in jedes Feld eine gültige Zahl eintragen."
      : seconds
        ? `${num(value("pay"))} ${coin()} ergibt ${time(seconds)} Laufzeit.`
        : `${num(value("pay"))} ${coin()} liegt unter dem Mindestbetrag.`;
  };

  const draw = () => {
    const left = Math.max(0, (ends - Date.now()) / 1000);
    document.querySelector(".demo").classList.toggle("live", left > 0);
    $("state").textContent = left > 0 ? "Steckdose an" : "Steckdose aus";
    $("clock").textContent = clock(left);
  };

  // Another network is another wallet: with its own coin, timer and income.
  const restart = () => {
    ends = total = 0;
    $("coin").textContent = coin();
    document.querySelector("[data-coin]").textContent = coin();
    $("price").textContent = `1 ${coin()} = ${eur(price())} €`;
    $("sum").textContent = `0 ${coin()}`;
    $("note").textContent = "Sende eine Testzahlung.";
    check();
    draw();
  };
  const reset = () => {
    $("form").reset();
    restart();
  };
  const examples = () => {
    const euro = $("cur").value === "eur";
    $("rate").value = euro ? "0,1" : "1";
    $("pay").value = !euro ? "1" : coin() === "SUI" ? "0,2" : "5";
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
    $("sum").textContent = `${num(total)} ${coin()} (${eur(total * price())} €)`;
    let result = "Unter dem Mindestbetrag, kein Timer.";
    if (seconds) {
      ends = Math.min((running ? ends : Date.now()) + seconds * 1000, Date.now() + YEAR * 1000);
      result = `Timer 1 ${running ? "verlängert um" : "gestartet für"} ${time(seconds)}.`;
    }
    $("note").textContent = `${num(paid)} ${coin()} (${eur(paid * price())} €) erhalten. ${result}`;
    draw();
  });

  document.querySelectorAll("[data-copy]").forEach((button) => {
    const label = button.textContent;
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($(button.dataset.copy).textContent);
        button.textContent = "Kopiert";
      } catch {
        getSelection().selectAllChildren($(button.dataset.copy));
        button.textContent = "Markiert, jetzt kopieren";
      }
      setTimeout(() => (button.textContent = label), 2000);
    });
  });

  reset(); // browsers may restore old entries when the page is loaded again
  setInterval(draw, 250);
}
