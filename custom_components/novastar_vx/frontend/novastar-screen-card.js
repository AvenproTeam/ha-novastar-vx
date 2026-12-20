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
  },
};

const PURPLE = "#8e24aa";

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
          ],
        },
      ],
      computeLabel: (s) =>
        ({
          entry_id: t("ed_entry"),
          title: t("ed_title"),
          view: t("ed_view"),
          hide_labels: t("ed_hide"),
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
      this._render();
    }, msg);
    this._unsub.catch((err) => {
      this._error = (err && err.message) || this._t("load_error");
      this._unsub = null;
      this._render();
    });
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

  _svg(layout) {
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
      const sel = this._selected === card.id ? " selected" : "";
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
      body = `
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
        .badge.ok { background: var(--ok); } .badge.warning { background: var(--warn); } .badge.error { background: var(--err); }
      </style>
      <ha-card>
        <div class="head">
          <span class="title">${this._esc(title)}</span>
          <button id="view" title="${this._esc(this._t("view_title"))}">${this._esc(this._t(this._view === "back" ? "view_back" : "view_front"))}</button>
        </div>
        ${body}
      </ha-card>`;
    this.shadowRoot.getElementById("view").addEventListener("click", () => {
      this._view = this._view === "back" ? "front" : "back";
      this._render();
    });
    this.shadowRoot.querySelectorAll(".cab").forEach((el) =>
      el.addEventListener("click", () => {
        this._selected = this._selected === el.dataset.id ? null : el.dataset.id;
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
