/* Dashboard card of Wallet2Home: choose an item, pay, see that it arrived. */

const TEXTS = {
  de: {
    description: "Artikel auswählen, per QR-Code bezahlen und die Zahlung sehen.",
    choose_wallet: "Wähle in den Einstellungen der Karte eine Wallet aus.",
    not_found: "Diese Wallet gibt es nicht mehr. Bitte die Karte anpassen.",
    loading: "Wallet wird geladen …",
    no_connection: "Wallet2Home antwortet nicht. Bitte Home Assistant neu starten.",
    no_items: "Noch keine Artikel. Lege sie auf der Seite der Integration über „Artikel hinzufügen“ an.",
    back: "Zurück",
    which: "Womit möchtest du bezahlen?",
    on: "auf {network}",
    fewer: "Weniger",
    more: "Mehr",
    pieces: "{count} Stück",
    exact: "Genau diesen Betrag an den Code senden",
    worth: "Entspricht {price}",
    no_price: "Gerade kein Kurs verfügbar",
    any: "Betrag selbst wählen und an den Code senden",
    rate: "{amount} = {time}",
    minimum: "Mindestens {amount}",
    qr: "QR-Code mit der Adresse der Wallet",
    waiting: "Warte auf Zahlung",
    offline: "Netzwerk nicht erreichbar. Zahlungen werden erst später erkannt.",
    paid: "Bezahlt",
    paid_item: "{item} für {amount}",
    received: "Zahlung erhalten",
    unlisted: "{amount} lässt sich keinem Artikel zuordnen.",
    not_chosen: "Die Auswahl kam nicht an. Bitte noch nichts bezahlen, sondern zurückgehen und neu wählen.",
    no_timer: "Für {amount} läuft kein Timer.",
    received_paused: "Wegen der Pause wurde für {amount} nichts gestartet.",
    paused: "Gerade nicht verfügbar",
    paused_text: "Bitte jetzt nichts bezahlen.",
    until: "läuft bis {time}",
    paid_amount: "Bezahlt: {amount}",
    again: "Weiteren Artikel bezahlen",
    again_open: "Weiter bezahlen",
    ms: "{count} ms", s: "{count} Sekunden", min: "{count} Minuten", h: "{count} Stunden",
    s1: "1 Sekunde", min1: "1 Minute", h1: "1 Stunde",
    wallets: "Wallets",
    wallets_help: "Bei mehreren Wallets stehen gleichnamige Artikel nur einmal in der Liste. Nach dem Antippen wählt man, womit man bezahlt.",
    title: "Titel",
    title_help: "Leer: der Name der Wallet.",
    items: "Artikel",
    items_help: "Leer: alle Artikel der Wallets.",
  },
  en: {
    description: "Choose an item, pay with a QR code and see the payment arrive.",
    choose_wallet: "Choose a wallet in the settings of this card.",
    not_found: "This wallet no longer exists. Please change the card.",
    loading: "Loading the wallet …",
    no_connection: "Wallet2Home does not answer. Please restart Home Assistant.",
    no_items: "No items yet. Add them on the page of the integration with \"Add item\".",
    back: "Back",
    which: "What would you like to pay with?",
    on: "on {network}",
    fewer: "Fewer",
    more: "More",
    pieces: "Quantity: {count}",
    exact: "Send exactly this amount to the code",
    worth: "Equals {price}",
    no_price: "No market price right now",
    any: "Choose the amount and send it to the code",
    rate: "{amount} = {time}",
    minimum: "At least {amount}",
    qr: "QR code with the address of the wallet",
    waiting: "Waiting for the payment",
    offline: "Network not reachable. Payments will be noticed later.",
    paid: "Paid",
    paid_item: "{item} for {amount}",
    received: "Payment received",
    unlisted: "{amount} cannot be assigned to an item.",
    not_chosen: "The choice did not arrive. Please do not pay yet, but go back and choose again.",
    no_timer: "No timer runs for {amount}.",
    received_paused: "Because of the pause, nothing was started for {amount}.",
    paused: "Not available right now",
    paused_text: "Please do not pay now.",
    until: "runs until {time}",
    paid_amount: "Paid: {amount}",
    again: "Pay for another item",
    again_open: "Pay again",
    ms: "{count} ms", s: "{count} seconds", min: "{count} minutes", h: "{count} hours",
    s1: "1 second", min1: "1 minute", h1: "1 hour",
    wallets: "Wallets",
    wallets_help: "With several wallets, items of the same name are listed once. After tapping one, you choose what to pay with.",
    title: "Title",
    title_help: "Empty: the name of the wallet.",
    items: "Items",
    items_help: "Empty: all items of the wallets.",
  },
};

const SHOW_PAID = 10_000;
const SHOW_PROBLEM = 20_000;
// Someone who walked away should not leave a QR code for the next one.
const SHOW_CODE = 300_000;
const RETRY = 5_000;
// Home Assistant has to know the choice before someone can have paid.
const CONFIRM = 3_000;
// A payment is still shown if the card was away for this long, for example during a restart.
const RECENT = 120_000;

// Names of the cards, by their settings. Kept in the browser as well.
const cardNames = new Map();
// Payments that were shown long enough. Outside of the card, because Home Assistant builds
// the dashboard anew after a restart, sometimes while the card shows a payment.
const done = new Set();

const NUMBER_LOCALES = {
  comma_decimal: "en-US",
  decimal_comma: "de",
  space_comma: "fr",
  quote_decimal: "de-CH",
  none: "en-US",
};

const textsFor = (hass) => TEXTS[(hass?.locale?.language || hass?.language || "en").split("-")[0]] || TEXTS.en;
const fill = (text, values) => text.replace(/{(\w+)}/g, (_, key) => values[key]);
const escape = (text) =>
  String(text).replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`);

const STYLE = `
:host { display: block; height: 100%; }
ha-card { height: 100%; box-sizing: border-box; padding: 16px; display: flex; flex-direction: column;
  color: var(--primary-text-color); overflow: auto; }
* { box-sizing: border-box; }
p, h2, h3 { margin: 0; }
button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer;
  -webkit-tap-highlight-color: transparent; }
button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
button:disabled { opacity: .35; cursor: default; }
header { display: flex; align-items: center; gap: 10px; min-height: 44px; margin-bottom: 12px; }
header ha-icon { color: var(--primary-color); flex: none; }
header button { width: 44px; height: 44px; margin: 0 -6px 0 -10px; flex: none; }
header button ha-icon { color: inherit; }
h2 { font-size: 20px; font-weight: 600; line-height: 1.25; overflow-wrap: anywhere; }
.net { margin-left: auto; font-size: 14px; color: var(--secondary-text-color); text-align: right; }
.list { display: grid; gap: 10px; }
.row { display: flex; align-items: center; gap: 14px; width: 100%; min-height: 68px; padding: 10px 14px;
  text-align: left; border: 1px solid var(--divider-color); border-radius: 12px; }
.row:hover { border-color: var(--primary-color); }
.row ha-icon { --mdc-icon-size: 28px; color: var(--primary-color); flex: none; }
.row span { flex: 1; min-width: 0; font-size: 17px; font-weight: 600; overflow-wrap: anywhere; }
.row small { display: block; font-size: 14px; font-weight: 400; color: var(--secondary-text-color); margin-top: 2px; }
.row em { font-style: normal; font-weight: 700; font-size: 17px; text-align: right; }
.row em.coins { font-weight: 500; font-size: 15px; color: var(--secondary-text-color); max-width: 45%; }
.lead { font-size: 17px; margin-bottom: 14px; }
.pay, .mid { flex: 1; display: flex; flex-direction: column; align-items: center; text-align: center; }
.pay img { width: min(100%, 280px); aspect-ratio: 1; border-radius: 12px; background: #fff; margin-bottom: 12px; }
.step { display: flex; align-items: center; gap: 18px; font-size: 17px; font-weight: 600; margin-bottom: 4px; }
.step button { width: 48px; height: 48px; border-radius: 50%; background: var(--soft); color: var(--primary-color); }
.price { font-size: 38px; font-weight: 700; line-height: 1.2; overflow-wrap: anywhere; }
.price.small { font-size: 24px; }
.sub { font-size: 16px; color: var(--secondary-text-color); margin-top: 4px; overflow-wrap: anywhere; }
.wait { width: 100%; margin-top: 18px; padding: 12px; border-radius: 10px; font-weight: 600; font-size: 15px;
  background: var(--soft); display: flex; align-items: center; justify-content: center; gap: 10px; }
.wait i { width: 10px; height: 10px; border-radius: 50%; background: var(--primary-color); flex: none; }
@media (prefers-reduced-motion: no-preference) {
  .wait i { animation: pulse 1.6s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: .25; } }
}
.wait.bad { background: none; border: 1px solid var(--warning-color, #ffa600); }
.wait.bad ha-icon { color: var(--warning-color, #ffa600); flex: none; }
.mid { justify-content: center; gap: 4px; padding: 20px 0; }
.sign { width: 120px; height: 120px; border-radius: 50%; display: grid; place-items: center; color: #fff;
  background: #1f8a4c; margin-bottom: 14px; }
.sign ha-icon { --mdc-icon-size: 68px; }
.sign.warn { background: #b45f06; }
h3 { font-size: 26px; font-weight: 700; line-height: 1.25; overflow-wrap: anywhere; }
.ring { position: relative; width: min(100%, 230px); aspect-ratio: 1; margin-bottom: 12px; }
.ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
.ring circle { fill: none; stroke-width: 12; stroke: var(--divider-color); }
.ring circle + circle { stroke: var(--primary-color); stroke-linecap: round; }
.ring div { position: absolute; inset: 0; display: grid; place-content: center; gap: 2px; }
.ring b { font-size: 42px; line-height: 1.1; font-variant-numeric: tabular-nums; }
.ring b.long { font-size: 32px; }
.ring small { font-size: 15px; color: var(--secondary-text-color); }
.wide { width: 100%; min-height: 48px; border-radius: 10px; background: var(--soft); font-weight: 600; font-size: 16px; margin-top: 14px; }
.timers { display: grid; gap: 8px; margin-bottom: 12px; }
.timers button { display: flex; align-items: center; gap: 10px; min-height: 48px; padding: 8px 14px; border-radius: 10px;
  background: var(--soft); font-size: 15px; text-align: left; overflow-wrap: anywhere; }
.timers ha-icon { color: var(--primary-color); flex: none; }
.timers b { margin-left: auto; font-variant-numeric: tabular-nums; }
.note { margin: auto; padding: 24px 8px; text-align: center; color: var(--secondary-text-color); font-size: 16px; }
`;

class Wallet2HomeCard extends HTMLElement {
  static getStubConfig(hass) {
    const entity = Object.values(hass.entities || {}).find(
      (entry) => entry.platform === "wallet2home" && entry.device_id
    );
    return { wallets: entity ? [entity.device_id] : [] };
  }

  static async getConfigForm() {
    const hass = document.querySelector("home-assistant")?.hass;
    const texts = textsFor(hass);
    let names = [];
    try {
      names = await hass.callWS({ type: "wallet2home/item_names" });
    } catch (err) {
      // Names can still be typed in.
    }
    return {
      schema: [
        { name: "wallets", required: true, selector: { device: { multiple: true, filter: { integration: "wallet2home" } } } },
        { name: "title", selector: { text: {} } },
        { name: "items", selector: { select: { multiple: true, custom_value: true, options: names } } },
      ],
      computeLabel: (field) => texts[field.name],
      computeHelper: (field) => texts[`${field.name}_help`],
    };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._view = { page: "list" };
    this._offset = 0;
    this._seen = new Set();
  }

  setConfig(config) {
    for (const key of ["wallets", "items"]) {
      if (config[key] && !Array.isArray(config[key])) throw new Error(`"${key}" must be a list`);
    }
    const before = JSON.stringify(this._config?.wallets);
    this._config = config;
    if (before !== JSON.stringify(config.wallets)) {
      this._wallets = undefined;
      this._view = { page: "list" };
      this._connect();
    }
    this._render();
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    if (hass.connection !== before?.connection) {
      if (this.isConnected) this._listen();
      this._connect();
    }
    if (hass.locale !== before?.locale || hass.language !== before?.language) this._render();
  }

  connectedCallback() {
    this._listen();
    this._connect();
    this._render();
  }

  disconnectedCallback() {
    this._listeningTo?.removeEventListener("ready", this._reconnect);
    this._listeningTo = undefined;
    this._disconnect();
    clearInterval(this._ticking);
    this._ticking = undefined;
    clearTimeout(this._leaving);
    this._view = { page: "list" };
    this._seen.clear();
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  /* Connection */

  _listen() {
    const connection = this._hass?.connection;
    if (connection === this._listeningTo) return;
    this._listeningTo?.removeEventListener("ready", this._reconnect);
    connection?.addEventListener("ready", this._reconnect);
    this._listeningTo = connection;
  }

  _reconnect = () => {
    // The old subscription went with the old connection.
    this._unsubscribe = undefined;
    this._connect();
  };

  _disconnect() {
    clearTimeout(this._retrying);
    this._attempt = undefined;
    this._unsubscribe?.()?.catch?.(() => {});
    this._unsubscribe = undefined;
  }

  async _connect() {
    this._disconnect();
    if (!this.isConnected || !this._hass || !this._config?.wallets?.length) return;
    const attempt = (this._attempt = {});
    try {
      const unsubscribe = await this._hass.connection.subscribeMessage(
        (message) => attempt === this._attempt && this._receive(message),
        { type: "wallet2home/subscribe", devices: this._config.wallets },
        // While Home Assistant starts, the integration is not there yet: try again here.
        { resubscribe: false }
      );
      if (attempt === this._attempt) this._unsubscribe = unsubscribe;
      else unsubscribe().catch(() => {});
    } catch (err) {
      if (attempt !== this._attempt) return;
      this._failed = true;
      this._retrying = setTimeout(() => this._connect(), RETRY);
      this._render();
    }
  }

  _receive({ now, wallets }) {
    this._failed = false;
    // The clock of a tablet can be wrong.
    this._offset = now * 1000 - Date.now();
    const before = this._wallets;
    this._wallets = wallets;
    const loaded = wallets.filter((wallet) => wallet?.loaded);
    let news;
    wallets.forEach((wallet, index) => {
      for (const payment of wallet?.payments || []) {
        if (this._seen.has(payment.id)) continue;
        this._seen.add(payment.id);
        const recent = now - payment.noticed < RECENT / 1000;
        // Someone else paid at another tablet, while somebody uses this one.
        const isOther = payment.card && payment.card !== this._id;
        if (isOther && this._view.page !== "list") continue;
        if (!recent || done.has(this._doneKey(payment)) || !this._concerns(payment)) continue;
        if (news) done.add(this._doneKey(news.payment));
        news = { payment, index };
      }
    });
    if (news) this._arrived(news, before?.[news.index], wallets[news.index]);
    else if (loaded.length) this._check();
    this._render();
  }

  /** Names this card to Home Assistant. A card that is built again keeps its name. */
  get _id() {
    const key = `wallet2home ${JSON.stringify(this._config)}`;
    let id = cardNames.get(key);
    try {
      id ||= sessionStorage.getItem(key);
    } catch (err) {
      // Not allowed in this browser.
    }
    if (!id) {
      id = Array.from({ length: 4 }, () => Math.random().toString(36).slice(2, 8)).join("-");
      try {
        sessionStorage.setItem(key, id);
      } catch (err) {
        // Then it lasts until the page is loaded again.
      }
    }
    cardNames.set(key, id);
    return id;
  }

  /** Tell Home Assistant what the next payment is for, or that nothing is chosen. */
  async _choose(view) {
    const option = view && this._find(view);
    if (view && !option?.item) return;
    const item = option && {
      device: this._config.wallets[option.index],
      id: option.item.id,
      coin: option.item.coin,
      quantity: view.count,
    };
    const sent = this._hass.callWS({ type: "wallet2home/choose", card: this._id, ...(item ? { item } : {}) });
    try {
      // Without a connection, there may never be an answer.
      await Promise.race([sent, new Promise((_, reject) => setTimeout(reject, CONFIRM))]);
    } catch (err) {
      if (view && view === this._view) {
        view.failed = true;
        this._render();
      }
    }
  }

  _find({ name, option }) {
    const options = name === undefined ? this._open() : this._products().get(name);
    return options?.find((one) => this._key(one) === option);
  }

  _doneKey(payment) {
    return `${payment.id} ${JSON.stringify(this._config)}`;
  }

  _concerns(payment) {
    return payment.name === null || !this._config.items?.length || this._config.items.includes(payment.name);
  }

  _arrived({ payment, index }, before, wallet) {
    // The payment does not say which timer it started, but only that one has changed.
    const changed = wallet.timers.filter(
      (one) => one.ends !== before?.timers?.find((other) => other.index === one.index)?.ends
    );
    const timer = !payment.fixed && changed.length === 1 && changed[0];
    if (payment.paused) this._show({ page: "result", payment, problem: true }, SHOW_PROBLEM);
    else if (timer) this._show({ page: "timer", wallet: index, timer: timer.index, payment });
    else this._show({ page: "result", payment, problem: payment.name === null, open: !wallet.items.length }, payment.name === null ? SHOW_PROBLEM : SHOW_PAID);
  }

  /* What is shown */

  _show(view, time) {
    clearTimeout(this._leaving);
    if (this._view.payment) done.add(this._doneKey(this._view.payment));
    const before = this._view;
    this._view = view;
    if (view.page === "pay") this._choose(view);
    // After a payment there is nothing to take back: it was used, or the amount was wrong.
    else if (before.page === "pay" && before.name !== undefined && !view.payment) this._choose();
    if (time) {
      this._leaving = setTimeout(() => {
        this._show({ page: "list" });
        this._render();
      }, time);
    }
  }

  _check() {
    // Leave a page whose item or timer is gone.
    const { page, name, wallet, timer } = this._view;
    if (page === "timer" && !this._findTimer(wallet, timer)) this._show({ page: "list" });
    if ((page === "choose" || page === "pay") && name !== undefined) {
      const options = this._products().get(name);
      if (!options || (page === "pay" && !options.some((o) => this._key(o) === this._view.option))) {
        this._show({ page: "list" });
      }
    }
  }

  _findTimer(wallet, index) {
    const timer = this._wallets?.[wallet]?.timers?.find((one) => one.index === index);
    return timer && this._left(timer) > 0 ? timer : undefined;
  }

  _left(timer) {
    return timer.ends * 1000 - Date.now() - this._offset;
  }

  _key({ index, item }) {
    // Without the amount, which can change with the market price.
    return item ? `${index} ${item.id} ${item.coin}` : `${index}`;
  }

  _usable() {
    return (this._wallets || [])
      .map((wallet, index) => ({ wallet, index }))
      .filter(({ wallet }) => wallet?.loaded && !wallet.paused);
  }

  /** Items by name, each with the ways to pay for it. */
  _products() {
    const products = new Map();
    const wanted = this._config.items;
    for (const { wallet, index } of this._usable()) {
      for (const item of wallet.items) {
        if (wanted?.length && !wanted.includes(item.name)) continue;
        if (!products.has(item.name)) products.set(item.name, []);
        products.get(item.name).push({ wallet, index, item });
      }
    }
    return products;
  }

  /** Wallets without a list, where any amount runs a timer. */
  _open() {
    if (this._config.items?.length || (this._wallets || []).some((wallet) => wallet?.items?.length)) return [];
    return this._usable().filter(({ wallet }) => wallet.rate);
  }

  /* Formats */

  _number(value, options = {}) {
    const format = this._hass?.locale?.number_format;
    const language = NUMBER_LOCALES[format] || (format === "system" ? undefined : this._hass?.locale?.language);
    return new Intl.NumberFormat(language, { maximumFractionDigits: 9, useGrouping: false, ...options }).format(value);
  }

  /** The price in euro or dollar, if the item has one. */
  _price(item, count = 1) {
    return item?.currency
      ? this._number(item.price * count, { style: "currency", currency: item.currency, currencyDisplay: "narrowSymbol", maximumFractionDigits: 2 })
      : "";
  }

  /** The price in euro or dollar, if it is the same for all. */
  _commonPrice(options) {
    const prices = new Set(options.map((one) => this._price(one.item)));
    return prices.size === 1 ? [...prices][0] : "";
  }

  _amount(value, coin) {
    return `${this._number(value)}\u00a0${coin}`;
  }

  _duration(count, unit) {
    if (unit === "s" && count % 60 === 0) [count, unit] = [count / 60, "min"];
    if (unit === "min" && count % 60 === 0) [count, unit] = [count / 60, "h"];
    const texts = this._texts;
    return (count === 1 && texts[`${unit}1`]) || fill(texts[unit], { count: this._number(count) });
  }

  _clock(ms) {
    const seconds = Math.max(0, Math.ceil(ms / 1000));
    const two = (value) => String(value).padStart(2, "0");
    const [h, m, s] = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60];
    return h ? `${h}:${two(m)}:${two(s)}` : `${two(m)}:${two(s)}`;
  }

  _time(ms) {
    const { time_format: format, language, time_zone: zone } = this._hass?.locale || {};
    const day = (value) => value.toLocaleDateString("en", { timeZone });
    const timeZone = zone === "server" ? this._hass.config.time_zone : undefined;
    const end = new Date(ms);
    return end.toLocaleString(format === "system" ? undefined : language, {
      hour: "numeric",
      minute: "2-digit",
      timeZone,
      ...(format === "12" || format === "24" ? { hourCycle: format === "12" ? "h12" : "h23" } : {}),
      ...(day(end) === day(new Date(Date.now() + this._offset)) ? {} : { day: "numeric", month: "numeric" }),
    });
  }

  /* Pages */

  _render() {
    if (!this._config || !this._hass) return;
    this._texts = textsFor(this._hass);
    const html = this._page();
    if (html !== this._html) {
      this._html = html;
      const focused = this.shadowRoot.activeElement?.dataset.do;
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card style="--soft: color-mix(in srgb, var(--primary-color) 12%, transparent)">${html}</ha-card>`;
      for (const button of this.shadowRoot.querySelectorAll("button")) {
        button.addEventListener("click", () => this._do(button.dataset));
        if (focused && button.dataset.do === focused) button.focus({ preventScroll: true });
      }
    }
    this._tick();
    const running = this.isConnected && this.shadowRoot.querySelector("[data-timer]");
    if (running && !this._ticking) this._ticking = setInterval(() => this._tick(), 1000);
    if (!running) {
      clearInterval(this._ticking);
      this._ticking = undefined;
    }
  }

  _tick() {
    for (const element of this.shadowRoot.querySelectorAll("[data-timer]")) {
      const [wallet, index] = element.dataset.timer.split(" ").map(Number);
      const timer = this._findTimer(wallet, index);
      if (!timer) {
        // Home Assistant does not report the end of a timer to the card.
        if (this._view.page === "timer") this._show({ page: "list" });
        this._render();
        return;
      }
      const left = this._left(timer);
      const clock = element.querySelector("b");
      clock.textContent = this._clock(left);
      clock.classList.toggle("long", left > 3_600_000);
      const ring = element.querySelector("circle + circle");
      ring?.setAttribute("stroke-dasharray", `${Math.min(1, left / 1000 / timer.seconds) * 100} 100`);
    }
  }

  _do({ do: action, name, option }) {
    const view = this._view;
    if (action === "item") {
      const options = this._products().get(name);
      if (options?.length === 1) this._pay(name, options[0]);
      else this._show({ page: "choose", name }, SHOW_CODE);
    } else if (action === "option") {
      const options = view.name === undefined ? this._open() : this._products().get(view.name);
      const chosen = options?.find((one) => this._key(one) === option);
      if (chosen) this._pay(view.name, chosen, true);
    } else if (action === "fewer" || action === "more") {
      const chosen = (view.name === undefined ? [] : this._products().get(view.name))?.find((one) => this._key(one) === view.option);
      const count = view.count + (action === "more" ? 1 : -1);
      this._show({ ...view, count, amount: chosen?.item.amount ?? view.amount }, SHOW_CODE);
    } else if (action === "timer") {
      const [wallet, timer] = option.split(" ").map(Number);
      this._show({ page: "timer", wallet, timer });
    } else if (action === "back" && view.page === "pay" && view.chosen && view.name !== undefined) {
      this._show({ page: "choose", name: view.name }, SHOW_CODE);
    } else {
      this._show({ page: "list" });
    }
    this._render();
  }

  _pay(name, option, chosen = false) {
    // The amount stays while someone types it in. It is valid for longer than this page.
    this._show({ page: "pay", name, option: this._key(option), chosen, count: 1, amount: option.item?.amount }, SHOW_CODE);
  }

  _header(title, { back = false, network = "" } = {}) {
    const start = back
      ? `<button data-do="back" aria-label="${this._texts.back}"><ha-icon icon="mdi:arrow-left"></ha-icon></button>`
      : `<ha-icon icon="mdi:wallet"></ha-icon>`;
    return `<header>${start}<h2>${escape(title)}</h2><span class="net">${escape(network)}</span></header>`;
  }

  _page() {
    const texts = this._texts;
    const wallets = this._wallets;
    const note = (text) => `<p class="note">${text}</p>`;
    if (!this._config.wallets?.length) return note(texts.choose_wallet);
    if (!wallets) return note(this._failed ? texts.no_connection : texts.loading);
    const existing = wallets.filter(Boolean);
    if (!existing.length) return note(texts.not_found);
    const loaded = existing.filter((wallet) => wallet.loaded);
    const title = this._config.title || existing[0].name;
    const networks = [...new Set(loaded.map((wallet) => wallet.network))];
    const header = this._header(title, { network: networks.length === 1 ? networks[0] : "" });
    if (!loaded.length) return header + note(texts.loading);

    const view = this._view;
    if (view.page === "result") return header + this._result(view);
    if (view.page === "timer" && this._findTimer(view.wallet, view.timer)) return header + this._timer(view);
    if (loaded.every((wallet) => wallet.paused)) {
      return `${header}${this._timers()}<div class="mid"><div class="sign warn"><ha-icon icon="mdi:pause"></ha-icon></div>
        <h3>${texts.paused}</h3><p class="sub">${texts.paused_text}</p></div>`;
    }

    const products = this._products();
    const open = this._open();
    const options = view.name === undefined ? open : products.get(view.name);
    if (view.page === "pay") {
      if (view.failed) return this._header(view.name ?? title, { back: true }) + note(texts.not_chosen);
      const option = options?.find((one) => this._key(one) === view.option);
      if (option) return this._code(view.name ?? title, option, view, true);
    }
    if (view.page === "choose" && options) {
      return this._header(view.name, { back: true, network: this._commonPrice(options) }) + this._choice(options);
    }
    if (products.size) return header + this._timers() + this._list(products);
    if (open.length === 1) return this._code(title, open[0], { count: 1 }, false);
    if (open.length) return header + this._timers() + this._choice(open);
    return header + this._timers() + note(texts.no_items);
  }

  _timers() {
    const rows = this._wallets.flatMap((wallet, index) =>
      (wallet?.timers || [])
        .filter((timer) => this._left(timer) > 0)
        .map((timer) => `<button data-do="timer" data-option="${index} ${timer.index}" data-timer="${index} ${timer.index}">
          <ha-icon icon="mdi:timer-outline"></ha-icon>${escape(timer.name)}<b></b></button>`)
    );
    return rows.length ? `<div class="timers">${rows.join("")}</div>` : "";
  }

  _list(products) {
    const rows = [...products].map(([name, options]) => {
      const { item } = options[0];
      const icon = options.map((one) => one.item.icon).find(Boolean) || (item.seconds ? "mdi:timer-outline" : "mdi:cart-outline");
      const details = item.description || (item.seconds ? this._duration(item.seconds, "s") : "");
      const common = this._commonPrice(options);
      const missing = options.every((one) => one.item.amount === null);
      const price = common || options.length === 1
        ? `<em>${escape(common || this._amount(item.amount, item.coin))}</em>`
        : `<em class="coins">${escape([...new Set(options.map((one) => one.item.coin))].join(", "))}</em>`;
      return `<button class="row" data-do="item" data-name="${escape(name)}" ${missing ? "disabled" : ""}><ha-icon icon="${escape(icon)}"></ha-icon>
        <span>${escape(name)}${details || missing ? `<small>${escape(missing ? this._texts.no_price : details)}</small>` : ""}</span>${price}</button>`;
    });
    return `<div class="list">${rows.join("")}</div>`;
  }

  _choice(options) {
    const rows = options.map((option) => {
      const { wallet, item } = option;
      const sameNetwork = options.some((one) => one.index !== option.index && one.wallet.network === wallet.network);
      const missing = item?.amount === null;
      const details = [
        missing && this._texts.no_price,
        fill(this._texts.on, { network: wallet.network }),
        sameNetwork && wallet.name,
        item?.description,
        item?.seconds && this._duration(item.seconds, "s"),
      ].filter(Boolean);
      return `<button class="row" data-do="option" data-option="${escape(this._key(option))}" ${missing ? "disabled" : ""}>
        <span>${escape(item && !missing ? this._amount(item.amount, item.coin) : item?.coin || wallet.coin)}<small>${escape(details.join(" · "))}</small></span>
        <ha-icon icon="mdi:chevron-right"></ha-icon></button>`;
    });
    return `<p class="lead">${this._texts.which}</p><div class="list">${rows.join("")}</div>`;
  }

  _code(title, { wallet, item }, { count, amount: shown }, back) {
    const texts = this._texts;
    let price;
    if (item) {
      const step = item.max_quantity > 1
        ? `<div class="step"><button data-do="fewer" aria-label="${texts.fewer}" ${count <= 1 ? "disabled" : ""}><ha-icon icon="mdi:minus"></ha-icon></button>
           <span aria-live="polite">${fill(texts.pieces, { count })}</span>
           <button data-do="more" aria-label="${texts.more}" ${count >= item.max_quantity ? "disabled" : ""}><ha-icon icon="mdi:plus"></ha-icon></button></div>`
        : "";
      const details = [item.description, item.seconds && this._duration(item.seconds * count, "s")].filter(Boolean);
      price = `${step}<p class="price">${escape(this._amount(shown * count, item.coin))}</p>
        ${item.currency ? `<p class="sub">${escape(fill(texts.worth, { price: this._price(item, count) }))}</p>` : ""}
        ${details.length ? `<p class="sub">${escape(details.join(" · "))}</p>` : ""}<p class="sub">${texts.exact}</p>`;
    } else {
      const { amount, currency, time, unit, minimum } = wallet.rate;
      price = `<p class="price small">${escape(fill(texts.rate, { amount: this._amount(amount, currency), time: this._duration(time, unit) }))}</p>
        ${minimum ? `<p class="sub">${escape(fill(texts.minimum, { amount: this._amount(minimum, currency) }))}</p>` : ""}
        <p class="sub">${texts.any}</p>`;
    }
    const state = wallet.online
      ? `<p class="wait"><i></i>${texts.waiting}</p>`
      : `<p class="wait bad"><ha-icon icon="mdi:alert-outline"></ha-icon>${texts.offline}</p>`;
    return `${this._header(title, { back, network: wallet.network })}${back ? "" : this._timers()}
      <div class="pay"><img src="${escape(wallet.qr_code)}" alt="${texts.qr}">${price}${state}</div>`;
  }

  _result({ payment, problem, open }) {
    const texts = this._texts;
    const amount = this._amount(payment.amount, payment.coin);
    const item = payment.quantity > 1 ? `${payment.quantity} × ${payment.name}` : payment.name;
    const text = payment.paused
      ? fill(texts.received_paused, { amount })
      : problem
        ? fill(open ? texts.no_timer : texts.unlisted, { amount })
        : fill(texts.paid_item, { item, amount });
    return `<div class="mid" role="status"><div class="sign ${problem ? "warn" : ""}"><ha-icon icon="mdi:${problem ? "exclamation-thick" : "check-bold"}"></ha-icon></div>
      <h3>${problem ? texts.received : texts.paid}</h3><p class="sub">${escape(text)}</p></div>
      <button class="wide" data-do="list">${this._again()}</button>`;
  }

  _timer({ wallet, timer: index, payment }) {
    const texts = this._texts;
    const timer = this._findTimer(wallet, index);
    const name = payment?.name
      ? payment.quantity > 1 ? `${payment.quantity} × ${payment.name}` : payment.name
      : timer.name;
    return `<div class="mid"><div class="ring" data-timer="${wallet} ${index}">
        <svg viewBox="0 0 200 200" aria-hidden="true"><circle cx="100" cy="100" r="90"/><circle cx="100" cy="100" r="90" pathLength="100"/></svg>
        <div role="timer"><b></b><small>${escape(fill(texts.until, { time: this._time(timer.ends * 1000) }))}</small></div></div>
      <h3>${escape(name)}</h3>
      ${payment ? `<p class="sub" role="status">${escape(fill(texts.paid_amount, { amount: this._amount(payment.amount, payment.coin) }))}</p>` : ""}</div>
      <button class="wide" data-do="list">${this._again()}</button>`;
  }

  _again() {
    if (this._products().size) return this._texts.again;
    return this._open().length ? this._texts.again_open : this._texts.back;
  }
}

if (!customElements.get("wallet2home-card")) {
  customElements.define("wallet2home-card", Wallet2HomeCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "wallet2home-card",
    name: "Wallet2Home",
    description: textsFor(document.querySelector("home-assistant")?.hass || { language: navigator.language }).description,
    preview: true,
    documentationURL: "https://github.com/tccflash/wallet2home",
  });
}
