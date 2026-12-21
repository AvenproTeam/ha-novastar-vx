/*
 * NovaStar screen map card for Home Assistant.
 * Shows every cabinet (receiving card) where it physically sits on the screen,
 * coloured green / yellow / red, so technicians can find a failing cabinet fast.
 * Cabinets that run on the backup output are hatched with a purple border, the
 * cable cut point is marked between two cabinets, and a "B" badge marks the
 * cabinet where the backup signal enters.
 *
 *   type: custom:novastar-screen-card
 *   entry_id: <optional, defaults to the first controller>
 *   title: <optional>
 *   view: front | back          # default front; "back" mirrors the map for work behind the screen
 *   hide_labels: true | false   # default false; hides cabinet names and temperatures
 *   mode: live | history        # default live; "history" opens on the incident history
 *   history_hours: 24           # period of the history view: 1, 6, 24, 168 or 720 hours
 *
 * Texts follow the language of Home Assistant (English, Spanish, Catalan).
 */
const TEXTS = {
  en: {
    level_ok: "OK",
    level_warning: "Check",
    level_error: "Fault",
    offline: "Not answering (offline, no power or data cable)",
    over_temperature: "Over the temperature alarm",
    high_temperature: "Close to the temperature alarm",
    module_flag: "Module flag differs from most cards",
    bit_errors: "Bit errors on its input cable since the last reading",
    det_bit_errors: "Bit errors since the last reading: {n}",
    chip_ok: "{n} OK",
    chip_check: "{n} check",
    chip_fault: "{n} fault",
    chip_backup: "Output {output} on backup (via {backup})",
    chip_offline: "Controller not answering",
    view_front: "Front view",
    view_back: "Back view",
    view_title: "Mirror the map for work from behind the screen",
    default_title: "LED screen",
    loading: "Loading…",
    load_error: "Could not load the screen map",
    hint_tap: "Tap a cabinet for details.",
    hint_geometry:
      "The controller did not report cabinet positions, so cabinets are shown in chain order, one row per output.",
    position: "Column {col} from the left, row {row} from the top ({side})",
    side_front: "seen from the front",
    side_back: "seen from the back",
    det_chain: "Output {output}, card {index} in the chain",
    det_values: "Temperature {t} · Voltage {v}",
    det_backup: "Running on backup: its signal comes through backup output {backup}.",
    det_cable: "Check the cable between {a} and {b}.",
    det_cable_start: "The whole output runs on backup: check the main cable of output {output}.",
    det_entry: "The backup signal enters this cabinet.",
    leg_backup: "Running on backup",
    leg_cut: "Cable cut point",
    leg_entry: "Backup signal enters",
    ed_entry: "Controller",
    ed_title: "Title",
    ed_view: "Default view",
    ed_hide: "Hide cabinet names and temperatures",
    ed_front: "Front",
    ed_back: "Back (mirrored)",
    ed_helper: "Leave empty to use the first controller.",
    mode_live: "Live",
    mode_history: "History",
    mode_title: "Show where cabinets had trouble over a period",
    range_1: "Last hour",
    range_6: "Last 6 hours",
    range_24: "Last 24 hours",
    range_168: "Last 7 days",
    range_720: "Last 30 days",
    kind_all: "All incidents",
    kind_offline: "Not answering",
    kind_bit_errors: "Bit errors",
    kind_temperature: "Temperature",
    kind_backup: "Running on backup",
    inc_offline: "Not answering",
    inc_bit_errors: "Bit errors",
    inc_over_temperature: "Over the temperature alarm",
    inc_high_temperature: "High temperature",
    inc_module_flag: "Module flag differs",
    inc_backup: "Running on backup",
    hist_cards: "{n} cabinets with incidents",
    hist_total: "{n} incidents",
    hist_since: "Recorded since {t}",
    hist_none: "No incidents in this period.",
    hist_recent: "Latest incidents",
    hist_ongoing: "still going on",
    hist_errors: "{n} errors",
    hist_clear: "Clear history",
    hist_clear_confirm: "Forget the whole incident history of this screen?",
    hist_loading: "Loading history…",
    hist_more: "…and {n} more",
    hist_tap: "Tap a cabinet, or an incident below, to see its incidents.",
    hist_count: "{n} incidents in this period",
    hist_group: "{n} cabinets",
    ed_mode: "Open in",
    ed_hours: "History period",
  },
  es: {
    level_ok: "OK",
    level_warning: "Revisar",
    level_error: "Fallo",
    offline: "No responde (sin conexión, sin alimentación o cable de datos)",
    over_temperature: "Por encima de la alarma de temperatura",
    high_temperature: "Cerca de la alarma de temperatura",
    module_flag: "El indicador de módulo difiere del de la mayoría",
    bit_errors: "Errores de bit en su cable de entrada desde la última lectura",
    det_bit_errors: "Errores de bit desde la última lectura: {n}",
    chip_ok: "{n} OK",
    chip_check: "{n} a revisar",
    chip_fault: "{n} con fallo",
    chip_backup: "Salida {output} en backup (por {backup})",
    chip_offline: "El controlador no responde",
    view_front: "Vista frontal",
    view_back: "Vista trasera",
    view_title: "Refleja el mapa para trabajar por detrás de la pantalla",
    default_title: "Pantalla LED",
    loading: "Cargando…",
    load_error: "No se ha podido cargar el mapa de la pantalla",
    hint_tap: "Toca una cabina para ver el detalle.",
    hint_geometry:
      "El controlador no indicó la posición de las cabinas, así que se muestran en el orden de la cadena, una fila por salida.",
    position: "Columna {col} desde la izquierda, fila {row} desde arriba ({side})",
    side_front: "vista desde delante",
    side_back: "vista desde atrás",
    det_chain: "Salida {output}, tarjeta {index} de la cadena",
    det_values: "Temperatura {t} · Voltaje {v}",
    det_backup: "Funcionando en backup: su señal llega por la salida de backup {backup}.",
    det_cable: "Revisa el cable entre {a} y {b}.",
    det_cable_start:
      "Toda la salida funciona en backup: revisa el cable principal de la salida {output}.",
    det_entry: "La señal de backup entra por esta cabina.",
    leg_backup: "Funcionando en backup",
    leg_cut: "Punto de corte del cable",
    leg_entry: "Entrada de la señal de backup",
    ed_entry: "Controlador",
    ed_title: "Título",
    ed_view: "Vista por defecto",
    ed_hide: "Ocultar nombres y temperaturas de las cabinas",
    ed_front: "Frontal",
    ed_back: "Trasera (reflejada)",
    ed_helper: "Déjalo vacío para usar el primer controlador.",
    mode_live: "En directo",
    mode_history: "Historial",
    mode_title: "Muestra dónde han tenido problemas las cabinas durante un periodo",
    range_1: "Última hora",
    range_6: "Últimas 6 horas",
    range_24: "Últimas 24 horas",
    range_168: "Últimos 7 días",
    range_720: "Últimos 30 días",
    kind_all: "Todas las incidencias",
    kind_offline: "Sin respuesta",
    kind_bit_errors: "Errores de bit",
    kind_temperature: "Temperatura",
    kind_backup: "Funcionando en backup",
    inc_offline: "Sin respuesta",
    inc_bit_errors: "Errores de bit",
    inc_over_temperature: "Por encima de la alarma de temperatura",
    inc_high_temperature: "Temperatura alta",
    inc_module_flag: "Indicador de módulo distinto",
    inc_backup: "Funcionando en backup",
    hist_cards: "{n} cabinas con incidencias",
    hist_total: "{n} incidencias",
    hist_since: "Registrando desde {t}",
    hist_none: "Ninguna incidencia en este periodo.",
    hist_recent: "Últimas incidencias",
    hist_ongoing: "sigue activa",
    hist_errors: "{n} errores",
    hist_clear: "Borrar historial",
    hist_clear_confirm: "¿Borrar todo el historial de incidencias de esta pantalla?",
    hist_loading: "Cargando historial…",
    hist_more: "…y {n} más",
    hist_tap: "Toca una cabina, o una incidencia de abajo, para ver sus incidencias.",
    hist_count: "{n} incidencias en este periodo",
    hist_group: "{n} cabinas",
    ed_mode: "Abrir en",
    ed_hours: "Periodo del historial",
  },
  ca: {
    level_ok: "OK",
    level_warning: "Revisar",
    level_error: "Fallada",
    offline: "No respon (sense connexió, sense alimentació o cable de dades)",
    over_temperature: "Per sobre de l'alarma de temperatura",
    high_temperature: "Prop de l'alarma de temperatura",
    module_flag: "L'indicador de mòdul difereix del de la majoria",
    bit_errors: "Errors de bit al cable d'entrada des de l'última lectura",
    det_bit_errors: "Errors de bit des de l'última lectura: {n}",
    chip_ok: "{n} OK",
    chip_check: "{n} a revisar",
    chip_fault: "{n} amb fallada",
    chip_backup: "Sortida {output} en backup (per {backup})",
    chip_offline: "El controlador no respon",
    view_front: "Vista frontal",
    view_back: "Vista posterior",
    view_title: "Reflecteix el mapa per treballar per darrere de la pantalla",
    default_title: "Pantalla LED",
    loading: "Carregant…",
    load_error: "No s'ha pogut carregar el mapa de la pantalla",
    hint_tap: "Toca una cabina per veure'n el detall.",
    hint_geometry:
      "El controlador no ha indicat la posició de les cabines, així que es mostren en l'ordre de la cadena, una fila per sortida.",
    position: "Columna {col} des de l'esquerra, fila {row} des de dalt ({side})",
    side_front: "vista des del davant",
    side_back: "vista des del darrere",
    det_chain: "Sortida {output}, targeta {index} de la cadena",
    det_values: "Temperatura {t} · Voltatge {v}",
    det_backup: "Funcionant en backup: el seu senyal arriba per la sortida de backup {backup}.",
    det_cable: "Revisa el cable entre {a} i {b}.",
    det_cable_start:
      "Tota la sortida funciona en backup: revisa el cable principal de la sortida {output}.",
    det_entry: "El senyal de backup entra per aquesta cabina.",
    leg_backup: "Funcionant en backup",
    leg_cut: "Punt de tall del cable",
    leg_entry: "Entrada del senyal de backup",
    ed_entry: "Controlador",
    ed_title: "Títol",
    ed_view: "Vista per defecte",
    ed_hide: "Amaga els noms i les temperatures de les cabines",
    ed_front: "Frontal",
    ed_back: "Posterior (reflectida)",
    ed_helper: "Deixa-ho buit per fer servir el primer controlador.",
    mode_live: "En directe",
    mode_history: "Historial",
    mode_title: "Mostra on han tingut problemes les cabines durant un període",
    range_1: "Última hora",
    range_6: "Últimes 6 hores",
    range_24: "Últimes 24 hores",
    range_168: "Últims 7 dies",
    range_720: "Últims 30 dies",
    kind_all: "Totes les incidències",
    kind_offline: "Sense resposta",
    kind_bit_errors: "Errors de bit",
    kind_temperature: "Temperatura",
    kind_backup: "Funcionant en backup",
    inc_offline: "Sense resposta",
    inc_bit_errors: "Errors de bit",
    inc_over_temperature: "Per sobre de l'alarma de temperatura",
    inc_high_temperature: "Temperatura alta",
    inc_module_flag: "Indicador de mòdul diferent",
    inc_backup: "Funcionant en backup",
    hist_cards: "{n} cabines amb incidències",
    hist_total: "{n} incidències",
    hist_since: "Registrant des de {t}",
    hist_none: "Cap incidència en aquest període.",
    hist_recent: "Últimes incidències",
    hist_ongoing: "encara activa",
    hist_errors: "{n} errors",
    hist_clear: "Esborra l'historial",
    hist_clear_confirm: "Vols esborrar tot l'historial d'incidències d'aquesta pantalla?",
    hist_loading: "Carregant l'historial…",
    hist_more: "…i {n} més",
    hist_tap: "Toca una cabina, o una incidència de sota, per veure'n les incidències.",
    hist_count: "{n} incidències en aquest període",
    hist_group: "{n} cabines",
    ed_mode: "Obre en",
    ed_hours: "Període de l'historial",
  },
};

const PURPLE = "#8e24aa";

const HISTORY_RANGES = [1, 6, 24, 168, 720]; // hours
const HISTORY_KINDS = ["all", "offline", "bit_errors", "temperature", "backup"];
const HISTORY_REFRESH = 20000; // ms; at most this often while the map updates
// What each filter of the history view counts. "all" leaves out backup: an output can
// run on backup for days, and that would paint its cabinets over every real incident.
const KIND_FILTER = {
  all: ["offline", "bit_errors", "over_temperature", "high_temperature", "module_flag"],
  offline: ["offline"],
  bit_errors: ["bit_errors"],
  temperature: ["over_temperature", "high_temperature"],
  backup: ["backup"],
};
const KIND_LEVEL = { offline: "error", over_temperature: "error", backup: "backup" }; // others: warning

// The "circle-xmark" icon, Regular style, marks the cut point of the cable.
// Font Awesome Free 7.3.1 by Fonticons, Inc. (https://fontawesome.com), Icons: CC BY 4.0
// (https://fontawesome.com/license/free). Drawn on a 512 x 512 grid.
const CIRCLE_XMARK =
  "M256 48a208 208 0 1 1 0 416 208 208 0 1 1 0-416zm0 464a256 256 0 1 0 0-512 256 256 0 1 0 0 512zM167 167c-9.4 9.4-9.4 24.6 0 33.9l55 55-55 55c-9.4 9.4-9.4 24.6 0 33.9s24.6 9.4 33.9 0l55-55 55 55c9.4 9.4 24.6 9.4 33.9 0s9.4-24.6 0-33.9l-55-55 55-55c9.4-9.4 9.4-24.6 0-33.9s-24.6-9.4-33.9 0l-55 55-55-55c-9.4-9.4-24.6-9.4-33.9 0z";

function pickLanguage(hass) {
  const home = document.querySelector("home-assistant");
  const code = (hass && hass.language) || (home && home.hass && home.hass.language) || navigator.language || "en";
  const short = String(code).toLowerCase().split("-")[0];
  return TEXTS[short] ? short : "en";
}

function translate(language, key, vars) {
  const text = (TEXTS[language] && TEXTS[language][key]) || TEXTS.en[key] || key;
  return text.replace(/\{(\w+)\}/g, (_, name) => (vars && vars[name] != null ? vars[name] : ""));
}

class NovaStarScreenCard extends HTMLElement {
  static getStubConfig() {
    return { view: "front" };
  }

  // Visual editor (rendered by Home Assistant's built-in form).
  static getConfigForm() {
    const t = (key) => translate(pickLanguage(), key);
    return {
      schema: [
        { name: "entry_id", selector: { config_entry: { integration: "novastar_vx" } } },
        { name: "title", selector: { text: {} } },
        {
          type: "grid",
          name: "",
          schema: [
            {
              name: "view",
              selector: {
                select: {
                  mode: "dropdown",
                  options: [
                    { value: "front", label: t("ed_front") },
                    { value: "back", label: t("ed_back") },
                  ],
                },
              },
            },
            { name: "hide_labels", selector: { boolean: {} } },
            {
              name: "mode",
              selector: {
                select: {
                  mode: "dropdown",
                  options: [
                    { value: "live", label: t("mode_live") },
                    { value: "history", label: t("mode_history") },
                  ],
                },
              },
            },
            {
              name: "history_hours",
              selector: {
                select: {
                  mode: "dropdown",
                  options: HISTORY_RANGES.map((h) => ({ value: String(h), label: t(`range_${h}`) })),
                },
              },
            },
          ],
        },
      ],
      computeLabel: (s) =>
        ({
          entry_id: t("ed_entry"),
          title: t("ed_title"),
          view: t("ed_view"),
          hide_labels: t("ed_hide"),
          mode: t("ed_mode"),
          history_hours: t("ed_hours"),
        })[s.name],
      computeHelper: (s) => (s.name === "entry_id" ? t("ed_helper") : undefined),
    };
  }

  // Sections view: take the full width by default; the map needs the space.
  getGridOptions() {
    return { columns: "full", min_columns: 6, rows: "auto" };
  }

  setConfig(config) {
    const previous = this._config && this._config.entry_id;
    this._config = { view: "front", ...config };
    // `labels: false` is the 1.0.0 spelling of `hide_labels: true`.
    this._labels = !this._config.hide_labels && this._config.labels !== false;
    if (this._unsub && previous !== this._config.entry_id) {
      this.disconnectedCallback(); // switch to the newly chosen controller
      this._data = null;
      this._subscribe();
    }
    this._view = this._config.view === "back" ? "back" : "front";
    this._mode = this._config.mode === "history" ? "history" : "live";
    const hours = Number(this._config.history_hours);
    this._hours = HISTORY_RANGES.includes(hours) ? hours : 24;
    this._kind = this._kind || "all";
    this._history = null;
    this._selected = null;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    const language = pickLanguage(hass);
    const changed = this._lang !== language;
    this._hass = hass;
    this._lang = language;
    if (first || !this._unsub) this._subscribe();
    if (changed && this._config && this.shadowRoot) this._render();
  }

  connectedCallback() {
    if (this._hass && !this._unsub) this._subscribe();
  }

  disconnectedCallback() {
    if (this._unsub) {
      this._unsub.then((unsub) => unsub()).catch(() => {});
      this._unsub = null;
    }
  }

  getCardSize() {
    return 8;
  }

  _t(key, vars) {
    return translate(this._lang || pickLanguage(this._hass), key, vars);
  }

  _subscribe() {
    if (!this._hass || this._unsub) return;
    const msg = { type: "novastar_vx/subscribe_map" };
    if (this._config && this._config.entry_id) msg.entry_id = this._config.entry_id;
    this._unsub = this._hass.connection.subscribeMessage((data) => {
      this._data = data;
      this._error = null;
      if (this._mode === "history" && Date.now() - (this._historyAt || 0) > HISTORY_REFRESH) {
        this._loadHistory(); // renders when it arrives
      }
      this._render();
    }, msg);
    this._unsub.catch((err) => {
      this._error = (err && err.message) || this._t("load_error");
      this._unsub = null;
      this._render();
    });
  }

  async _loadHistory() {
    if (!this._hass) return;
    if (this._historyBusy) {
      this._historyAgain = true; // asked again while loading: load once more when done
      return;
    }
    this._historyBusy = true;
    this._historyAgain = false;
    this._historyAt = Date.now();
    const msg = { type: "novastar_vx/incidents", hours: this._hours };
    if (this._config && this._config.entry_id) msg.entry_id = this._config.entry_id;
    try {
      const result = await this._hass.callWS(msg);
      // Incidents come as rows (see "fields"), to keep a long period a small message.
      const fields = result.fields || [];
      const incidents = result.rows
        ? result.rows.map((row) => Object.fromEntries(fields.map((f, n) => [f, row[n]])))
        : result.incidents || [];
      this._history = { ...result, incidents };
      this._historyError = null;
    } catch (err) {
      this._historyError = (err && err.message) || this._t("load_error");
    } finally {
      this._historyBusy = false;
    }
    if (this._historyAgain && this._mode === "history") {
      this._loadHistory();
      return;
    }
    this._render();
  }

  async _clearHistory() {
    if (!window.confirm(this._t("hist_clear_confirm"))) return;
    const msg = { type: "novastar_vx/clear_incidents" };
    if (this._config && this._config.entry_id) msg.entry_id = this._config.entry_id;
    try {
      await this._hass.callWS(msg);
    } catch (err) {
      this._historyError = (err && err.message) || this._t("load_error");
    }
    this._loadHistory();
  }

  // Incidents of the chosen kind in the loaded period, newest first.
  _incidents() {
    if (!this._history) return [];
    const kinds = KIND_FILTER[this._kind] || KIND_FILTER.all;
    return this._history.incidents.filter((i) => kinds.includes(i.kind)).sort((a, b) => b.start - a.start);
  }

  // Per cabinet: how many incidents, and the worst level among them.
  _historyByCard(incidents) {
    const rank = { warning: 1, backup: 2, error: 3 };
    const out = new Map();
    for (const i of incidents) {
      const level = KIND_LEVEL[i.kind] || "warning";
      const entry = out.get(i.card) || { n: 0, level };
      entry.n += 1;
      if (rank[level] > rank[entry.level]) entry.level = level;
      out.set(i.card, entry);
    }
    return out;
  }

  // Incidents of one kind that started and ended at the same poll happened together (a
  // power cut, a cable): one line for all of them. Newest first, like the incidents.
  _groups(incidents) {
    const groups = new Map();
    for (const i of incidents) {
      const key = `${i.kind}|${i.start}|${i.end}`;
      const g = groups.get(key) || { key, kind: i.kind, start: i.start, end: i.end, errors: 0, cards: [] };
      g.cards.push(i.card);
      g.errors += i.errors || 0;
      groups.set(key, g);
    }
    for (const g of groups.values()) g.cards.sort();
    return [...groups.values()];
  }

  _time(ts) {
    const d = new Date(ts * 1000);
    const lang = (this._hass && this._hass.language) || this._lang || undefined;
    const today = new Date().toDateString() === d.toDateString();
    const opts = { hour: "2-digit", minute: "2-digit", second: "2-digit" };
    if (!today) Object.assign(opts, { day: "2-digit", month: "2-digit" });
    try {
      return d.toLocaleString(lang, opts);
    } catch (_err) {
      return d.toLocaleString(undefined, opts);
    }
  }

  _duration(seconds) {
    const s = Math.max(0, Math.round(seconds));
    if (s < 60) return `${s} s`;
    const m = Math.floor(s / 60);
    if (m < 60) return s % 60 ? `${m} min ${s % 60} s` : `${m} min`;
    const h = Math.floor(m / 60);
    if (h < 48) return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
    return `${Math.floor(h / 24)} d ${h % 24} h`;
  }

  // One line describing an incident, or a group of them: when, what, how long.
  _incidentLine(i, withCard) {
    const level = KIND_LEVEL[i.kind] || "warning";
    const span = i.end == null ? this._t("hist_ongoing") : this._duration(i.end - i.start);
    const errors = i.kind === "bit_errors" && i.errors ? ` · ${this._t("hist_errors", { n: i.errors })}` : "";
    let card = "";
    let pick = `data-pick="${this._esc(i.card)}"`;
    if (i.cards && i.cards.length > 1) {
      const names = i.cards.length <= 4 ? i.cards.join(", ") : `${i.cards.slice(0, 3).join(", ")}…`;
      card = `<b>${this._esc(this._t("hist_group", { n: i.cards.length }))}</b> (${this._esc(names)}) · `;
      pick = `data-group="${this._esc(i.key)}"`;
    } else if (withCard) {
      card = `<b>${this._esc(i.cards ? i.cards[0] : i.card)}</b> · `;
      if (i.cards) pick = `data-pick="${this._esc(i.cards[0])}"`;
    }
    const on = i.key && i.key === this._group ? " on" : "";
    return `<li class="inc ${level}${on}" ${pick}><i class="dot"></i>
      <span class="when">${this._esc(this._time(i.start))}</span>
      <span>${card}${this._esc(this._t("inc_" + i.kind))}${this._esc(errors)} · ${this._esc(span)}</span></li>`;
  }

  _historyControls() {
    const ranges = HISTORY_RANGES.map(
      (h) => `<option value="${h}"${h === this._hours ? " selected" : ""}>${this._esc(this._t(`range_${h}`))}</option>`,
    ).join("");
    const kinds = HISTORY_KINDS.map(
      (k) => `<option value="${k}"${k === this._kind ? " selected" : ""}>${this._esc(this._t(`kind_${k}`))}</option>`,
    ).join("");
    const admin = this._hass && this._hass.user && this._hass.user.is_admin;
    return `<div class="hcontrols">
      <select id="hrange">${ranges}</select>
      <select id="hkind">${kinds}</select>
      ${admin ? `<button id="hclear">${this._esc(this._t("hist_clear"))}</button>` : ""}
    </div>`;
  }

  _historyChips(incidents, byCard) {
    if (!this._history) {
      const text = this._historyError || this._t("hist_loading");
      return `<div class="chips"><span class="msg">${this._esc(text)}</span></div>`;
    }
    const since = this._history.recording_since;
    const late = since > this._history.since; // the record began inside the chosen period
    return `<div class="chips">
      <span class="chip ${byCard.size ? "warning" : "ok"}">${this._esc(this._t("hist_cards", { n: byCard.size }))}</span>
      <span class="chip neutral">${this._esc(this._t("hist_total", { n: incidents.length }))}</span>
      ${late ? `<span class="chip neutral">${this._esc(this._t("hist_since", { t: this._time(since) }))}</span>` : ""}
      ${this._historyError ? `<span class="chip error">${this._esc(this._historyError)}</span>` : ""}
    </div>`;
  }

  _historyDetails(layout, incidents) {
    const card = layout.cards.find((c) => c.id === this._selected);
    if (!card) {
      if (!this._history) return "";
      if (!incidents.length) return `<div class="hint">${this._esc(this._t("hist_none"))}</div>`;
      const groups = this._groups(incidents);
      const shown = groups.slice(0, 15);
      const more = groups.length - shown.length;
      return `<div class="hint">${this._esc(this._t("hist_tap"))}</div>
        <div class="recent"><div class="rtitle">${this._esc(this._t("hist_recent"))}</div>
        <ul class="incs">${shown.map((i) => this._incidentLine(i, true)).join("")}</ul>
        ${more > 0 ? `<div class="hint">${this._esc(this._t("hist_more", { n: more }))}</div>` : ""}</div>`;
    }
    const own = incidents.filter((i) => i.card === card.id);
    const level = own.length ? this._historyByCard(own).get(card.id).level : "ok";
    const list = own.length
      ? `<div>${this._esc(this._t("hist_count", { n: own.length }))}</div>
         <ul class="incs">${own.slice(0, 50).map((i) => this._incidentLine(i, false)).join("")}</ul>`
      : `<div>${this._esc(this._t("hist_none"))}</div>`;
    return `<div class="details ${level === "backup" ? "viabackup" : level}">
      <div class="dhead"><b>${this._esc(card.id)}</b></div>
      <div>${this._esc(this._t("det_chain", { output: card.output, index: card.index }))}</div>
      <div>${this._esc(this._position(card, layout))}</div>
      ${list}
    </div>`;
  }

  _esc(text) {
    return String(text ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  }

  _layout(data) {
    // Use the real positions when the controller gave them; otherwise one row per output.
    if (data.geometry) {
      return { width: data.width, height: data.height, cards: data.cards, outputs: data.outputs };
    }
    const size = 100;
    const cols = Math.max(...data.outputs.map((o) => o.cards), 1);
    const cards = data.cards.map((c) => ({ ...c, rect: [(c.index - 1) * size, (c.output - 1) * size, size, size] }));
    const outputs = data.outputs.map((o, i) => ({ ...o, rect: [0, i * size, o.cards * size, size] }));
    return { width: cols * size, height: data.outputs.length * size, cards, outputs };
  }

  _mirror(rect, width) {
    const [x, y, w, h] = rect;
    return this._view === "back" ? [width - x - w, y, w, h] : [x, y, w, h];
  }

  _position(card, layout) {
    if (!card.rect) return "";
    const [x, y, w, h] = this._mirror(card.rect, layout.width);
    const col = Math.round(x / w) + 1;
    const row = Math.round(y / h) + 1;
    const side = this._t(this._view === "back" ? "side_back" : "side_front");
    return this._t("position", { col, row, side });
  }

  // The run of backup cards a card belongs to, with the cabinet ids around it.
  _backupInfo(layout, card) {
    if (!card.via_backup) return null;
    const output = layout.outputs.find((o) => o.output === card.output);
    const run = ((output && output.backup_runs) || []).find(([a, b]) => card.index >= a && card.index <= b);
    if (!run) return { output, run: null };
    const id = (index) => `P${card.output}-${String(index).padStart(3, "0")}`;
    return { output, run, before: run[0] > 1 ? id(run[0] - 1) : null, first: id(run[0]), last: id(run[1]) };
  }

  _svg(layout, byCard) {
    const history = byCard != null;
    const W = layout.width;
    const H = layout.height;
    const unit = Math.min(...layout.cards.filter((c) => c.rect).map((c) => Math.min(c.rect[2], c.rect[3])), W);
    const font = Math.max(unit * 0.22, 8);
    const byKey = new Map(layout.cards.map((c) => [`${c.output}:${c.index}`, c]));
    const rectOf = (output, index) => {
      const card = byKey.get(`${output}:${index}`);
      return card && card.rect ? this._mirror(card.rect, W) : null;
    };
    const stripe = unit * 0.13;
    const pad = unit * 0.03;
    let out = `<defs><pattern id="nvhatch" width="${stripe}" height="${stripe}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="${stripe * 0.4}" height="${stripe}" fill="rgba(255,255,255,0.4)"/></pattern></defs>`;
    for (const card of layout.cards) {
      if (!card.rect) continue;
      const [x, y, w, h] = this._mirror(card.rect, W);
      const inGroup = history && this._groupCards && this._groupCards.has(card.id);
      const sel = this._selected === card.id || inGroup ? " selected" : "";
      if (history) {
        const hist = byCard.get(card.id);
        out += `<g class="cab hist ${hist ? `h-${hist.level}` : "quiet"}${sel}" data-id="${this._esc(card.id)}">
          <title>${this._esc(card.id)}${hist ? ` · ${this._esc(this._t("hist_total", { n: hist.n }))}` : ""}</title>
          <rect x="${x + pad}" y="${y + pad}" width="${w - pad * 2}" height="${h - pad * 2}" rx="${unit * 0.06}"/>`;
        if (this._labels) {
          out += `<text x="${x + w / 2}" y="${y + h / 2}" font-size="${font}">${this._esc(card.id)}</text>`;
        }
        if (hist) {
          const br = unit * 0.17;
          const [bx, by] = [x + w - br - pad * 2, y + br + pad * 2];
          out += `<circle class="hbadge" cx="${bx}" cy="${by}" r="${br}"/>
            <text class="hcount" x="${bx}" y="${by}" font-size="${br * (hist.n > 99 ? 0.9 : 1.2)}">${hist.n > 999 ? "999+" : hist.n}</text>`;
        }
        out += "</g>";
        continue;
      }
      const via = card.via_backup ? " viabackup" : "";
      const bw = unit * 0.05;
      const inset = card.via_backup ? pad + bw / 2 : pad;
      // An inline style, so that it wins over the stylesheet's default cabinet outline.
      const style = card.via_backup ? ` style="stroke:${PURPLE};stroke-width:${bw}px"` : "";
      out += `<g class="cab ${card.level}${sel}${via}" data-id="${this._esc(card.id)}">
        <title>${this._esc(card.id)}${card.via_backup ? ` · ${this._esc(this._t("leg_backup"))}` : ""}</title>
        <rect x="${x + inset}" y="${y + inset}" width="${w - inset * 2}" height="${h - inset * 2}" rx="${unit * 0.06}"${style}/>`;
      if (card.via_backup) {
        out += `<rect class="hatch" x="${x + inset}" y="${y + inset}" width="${w - inset * 2}" height="${h - inset * 2}" rx="${unit * 0.06}" fill="url(#nvhatch)"/>`;
      }
      if (this._labels) {
        out += `<text x="${x + w / 2}" y="${y + h / 2}" font-size="${font}">${this._esc(card.id)}</text>`;
        if (card.temperature != null) {
          out += `<text class="sub" x="${x + w / 2}" y="${y + h / 2 + font * 1.1}" font-size="${font * 0.75}">${card.temperature}°</text>`;
        }
      }
      out += "</g>";
    }
    for (const o of layout.outputs) {
      if (!o.rect) continue;
      const [x, y, w, h] = this._mirror(o.rect, W);
      out += `<rect class="out" x="${x}" y="${y}" width="${w}" height="${h}"/>`;
    }
    if (history) return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">${out}</svg>`;
    // Where to look for the cable: the cut between two cabinets, and where the backup comes in.
    const r = unit * 0.2;
    for (const o of layout.outputs) {
      for (const [first, last] of o.backup_runs || []) {
        const next = rectOf(o.output, first);
        if (next) {
          const prev = first > 1 ? rectOf(o.output, first - 1) : null;
          const [nx, ny] = [next[0] + next[2] / 2, next[1] + next[3] / 2];
          let [cx, cy] = [next[0] + unit * 0.2, next[1] + unit * 0.2]; // the output's own cable: corner
          if (prev) {
            const [px, py] = [prev[0] + prev[2] / 2, prev[1] + prev[3] / 2];
            out += `<line class="cut" x1="${px}" y1="${py}" x2="${nx}" y2="${ny}" stroke-width="${unit * 0.05}"/>`;
            [cx, cy] = [(px + nx) / 2, (py + ny) / 2];
          }
          const scale = (r * 2) / 512;
          out += `<g class="mark"><circle cx="${cx}" cy="${cy}" r="${r * 0.9}" fill="#fff"/>
            <path d="${CIRCLE_XMARK}" fill="${PURPLE}" transform="translate(${cx - r} ${cy - r}) scale(${scale})"/></g>`;
        }
        const entry = rectOf(o.output, last);
        if (entry) {
          // A plain "B": the backup signal comes in at this cabinet. No arrow, because the
          // real cable comes from outside the map and its direction can't be drawn.
          const [ex, ey] = [entry[0] + entry[2] - unit * 0.2, entry[1] + unit * 0.2];
          out += `<g class="mark"><circle cx="${ex}" cy="${ey}" r="${r}" fill="${PURPLE}" stroke="#fff" stroke-width="${unit * 0.03}"/>
            <text x="${ex}" y="${ey}" font-size="${r * 1.3}" fill="#fff" text-anchor="middle" dominant-baseline="central" font-weight="700" font-family="inherit">B</text></g>`;
        }
      }
    }
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">${out}</svg>`;
  }

  _legend(layout) {
    if (!layout.cards.some((c) => c.via_backup)) return "";
    return `<div class="legend">
      <span><i class="sw hatch"></i>${this._esc(this._t("leg_backup"))}</span>
      <span><svg class="icon" viewBox="0 0 512 512"><circle cx="256" cy="256" r="236" fill="#fff"/><path d="${CIRCLE_XMARK}" fill="${PURPLE}"/></svg>${this._esc(this._t("leg_cut"))}</span>
      <span><i class="sw entrymark">B</i>${this._esc(this._t("leg_entry"))}</span>
    </div>`;
  }

  _details(layout) {
    const card = layout.cards.find((c) => c.id === this._selected);
    if (!card) return `<div class="hint">${this._esc(this._t("hint_tap"))}</div>`;
    const reasons = [...card.problems, ...card.warnings].map((r) => `<li>${this._esc(this._t(r))}</li>`).join("");
    const t = card.temperature != null ? `${card.temperature} °C` : "–";
    const v = card.voltage != null ? `${card.voltage} V` : "–";
    const info = this._backupInfo(layout, card);
    let backup = "";
    if (info) {
      const lines = [this._t("det_backup", { backup: (info.output && info.output.backup_output) ?? "?" })];
      if (info.run) {
        lines.push(
          info.before
            ? this._t("det_cable", { a: info.before, b: info.first })
            : this._t("det_cable_start", { output: card.output }),
        );
        if (card.index === info.run[1]) lines.push(this._t("det_entry"));
      }
      backup = `<div class="backup">${lines.map((l) => this._esc(l)).join("<br>")}</div>`;
    }
    return `<div class="details ${card.level}${info ? " viabackup" : ""}">
      <div class="dhead"><b>${this._esc(card.id)}</b><span class="badge ${card.level}">${this._esc(this._t("level_" + card.level))}</span></div>
      <div>${this._esc(this._t("det_chain", { output: card.output, index: card.index }))}</div>
      <div>${this._esc(this._position(card, layout))}</div>
      <div>${this._esc(this._t("det_values", { t, v }))}</div>
      ${card.bit_errors != null ? `<div>${this._esc(this._t("det_bit_errors", { n: card.bit_errors }))}</div>` : ""}
      ${backup}
      ${reasons ? `<ul>${reasons}</ul>` : ""}
    </div>`;
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;
    const title = this._config.title || (this._data && this._data.title) || this._t("default_title");
    let body;
    if (this._error) {
      body = `<div class="msg">${this._esc(this._error)}</div>`;
    } else if (!this._data) {
      body = `<div class="msg">${this._esc(this._t("loading"))}</div>`;
    } else {
      const d = this._data;
      const layout = this._layout(d);
      const count = (lvl) => d.cards.filter((c) => c.level === lvl).length;
      const backup = d.outputs.filter((o) => o.on_backup);
      if (this._mode === "history") {
        const incidents = this._incidents();
        const byCard = this._historyByCard(incidents);
        const group = this._group && this._groups(incidents).find((g) => g.key === this._group);
        this._groupCards = group ? new Set(group.cards) : null;
        body = `
        ${this._historyControls()}
        ${this._historyChips(incidents, byCard)}
        <div class="map ${d.online ? "" : "stale"}">${this._svg(layout, byCard)}</div>
        ${d.geometry ? "" : `<div class="hint">${this._esc(this._t("hint_geometry"))}</div>`}
        ${this._historyDetails(layout, incidents)}`;
      } else body = `
        <div class="chips">
          <span class="chip ok">${this._esc(this._t("chip_ok", { n: count("ok") }))}</span>
          <span class="chip warning">${this._esc(this._t("chip_check", { n: count("warning") }))}</span>
          <span class="chip error">${this._esc(this._t("chip_fault", { n: count("error") }))}</span>
          ${backup.map((o) => `<span class="chip backup">${this._esc(this._t("chip_backup", { output: o.output, backup: o.backup_output }))}</span>`).join("")}
          ${d.online ? "" : `<span class="chip error">${this._esc(this._t("chip_offline"))}</span>`}
        </div>
        <div class="map ${d.online ? "" : "stale"}">${this._svg(layout)}</div>
        ${this._legend(layout)}
        ${d.geometry ? "" : `<div class="hint">${this._esc(this._t("hint_geometry"))}</div>`}
        ${this._details(layout)}`;
    }
    const modes = ["live", "history"]
      .map((m) => `<button data-mode="${m}" class="${this._mode === m ? "on" : ""}">${this._esc(this._t("mode_" + m))}</button>`)
      .join("");
    this.shadowRoot.innerHTML = `
      <style>
        :host { --ok: var(--success-color, #43a047); --warn: var(--warning-color, #ffa000); --err: var(--error-color, #db4437); }
        ha-card { padding: 12px 16px 16px; }
        .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
        .title { font-size: 1.2em; font-weight: 500; }
        button { background: none; border: 1px solid var(--divider-color, #ccc); border-radius: 16px; padding: 4px 12px;
                 color: var(--primary-text-color); cursor: pointer; font: inherit; font-size: 0.85em; }
        .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0; }
        .chip { border-radius: 12px; padding: 2px 10px; font-size: 0.85em; color: #fff; }
        .chip.ok { background: var(--ok); } .chip.warning { background: var(--warn); } .chip.error { background: var(--err); }
        .chip.backup { background: #5f6368; }
        .map svg { width: 100%; height: auto; display: block; background: var(--secondary-background-color, #222); border-radius: 6px; }
        .map.stale { opacity: 0.45; }
        .cab { cursor: pointer; }
        .cab rect { stroke: rgba(0,0,0,0.35); stroke-width: 1; }
        .cab.ok rect { fill: var(--ok); } .cab.warning rect { fill: var(--warn); } .cab.error rect { fill: var(--err); }
        .cab.error rect { animation: blink 1.2s ease-in-out infinite; }
        .cab rect.hatch { fill: url(#nvhatch) !important; stroke: none !important; pointer-events: none; animation: none; }
        .cab.selected rect { stroke: var(--primary-text-color, #fff) !important; stroke-width: 6px !important; }
        .cab text { fill: #fff; text-anchor: middle; dominant-baseline: middle; pointer-events: none; font-family: inherit; font-weight: 600; }
        .cab text.sub { font-weight: 400; opacity: 0.9; }
        .out { fill: none; stroke: var(--primary-text-color, #fff); stroke-opacity: 0.55; stroke-width: 4; stroke-dasharray: 18 10; pointer-events: none; }
        .cut { stroke: #fff; stroke-dasharray: 10 8; stroke-linecap: round; pointer-events: none; opacity: 0.9; }
        .mark { pointer-events: none; }
        @keyframes blink { 50% { opacity: 0.45; } }
        .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 8px 0 0; font-size: 0.82em; color: var(--secondary-text-color); align-items: center; }
        .legend span { display: inline-flex; align-items: center; gap: 6px; }
        .sw { display: inline-block; width: 16px; height: 16px; border-radius: 4px; box-sizing: border-box; font-style: normal; text-align: center; line-height: 14px; font-size: 13px; font-weight: 700; }
        .sw.hatch { background: repeating-linear-gradient(45deg, var(--ok) 0 3px, rgba(255,255,255,0.5) 3px 5px); border: 2px solid ${PURPLE}; }
        .legend .icon { width: 18px; height: 18px; flex: none; }
        .sw.entrymark { background: ${PURPLE}; color: #fff; border-radius: 50%; }
        .msg, .hint { color: var(--secondary-text-color); padding: 8px 0; font-size: 0.9em; }
        .details { margin-top: 10px; padding: 10px 12px; border-radius: 8px; border-left: 6px solid var(--ok);
                   background: var(--secondary-background-color, rgba(127,127,127,0.1)); line-height: 1.5; }
        .details.warning { border-color: var(--warn); } .details.error { border-color: var(--err); }
        .details .backup { margin-top: 4px; padding: 4px 8px; border-radius: 6px; background: rgba(142,36,170,0.15); }
        .details ul { margin: 4px 0 0; padding-left: 20px; }
        .dhead { display: flex; justify-content: space-between; align-items: center; }
        .badge { border-radius: 10px; padding: 0 8px; color: #fff; font-size: 0.8em; }
        .hbtns { display: inline-flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
        .seg { display: inline-flex; }
        .seg button { border-radius: 0; margin-left: -1px; }
        .seg button:first-child { border-radius: 16px 0 0 16px; margin-left: 0; }
        .seg button:last-child { border-radius: 0 16px 16px 0; }
        .seg button.on { background: var(--primary-color, #03a9f4); border-color: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
        .hcontrols { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 0; align-items: center; }
        select { font: inherit; font-size: 0.85em; padding: 4px 8px; border-radius: 8px; border: 1px solid var(--divider-color, #ccc);
                 background: var(--card-background-color, #fff); color: var(--primary-text-color); }
        .chip.neutral { background: #5f6368; }
        .cab.hist.quiet rect { fill: var(--ok); opacity: 0.28; }
        .cab.hist.h-warning rect { fill: var(--warn); } .cab.hist.h-error rect { fill: var(--err); } .cab.hist.h-backup rect { fill: ${PURPLE}; }
        .cab.hist rect { animation: none; }
        .cab.hist.quiet text { opacity: 0.6; }
        .hbadge { fill: rgba(0,0,0,0.55); stroke: #fff; stroke-width: 2px; pointer-events: none; }
        .cab text.hcount { font-weight: 700; }
        .recent { margin-top: 4px; }
        .rtitle { font-weight: 500; margin-bottom: 2px; }
        ul.incs { list-style: none; margin: 4px 0 0; padding: 0; font-size: 0.9em; }
        li.inc { display: flex; gap: 8px; align-items: baseline; padding: 3px 4px; border-radius: 6px; cursor: pointer; }
        li.inc:hover, li.inc.on { background: rgba(127,127,127,0.15); }
        li.inc .dot { flex: none; width: 9px; height: 9px; border-radius: 50%; background: var(--warn); align-self: center; }
        li.inc.error .dot { background: var(--err); } li.inc.backup .dot { background: ${PURPLE}; }
        li.inc .when { color: var(--secondary-text-color); font-variant-numeric: tabular-nums; white-space: nowrap; }
        .badge.ok { background: var(--ok); } .badge.warning { background: var(--warn); } .badge.error { background: var(--err); }
      </style>
      <ha-card>
        <div class="head">
          <span class="title">${this._esc(title)}</span>
          <span class="hbtns"><span class="seg" title="${this._esc(this._t("mode_title"))}">${modes}</span>
          <button id="view" title="${this._esc(this._t("view_title"))}">${this._esc(this._t(this._view === "back" ? "view_back" : "view_front"))}</button></span>
        </div>
        ${body}
      </ha-card>`;
    this.shadowRoot.getElementById("view").addEventListener("click", () => {
      this._view = this._view === "back" ? "front" : "back";
      this._render();
    });
    this.shadowRoot.querySelectorAll("[data-mode]").forEach((el) =>
      el.addEventListener("click", () => {
        if (this._mode === el.dataset.mode) return;
        this._mode = el.dataset.mode;
        if (this._mode === "history") this._loadHistory();
        this._render();
      }),
    );
    const range = this.shadowRoot.getElementById("hrange");
    if (range) {
      range.addEventListener("change", () => {
        this._hours = Number(range.value);
        this._history = null;
        this._loadHistory();
        this._render();
      });
    }
    const kind = this.shadowRoot.getElementById("hkind");
    if (kind) {
      kind.addEventListener("change", () => {
        this._kind = kind.value;
        this._render();
      });
    }
    const clear = this.shadowRoot.getElementById("hclear");
    if (clear) clear.addEventListener("click", () => this._clearHistory());
    this.shadowRoot.querySelectorAll("[data-pick]").forEach((el) =>
      el.addEventListener("click", () => {
        this._selected = el.dataset.pick;
        this._group = null;
        this._render();
      }),
    );
    this.shadowRoot.querySelectorAll("[data-group]").forEach((el) =>
      el.addEventListener("click", () => {
        this._group = this._group === el.dataset.group ? null : el.dataset.group;
        this._render();
      }),
    );
    this.shadowRoot.querySelectorAll(".cab").forEach((el) =>
      el.addEventListener("click", () => {
        this._selected = this._selected === el.dataset.id ? null : el.dataset.id;
        this._group = null;
        this._render();
      }),
    );
  }
}

if (!customElements.get("novastar-screen-card")) {
  customElements.define("novastar-screen-card", NovaStarScreenCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "novastar-screen-card",
    name: "NovaStar screen map",
    description: "Live map of every LED cabinet, coloured by status.",
    preview: false,
    documentationURL: "https://github.com/AvenproTeam/ha-novastar-vx",
  });
}
