{
  const $ = (id) => document.getElementById(id);
  const PRICE = 0.0224; // example price, not live
  const num = (value, digits = 9) => value.toLocaleString("de-DE", { maximumFractionDigits: digits });
  const eur = (value) =>
    value.toLocaleString("de-DE", value < 0.01 ? { maximumSignificantDigits: 3 } : { maximumFractionDigits: 4 });
  // Accepts "0,1234" as well as "0.1234". A number field would drop the comma in
  // browsers with another language and turn 0,5 into 5.
  const parse = (text) => {
    let t = text.replace(/\s/g, "");
    const decimal = t.lastIndexOf(",") > t.lastIndexOf(".") ? "," : ".";
    t = t.replaceAll(decimal === "," ? "." : ",", "").replace(decimal, ".");
    return /^(\d+\.?\d*|\.\d+)$/.test(t) ? Number(t) : NaN;
  };
  const value = (id) => parse($(id).value);
  const FIELDS = ["rate", "mins", "min", "pay"];
  const check = () =>
    FIELDS.forEach((id) => {
      const ok = id === "min" ? value(id) >= 0 : value(id) > 0;
      $(id).setCustomValidity(ok ? "" : "Bitte eine Zahl eingeben, zum Beispiel 0,0001");
    });
  const span = (seconds) => {
    const s = Math.ceil(seconds), h = Math.floor(s / 3600);
    const pad = (n) => String(n).padStart(2, "0");
    return (h ? h + ":" : "") + pad(Math.floor((s % 3600) / 60)) + ":" + pad(s % 60);
  };
  const time = (seconds) =>
    seconds < 60 ? `${num(seconds, 2)} ${seconds === 1 ? "Sekunde" : "Sekunden"}` : span(seconds);
  let ends = 0, total = 0;

  const draw = () => {
    const left = Math.max(0, (ends - Date.now()) / 1000);
    document.querySelector(".demo").classList.toggle("live", left > 0);
    $("state").textContent = left > 0 ? "Steckdose an" : "Steckdose aus";
    $("clock").textContent = span(left);
  };

  $("cur").addEventListener("change", () => {
    $("rate").value = $("cur").value === "eur" ? "0,1" : 1;
    $("pay").value = $("cur").value === "eur" ? 5 : 1;
    $("min").value = 0;
    check();
  });

  $("form").addEventListener("input", check);
  $("form").addEventListener("submit", (event) => {
    event.preventDefault();
    const paid = value("pay");
    const euro = $("cur").value === "eur";
    const worth = euro ? paid * PRICE : paid;
    total += paid;
    $("sum").textContent = `${num(total)} IOTA (${eur(total * PRICE)} €)`;
    const got = `${num(paid)} IOTA (${eur(paid * PRICE)} €) erhalten.`;
    if (worth < value("min")) {
      $("note").textContent = `${got} Unter dem Mindestbetrag, kein Timer.`;
    } else {
      // Same limits as the integration: at least a second to start, at most 365 days.
      const running = ends > Date.now();
      const bought = (worth / value("rate")) * value("mins") * 60;
      const seconds = Math.min(Math.max(bought, running ? 0 : 1), 365 * 86400);
      ends = Math.min((running ? ends : Date.now()) + seconds * 1000, Date.now() + 365 * 86400000);
      $("note").textContent = `${got} Timer 1 ${running ? "verlängert um" : "gestartet für"} ${time(seconds)}.`;
    }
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
  setInterval(draw, 250);
}
