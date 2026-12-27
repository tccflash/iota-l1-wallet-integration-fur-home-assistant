{
  const $ = (id) => document.getElementById(id);
  const PRICE = 0.0224; // example price, not live
  const num = (value, digits = 4) => value.toLocaleString("de-DE", { maximumFractionDigits: digits });
  const span = (seconds) => {
    const s = Math.ceil(seconds), h = Math.floor(s / 3600);
    const pad = (n) => String(n).padStart(2, "0");
    return (h ? h + ":" : "") + pad(Math.floor((s % 3600) / 60)) + ":" + pad(s % 60);
  };
  let ends = 0, total = 0;

  const draw = () => {
    const left = Math.max(0, (ends - Date.now()) / 1000);
    document.querySelector(".demo").classList.toggle("live", left > 0);
    $("state").textContent = left > 0 ? "Steckdose an" : "Steckdose aus";
    $("clock").textContent = span(left);
  };

  $("cur").addEventListener("change", () => {
    $("rate").value = $("cur").value === "eur" ? 0.1 : 1;
    $("pay").value = $("cur").value === "eur" ? 5 : 1;
    $("min").value = 0;
  });

  $("form").addEventListener("submit", (event) => {
    event.preventDefault();
    const paid = $("pay").valueAsNumber;
    const euro = $("cur").value === "eur";
    const value = euro ? paid * PRICE : paid;
    total += paid;
    $("sum").textContent = `${num(total)} IOTA (${num(total * PRICE)} €)`;
    const got = `${num(paid)} IOTA (${num(paid * PRICE)} €) erhalten.`;
    if (value < $("min").valueAsNumber) {
      $("note").textContent = `${got} Unter dem Mindestbetrag, kein Timer.`;
    } else {
      // Same limit as the integration: a timer runs for at most 365 days.
      const seconds = Math.min((value / $("rate").valueAsNumber) * $("mins").valueAsNumber * 60, 365 * 86400);
      const running = ends > Date.now();
      ends = Math.min((running ? ends : Date.now()) + seconds * 1000, Date.now() + 365 * 86400000);
      $("note").textContent = `${got} Timer 1 ${running ? "verlängert um" : "gestartet für"} ${span(seconds)}.`;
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
