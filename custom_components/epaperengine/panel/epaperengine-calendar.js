/**
 * ePaperEngine — the calendar page on a phone or a Mac [P63].
 *
 * The same picture the wall would show, full screen, whatever hangs on the wall
 * right now. A page with an address of its own (/epaperengine-calendar) rather
 * than a pop-up of the card: the card's button, the sidebar entry and an icon on
 * a phone's home screen all lead here.
 *
 * It opens with the picture drawn last and swaps in a fresh one when the add-on
 * has finished. Drawing never touches the wall.
 *
 * The same page also works without Home Assistant around it [P65]: behind the
 * secret address of picture_link.py, for the web view of a phone shortcut. That
 * window brings its own X and never rotates, so the turn button does the work.
 * There is no hass then: picture and texts come inside the page, because the
 * shortcut may pass on its text without its address.
 *
 * The picture sits in a modal dialog because the browser paints that above
 * everything else, Home Assistant's own sidebar and header included.
 */

const APP_NAME = "ePaperEngine";
// Where the X leads. Written by the card (epaperengine-card.js), same two keys
// as the panel reads.
const RETURN_KEY = "epaperengine:return";
const DASHBOARD_KEY = "epaperengine:dashboard";
const TURN_KEY = "epaperengine-calendar-turned";
const REDRAW_MS = 15 * 60 * 1000; // same rhythm as the wall's timed net
const STALE_MS = 60 * 1000; // coming back to the page after this long redraws
const MAX_ZOOM = 6;
const RATIO = 2560 / 1440;

const I18N_URL = "/epaperengine_i18n"; // const.py I18N_STATIC_URL
const VERSION = (() => {
  try {
    return new URL(import.meta.url).searchParams.get("v") || "0";
  } catch (e) {
    return "0";
  }
})();
// Enough to stay usable when no catalog can be fetched.
const I18N_EMERGENCY = {
  "calview.close": "Close",
  "calview.turn": "Rotate picture",
  "calview.fullscreen": "Full screen",
  "calview.as_of": "As of {time}",
  "calview.drawing": "Drawing…",
  "calview.failed": "Could not draw a fresh picture: {msg}",
  "calview.sources_failed": "Not answering: {names}",
};

async function catalog(lang) {
  try {
    const r = await fetch(`${I18N_URL}/${lang}.json?v=${encodeURIComponent(VERSION)}`);
    return r.ok ? await r.json() : {};
  } catch (e) {
    return {};
  }
}

const clamp = (value, limit) => Math.min(Math.max(value, -limit), limit);

class EPaperEngineCalendar extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._alone = null; // { language, texts, at, picture } behind the secret address
    this._cat = null;
    this._drawnAt = 0;
    this._idleTimer = null;
    this._busy = false;
    this._error = "";
    this._note = "";
    this._at = null;
    this._zoom = 1;
    this._x = 0;
    this._y = 0;
    this._pointers = new Map();
    this._lastTap = null;
    this._turned = false;
    try {
      this._turned = localStorage.getItem(TURN_KEY) === "1";
    } catch (err) {
      /* private mode — starts upright */
    }
    this._onResize = () => this._reset();
    this._onVisible = () => {
      if (!document.hidden && Date.now() - this._drawnAt > STALE_MS) this._draw();
    };
    this._build();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._start();
  }

  set alone(options) {
    this._alone = options;
    this.shadowRoot.querySelector("#close").hidden = true;
    this._start();
  }

  connectedCallback() {
    this._leaving = false;
    if (!this._dialog.open) this._dialog.showModal();
    window.addEventListener("resize", this._onResize);
    document.addEventListener("visibilitychange", this._onVisible);
    this._timer = setInterval(() => {
      if (!document.hidden) this._draw();
    }, REDRAW_MS);
    this._reset();
    this._awake();
    if (this._cat) this._onVisible();
  }

  disconnectedCallback() {
    this._leaving = true;
    window.removeEventListener("resize", this._onResize);
    document.removeEventListener("visibilitychange", this._onVisible);
    clearInterval(this._timer);
    clearTimeout(this._idleTimer);
    if (this._dialog.open) this._dialog.close();
  }

  _t(key, vars) {
    const s = (this._cat || {})[key] ?? I18N_EMERGENCY[key] ?? key;
    return vars ? s.replace(/\{(\w+)\}/g, (m, k) => vars[k] ?? m) : s;
  }

  async _start() {
    const lang = String((this._alone || this._hass).language || "en").split("-")[0];
    if (this._alone) {
      this._cat = this._alone.texts;
    } else {
      const [base, own] = await Promise.all([catalog("en"), lang === "en" ? {} : catalog(lang)]);
      this._cat = { ...base, ...own };
    }
    for (const [id, key] of [["close", "close"], ["turn", "turn"], ["full", "fullscreen"]]) {
      const button = this.shadowRoot.querySelector(`#${id}`);
      button.title = this._t(`calview.${key}`);
      button.setAttribute("aria-label", button.title);
    }
    this._draw();
  }

  // --- the picture ----------------------------------------------------------
  _ask(draw) {
    return this._hass.connection.sendMessagePromise({ type: "epaperengine/calendar/picture", draw });
  }

  /** The stored picture first (only when nothing is on screen), then a fresh one. */
  async _draw() {
    if (this._busy || !(this._hass || this._alone)) return;
    this._busy = true;
    this._error = "";
    this._status();
    try {
      if (this._alone) return await this._fetchPicture();
      if (!this._at) {
        try {
          await this._show(await this._ask(false));
        } catch (err) {
          /* no usable old picture — the fresh one is on its way */
        }
        this._status();
      }
      await this._show(await this._ask(true));
    } catch (err) {
      this._error = (err && (err.message || err.code)) || String(err);
    } finally {
      this._drawnAt = Date.now();
      this._busy = false;
      this._status();
    }
  }

  /** The picture that came along first; later a newer one, if there is a way to it. */
  async _fetchPicture() {
    if (!this._at) {
      this._img.src = this._alone.picture;
      this._img.hidden = false;
      this._at = this._alone.at;
      return;
    }
    if (!location.protocol.startsWith("http")) return;
    const answer = await fetch("calendar.png", { cache: "no-store" });
    if (!answer.ok) throw new Error(`HTTP ${answer.status}`);
    const old = this._img.src;
    this._img.src = URL.createObjectURL(await answer.blob());
    this._img.hidden = false;
    if (old.startsWith("blob:")) URL.revokeObjectURL(old);
    this._at = answer.headers.get("Last-Modified") || this._at;
  }

  /**
   * The media directory wants a login and an img tag carries none, so the path
   * is signed right before use. Loaded off screen first: swapping the address of
   * the visible picture would flash empty.
   */
  async _show(answer) {
    if (!answer || !answer.path || !answer.at) return;
    const signed = await this._hass.connection.sendMessagePromise({
      type: "auth/sign_path",
      path: answer.path,
      expires: 300,
    });
    const next = new Image();
    await new Promise((resolve, reject) => {
      next.onload = resolve;
      next.onerror = () => reject(new Error("image"));
      next.src = signed.path;
    });
    this._img.src = next.src;
    this._img.hidden = false;
    this._at = answer.at;
    this._note = Object.keys(answer.failed || {}).join(", ");
  }

  _status() {
    const parts = [];
    if (this._at) {
      const from = this._alone || this._hass;
      const locale = (from.locale && from.locale.language) || from.language;
      const at = new Date(this._at);
      const today = at.toDateString() === new Date().toDateString();
      const form = { hour: "2-digit", minute: "2-digit" };
      if (!today) Object.assign(form, { day: "2-digit", month: "2-digit" });
      parts.push(this._t("calview.as_of", { time: new Intl.DateTimeFormat(locale, form).format(at) }));
    }
    // Alone it is a mere download, unless there is no picture at all yet.
    if (this._busy && !(this._alone && this._at)) parts.push(this._t("calview.drawing"));
    if (this._error) parts.push(this._t("calview.failed", { msg: this._error }));
    if (this._note) parts.push(this._t("calview.sources_failed", { names: this._note }));
    const line = this.shadowRoot.querySelector("#status");
    line.textContent = parts.join(" · ");
    // Quiet once all is well: the line would sit on top of the picture.
    line.classList.toggle("quiet", !this._busy && !this._error && !this._note);
  }

  // --- leaving --------------------------------------------------------------
  _leave() {
    if (this._leaving) return;
    if (this._alone) {
      if (!this._dialog.open) this._dialog.showModal(); // Esc: nowhere to go
      return;
    }
    this._leaving = true;
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    let target = null;
    try {
      target = sessionStorage.getItem(RETURN_KEY) || localStorage.getItem(DASHBOARD_KEY);
    } catch (err) {
      /* private mode — the default dashboard */
    }
    if (!target) {
      // Home Assistant's router trips over a bare "/" coming from a custom panel.
      location.href = "/";
      return;
    }
    history.replaceState(null, "", target);
    window.dispatchEvent(new CustomEvent("location-changed", { bubbles: true, composed: true }));
  }

  /** The buttons step back after a while: they sit on top of the picture. */
  _awake() {
    const tools = this.shadowRoot.querySelector("#tools");
    tools.classList.remove("idle");
    clearTimeout(this._idleTimer);
    this._idleTimer = setTimeout(() => tools.classList.add("idle"), 4000);
  }

  _toggleFull() {
    if (document.fullscreenElement) document.exitFullscreen();
    else this._frame.requestFullscreen().catch(() => {});
  }

  // --- size, rotation, zoom -------------------------------------------------
  _reset() {
    this._zoom = 1;
    this._x = 0;
    this._y = 0;
    this._place();
  }

  _place() {
    const w = this._frame.clientWidth;
    const h = this._frame.clientHeight;
    if (!w || !h) return;
    const upright = h > w;
    const turned = upright && this._turned;
    this.shadowRoot.querySelector("#turn").hidden = !upright;
    const [boxW, boxH] = turned ? [h, w] : [w, h];
    const width = Math.min(boxW, boxH * RATIO);
    const height = width / RATIO;
    const [seenW, seenH] = turned ? [height, width] : [width, height];
    this._x = clamp(this._x, Math.max(0, (seenW * this._zoom - w) / 2));
    this._y = clamp(this._y, Math.max(0, (seenH * this._zoom - h) / 2));
    this._img.style.width = `${width}px`;
    this._img.style.height = `${height}px`;
    this._img.style.transform =
      `translate(${w / 2 + this._x}px, ${h / 2 + this._y}px) scale(${this._zoom}) ` +
      `rotate(${turned ? 90 : 0}deg) translate(-50%, -50%)`;
  }

  /** Zoom so that the point under the finger stays under the finger. */
  _zoomAt(clientX, clientY, zoom) {
    const next = Math.min(Math.max(zoom, 1), MAX_ZOOM);
    const cx = clientX - this._frame.clientWidth / 2;
    const cy = clientY - this._frame.clientHeight / 2;
    const factor = next / this._zoom;
    this._x = cx - (cx - this._x) * factor;
    this._y = cy - (cy - this._y) * factor;
    this._zoom = next;
    this._place();
  }

  _grip() {
    const p = [...this._pointers.values()];
    if (p.length < 2) return { x: p[0].x, y: p[0].y, d: 0 };
    return {
      x: (p[0].x + p[1].x) / 2,
      y: (p[0].y + p[1].y) / 2,
      d: Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y),
    };
  }

  _down(e) {
    this._frame.setPointerCapture(e.pointerId);
    this._pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const tap = this._lastTap;
    const near = tap && Math.hypot(e.clientX - tap.x, e.clientY - tap.y) < 30;
    if (this._pointers.size === 1 && near && e.timeStamp - tap.at < 350) {
      this._lastTap = null;
      this._zoomAt(e.clientX, e.clientY, this._zoom > 1 ? 1 : 2.5);
    } else {
      this._lastTap =
        this._pointers.size === 1 ? { x: e.clientX, y: e.clientY, at: e.timeStamp } : null;
    }
  }

  _move(e) {
    if (!this._pointers.has(e.pointerId)) return;
    const before = this._grip();
    this._pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const after = this._grip();
    this._x += after.x - before.x;
    this._y += after.y - before.y;
    if (before.d && after.d) this._zoomAt(after.x, after.y, (this._zoom * after.d) / before.d);
    else this._place();
  }

  _up(e) {
    this._pointers.delete(e.pointerId);
  }

  // --- markup ---------------------------------------------------------------
  _build() {
    this.shadowRoot.innerHTML = `
      <style>
        dialog {
          position: fixed; inset: 0; width: 100%; height: 100%;
          max-width: none; max-height: none; margin: 0; padding: 0; border: 0;
          background: #1c1c1c; overflow: hidden;
        }
        [hidden] { display: none !important; }
        #frame {
          position: absolute; inset: 0; overflow: hidden; background: #1c1c1c;
          touch-action: none; user-select: none; -webkit-user-select: none;
        }
        img { position: absolute; left: 0; top: 0; transform-origin: 0 0; pointer-events: none; }
        #tools {
          position: absolute; display: flex; gap: 10px;
          top: calc(10px + env(safe-area-inset-top, 0px));
          right: calc(10px + env(safe-area-inset-right, 0px));
          transition: opacity 0.4s;
        }
        /* A phone held sideways has its free space beside the picture. */
        @media (orientation: landscape) and (max-height: 500px) {
          #tools { flex-direction: column-reverse; justify-content: flex-end; }
        }
        #tools.idle { opacity: 0.2; }
        #frame:focus { outline: none; }
        button {
          width: 44px; height: 44px; padding: 10px; border: 0; border-radius: 50%;
          background: rgba(0, 0, 0, 0.55); color: #fff; cursor: pointer;
        }
        button:hover { background: rgba(0, 0, 0, 0.8); }
        svg { width: 24px; height: 24px; display: block; fill: none; stroke: currentColor;
              stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
        #status {
          position: absolute; max-width: 80%; padding: 6px 12px; border-radius: 14px;
          left: calc(10px + env(safe-area-inset-left, 0px));
          bottom: calc(10px + env(safe-area-inset-bottom, 0px));
          background: rgba(0, 0, 0, 0.65); color: #fff; font: 14px/1.35 sans-serif;
          pointer-events: none; transition: opacity 0.6s;
        }
        #status:empty { display: none; }
        #status.quiet { opacity: 0; transition-delay: 4s; }
      </style>
      <dialog aria-label="${APP_NAME}">
        <div id="frame" tabindex="-1" autofocus>
          <img alt="" draggable="false" hidden>
          <div id="status" role="status"></div>
          <div id="tools">
            <button id="turn"><svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.5-5.8M20 3v4.5h-4.5"/></svg></button>
            <button id="full"><svg viewBox="0 0 24 24"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg></button>
            <button id="close"><svg viewBox="0 0 24 24"><path d="M5 5l14 14M19 5L5 19"/></svg></button>
          </div>
        </div>
      </dialog>`;
    const root = this.shadowRoot;
    this._dialog = root.querySelector("dialog");
    this._frame = root.querySelector("#frame");
    this._img = root.querySelector("img");
    // Not on offer in every browser (iPhone) — then the button would do nothing.
    root.querySelector("#full").hidden = !document.fullscreenEnabled;
    root.querySelector("#full").onclick = () => this._toggleFull();
    root.querySelector("#close").onclick = () => this._leave();
    root.querySelector("#turn").onclick = () => {
      this._turned = !this._turned;
      try {
        localStorage.setItem(TURN_KEY, this._turned ? "1" : "0");
      } catch (err) {
        /* private mode — not remembered */
      }
      this._reset();
    };
    // A press on a button must not start a drag.
    root.querySelector("#tools").addEventListener("pointerdown", (e) => e.stopPropagation());
    for (const type of ["pointerdown", "pointermove", "keydown"]) {
      this._dialog.addEventListener(type, () => this._awake(), { capture: true });
    }
    this._dialog.addEventListener("close", () => this._leave()); // Esc
    this._frame.addEventListener("pointerdown", (e) => this._down(e));
    this._frame.addEventListener("pointermove", (e) => this._move(e));
    this._frame.addEventListener("pointerup", (e) => this._up(e));
    this._frame.addEventListener("pointercancel", (e) => this._up(e));
    // A trackpad pinch arrives as a wheel event with ctrlKey set.
    this._frame.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        if (e.ctrlKey) {
          this._zoomAt(e.clientX, e.clientY, this._zoom * Math.exp(-e.deltaY / 100));
        } else {
          this._x -= e.deltaX;
          this._y -= e.deltaY;
          this._place();
        }
      },
      { passive: false },
    );
  }
}

if (!customElements.get("epaperengine-calendar")) {
  customElements.define("epaperengine-calendar", EPaperEngineCalendar);
}
