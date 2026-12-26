/* Page web de contrôle de PS5 Fedora - Download Manager.
 * Tout passe par l'API JSON du serveur local (app/ps5dl/webserver.py).
 * Chaque section reprend les paramètres et actions de l'application :
 * un changement ici s'applique tout de suite dans la fenêtre GTK.
 */

"use strict";

const state = {
  dlSel: new Set(),
  trSel: new Set(),
  dlAddOpen: false,
  trAddOpen: false,
  texts: {},
  lang: "en",
  dir: "ltr",
  languages: [],
  appName: "PS5 Fedora - Download Manager",
  version: "",
  data: null,
  schema: null,
  values: null,
  account: null,
  logs: [],
  logSeq: 0,
  section: "dashboard",
  rendered: null,
  settingsLoading: false,
  timer: null,
  auth: { required: false, logged_in: true, user: "" },
  ftp: {
    sites: [],
    siteId: "",
    localPath: "",
    remotePath: "/",
    local: [],
    remote: [],
    localSel: null,
    remoteSel: null,
    localLoaded: false,
    editing: null,
  },
  torrentAvailable: true,
};

const SECTIONS = [
  ["dashboard", "web.nav.dashboard", "▦"],
  ["settings", "web.nav.settings", "⚙"],
  ["downloads", "downloads.title", "⬇"],
  ["ftp", "nav.ftp", "⇄"],
  ["torrent", "nav.torrent", "⚡"],
  ["terminal", "terminal.title", ">_"],
  ["updates", "home.tab.updates", "⟳"],
  ["account", "settings.section.account", "☺"],
  ["app", "web.nav.app", "ℹ"],
];

const STATUS_KEYS = {
  queued: "downloads.status.queued",
  running: "downloads.status.running",
  paused: "downloads.status.paused",
  done: "downloads.status.done",
  error: "downloads.status.error",
  cancelled: "downloads.status.cancelled",
};

/* ------------------------------------------------------------------ outils */

function t(key, vars) {
  let text = state.texts[key] || key;
  if (vars) {
    for (const name of Object.keys(vars)) {
      text = text.split("{" + name + "}").join(String(vars[name]));
    }
  }
  return text;
}

function esc(value) {
  return String(value === null || value === undefined ? "" : value).replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = String(message);
  el.classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.add("hidden"), 3500);
}

function humanSize(value) {
  const size = Number(value || 0);
  if (!size) return "0 o";
  const units = ["o", "Ko", "Mo", "Go"];
  let index = 0;
  let current = size;
  while (current >= 1024 && index < units.length - 1) {
    current /= 1024;
    index += 1;
  }
  return index === 0 ? `${current.toFixed(0)} o` : `${current.toFixed(1)} ${units[index]}`;
}

async function api(path, options) {
  const opts = options || {};
  const init = {
    method: opts.method || "GET",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
  };
  if (opts.body !== undefined) init.body = JSON.stringify(opts.body);
  const response = await fetch(path, init);
  let data = {};
  try {
    data = await response.json();
  } catch (err) {
    data = { ok: false, error: "HTTP " + response.status };
  }
  if (response.status === 401) {
    showLogin();
    throw new Error(data.error || "auth");
  }
  if (!response.ok || data.ok === false) {
    throw new Error(data.error || ("HTTP " + response.status));
  }
  return data;
}

/* ------------------------------------------------------------- connexion */

async function loadTextsOnly() {
  try {
    const response = await fetch("/api/lang", { credentials: "same-origin" });
    const data = await response.json();
    // Garde les textes actuels si la réponse n'est pas valide.
    if (!response.ok || !data || !data.texts) return;
    state.texts = data.texts;
    state.lang = data.code || "en";
    state.dir = data.dir || "ltr";
    state.languages = data.languages || [];
    state.appName = data.app_name || state.appName;
    state.version = data.version || "";
    state.schema = null;
  } catch (err) {
    /* garde les textes actuels */
  }
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.dir;
}

function showLogin() {
  stopPolling();
  document.getElementById("app").classList.add("hidden");
  const login = document.getElementById("login");
  login.classList.remove("hidden");
  loadTextsOnly().then(() => {
    document.getElementById("login-title").textContent = t("web.login.title");
    document.getElementById("login-sub").textContent = t("web.login.subtitle");
    document.getElementById("login-user-label").textContent = t("web.login.user");
    document.getElementById("login-pass-label").textContent = t("web.login.password");
    document.getElementById("login-submit").textContent = t("web.login.submit");
    document.getElementById("login-error").textContent = "";
  });
}

async function submitLogin(event) {
  event.preventDefault();
  const user = document.getElementById("login-user").value.trim();
  const password = document.getElementById("login-pass").value;
  try {
    const response = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ user, password }),
    });
    const data = await response.json();
    if (!response.ok || !data.ok) {
      document.getElementById("login-error").textContent = data.error || t("web.login.error");
      return;
    }
    document.getElementById("login-pass").value = "";
    await startApp();
  } catch (err) {
    document.getElementById("login-error").textContent = t("web.login.error");
  }
}

async function logout() {
  try {
    await fetch("/api/logout", { method: "POST", credentials: "same-origin" });
  } catch (err) { /* rien */ }
  showLogin();
}

/* ------------------------------------------------------------ démarrage */

async function startApp() {
  const authResponse = await fetch("/api/auth", { credentials: "same-origin" });
  state.auth = await authResponse.json();
  if (state.auth.required && !state.auth.logged_in) {
    showLogin();
    return;
  }
  document.getElementById("login").classList.add("hidden");
  document.getElementById("app").classList.remove("hidden");
  await loadLang();
  await refreshState(true);
  startPolling();
}

async function loadLang() {
  const data = await api("/api/lang");
  state.texts = data.texts || {};
  state.lang = data.code || "en";
  state.dir = data.dir || "ltr";
  state.languages = data.languages || [];
  state.appName = data.app_name || state.appName;
  state.version = data.version || state.version;
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.dir;
  renderChrome();
}

function renderChrome() {
  document.getElementById("app-name").textContent = state.appName;
  document.getElementById("version").textContent = "v" + state.version;
  const select = document.getElementById("lang-select");
  select.title = t("settings.language");
  select.innerHTML = state.languages
    .map((item) => `<option value="${esc(item[0])}" ${item[0] === state.lang ? "selected" : ""}>${esc(item[1])}</option>`)
    .join("");
  const userChip = document.getElementById("user-chip");
  const logoutButton = document.getElementById("logout-btn");
  if (state.auth && state.auth.required) {
    userChip.textContent = state.auth.user || "";
    userChip.classList.remove("hidden");
    logoutButton.textContent = t("login.logout");
    logoutButton.classList.remove("hidden");
  } else {
    userChip.classList.add("hidden");
    logoutButton.classList.add("hidden");
  }
  renderNav();
  applyWebTheme();
}

function renderNav() {
  const nav = document.getElementById("nav");
  nav.innerHTML = SECTIONS.map((item) => (
    `<button type="button" data-section="${item[0]}" class="${item[0] === state.section ? "active" : ""}">` +
    `<span class="nav-icon">${item[2]}</span><span>${esc(t(item[1]))}</span></button>`
  )).join("");
  nav.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => openSection(button.dataset.section));
  });
}

function openSection(section) {
  state.section = section;
  renderNav();
  renderPanel();
  if (section === "settings") loadSettings();
  if (section === "terminal") pollLogs();
}

/* --------------------------------------------------------------- état */

async function refreshState(first) {
  try {
    const data = await api("/api/state");
    state.data = data.state;
    // Ne reconstruire le panneau que s'il a changé de section ou de langue.
    // Sinon une saisie en cours (compte, URL, terminal) serait effacée.
    const rendered = state.rendered || {};
    const settingsStale = state.section === "settings" && !state.schema && !state.settingsLoading;
    if (first || rendered.section !== state.section || rendered.lang !== state.lang || settingsStale) {
      renderChrome();
      renderPanel();
    } else {
      updateLive();
    }
  } catch (err) {
    /* 401 déjà traité */
  }
}

function startPolling() {
  stopPolling();
  state.timer = setInterval(async () => {
    await refreshState(false);
    if (state.section === "terminal") await pollLogs();
  }, 1500);
}

function stopPolling() {
  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
  }
}

async function loadSettings() {
  if (state.settingsLoading) return;
  state.settingsLoading = true;
  try {
    const data = await api("/api/settings");
    state.schema = data.schema;
    state.values = data.values;
    state.account = data.account;
  } catch (err) {
    return;
  } finally {
    state.settingsLoading = false;
  }
  renderSettings();
}

async function setSetting(key, value) {
  try {
    const data = await api("/api/settings", { method: "POST", body: { key, value } });
    state.values = data.values;
    toast(t("web.settings.saved"));
    if (key === "language") {
      await loadLang();
      await loadSettings();
      renderPanel();
    }
  } catch (err) {
    toast(err.message);
    await loadSettings();
  }
}

/* -------------------------------------------------------------- panneaux */

function renderPanel() {
  const panel = document.getElementById("panel");
  const section = state.section;
  state.rendered = { section, lang: state.lang };
  if (section === "dashboard") {
    panel.innerHTML = dashboardHtml();
  } else if (section === "settings") {
    panel.innerHTML = `<h1>${esc(t("web.nav.settings"))}</h1><p class="sub">${esc(t("web.settings.sub"))}</p><div id="settings-body"><div class="card">${esc(t("common.loading"))}</div></div>`;
    if (state.schema) renderSettings();
    else loadSettings();
  } else if (section === "downloads") {
    const kindOptions = KIND_CHOICES.map((item) => `<option value="${esc(item[0])}">${esc(t(item[1]))}</option>`).join("");
    panel.innerHTML = `<h1>${esc(t("downloads.title"))}</h1>` +
      `<div class="card queue-card"><div class="toolbar">` +
      `<button type="button" id="downloads-add-toggle" class="tool-btn${state.dlAddOpen ? " active" : ""}" title="${esc(t("downloads.add.toggle_hint"))}"><span class="tool-icon">＋</span><span>${esc(t("downloads.toolbar.add_url"))}</span></button>` +
      `<span class="tool-sep"></span>` +
      `<button type="button" id="downloads-start-all" class="tool-btn"><span class="tool-icon">▶</span><span>${esc(t("downloads.toolbar.start_queue"))}</span></button>` +
      `<button type="button" id="downloads-stop-queue" class="tool-btn"><span class="tool-icon">⏸</span><span>${esc(t("downloads.toolbar.stop_queue"))}</span></button>` +
      `<button type="button" id="downloads-stop-all" class="tool-btn"><span class="tool-icon">⏹</span><span>${esc(t("downloads.toolbar.stop_all"))}</span></button>` +
      `<span class="tool-sep"></span>` +
      `<button type="button" id="downloads-open" class="tool-btn"><span class="tool-icon">📂</span><span>${esc(t("downloads.toolbar.open_folder"))}</span></button>` +
      `<button type="button" id="downloads-settings" class="tool-btn"><span class="tool-icon">⚙</span><span>${esc(t("downloads.toolbar.settings"))}</span></button>` +
      `</div>` +
      `<div id="downloads-add-form" class="dl-add-form${state.dlAddOpen ? "" : " hidden"}">` +
      `<input type="url" id="download-url" placeholder="${esc(t("web.downloads.url_placeholder"))}" style="flex:1 1 320px">` +
      `<select id="download-kind" style="max-width:220px" title="${esc(t("downloads.add.kind"))}">${kindOptions}</select>` +
      `<button type="button" id="download-add" class="btn primary">＋ ${esc(t("downloads.add.button"))}</button></div>` +
      `<div id="downloads-selection" class="selection-bar hidden">` +
      `<span id="downloads-selected-count"></span><div class="inline">` +
      `<button type="button" class="btn small" data-bulk="resume">▶ ${esc(t("downloads.resume"))}</button>` +
      `<button type="button" class="btn small" data-bulk="pause">⏸ ${esc(t("downloads.pause"))}</button>` +
      `<button type="button" class="btn small" data-bulk="remove" title="${esc(t("downloads.action.remove_list.hint"))}">${esc(t("downloads.action.remove_list"))}</button>` +
      `<button type="button" class="btn small danger" data-bulk="delete" title="${esc(t("downloads.action.delete_file.hint"))}">${esc(t("downloads.action.delete_file"))}</button>` +
      `</div></div></div>` +
      `<div class="card table-card dl-list-card"><table class="dl-table"><thead><tr>` +
      `<th class="dl-check"><input type="checkbox" id="downloads-select-all" title="${esc(t("downloads.select_all"))}"></th>` +
      `<th>${esc(t("downloads.col.name"))}</th><th>${esc(t("downloads.col.size"))}</th><th>${esc(t("downloads.col.status"))}</th>` +
      `<th>${esc(t("downloads.col.speed"))}</th><th>${esc(t("downloads.col.eta"))}</th><th>${esc(t("downloads.col.added"))}</th><th>${esc(t("downloads.col.actions"))}</th>` +
      `</tr></thead><tbody id="downloads-body"></tbody></table>` +
      `<div class="list-footer"><span id="downloads-footer-count"></span><span id="downloads-footer-speed"></span></div></div>`;
    document.getElementById("downloads-add-toggle").addEventListener("click", () => {
      state.dlAddOpen = !state.dlAddOpen;
      document.getElementById("downloads-add-toggle").classList.toggle("active", state.dlAddOpen);
      document.getElementById("downloads-add-form").classList.toggle("hidden", !state.dlAddOpen);
      if (state.dlAddOpen) document.getElementById("download-url").focus();
    });
    document.getElementById("download-add").addEventListener("click", addDownload);
    document.getElementById("download-url").addEventListener("keydown", (event) => {
      if (event.key === "Enter") addDownload();
    });
    document.getElementById("downloads-start-all").addEventListener("click", () => runAction("dl.resume_all", t("dl.action.resume_all"), false));
    document.getElementById("downloads-stop-queue").addEventListener("click", () => runAction("dl.pause_all", t("dl.action.pause_all"), false));
    document.getElementById("downloads-stop-all").addEventListener("click", () => downloadsAction("cancel_all", 0));
    document.getElementById("downloads-open").addEventListener("click", () => runAction("dl.open_folder", t("downloads.open_folder"), false));
    document.getElementById("downloads-settings").addEventListener("click", () => openSection("settings"));
    document.getElementById("downloads-select-all").addEventListener("change", (event) => {
      const items = (state.data && state.data.downloads) || [];
      state.dlSel.clear();
      if (event.target.checked) items.forEach((item) => state.dlSel.add(item.id));
      renderDownloads();
    });
    panel.querySelectorAll("button[data-bulk]").forEach((button) => {
      button.addEventListener("click", () => downloadsBulk(button.dataset.bulk));
    });
    renderDownloads();
  } else if (section === "ftp") {
    if (!state.ftp.localLoaded) {
      state.ftp.localLoaded = true;
      ftpLoadLocal("");
    }
    renderFtpPanel();
    loadFtpSites().then(() => {
      const panel = document.getElementById("panel");
      if (panel && state.section === "ftp") renderFtpPanel();
    });
  } else if (section === "torrent") {
    panel.innerHTML = `<h1>${esc(t("nav.torrent"))}</h1><p class="sub">${esc(t("torrents.add.sub"))}</p>` +
      `<div class="card queue-card"><div class="toolbar">` +
      `<button type="button" id="torrent-add-toggle" class="tool-btn${state.trAddOpen ? " active" : ""}" title="${esc(t("downloads.add.toggle_hint"))}"><span class="tool-icon">＋</span><span>${esc(t("torrents.toolbar.add"))}</span></button>` +
      `<span class="tool-sep"></span>` +
      `<button type="button" id="torrent-start-all" class="tool-btn"><span class="tool-icon">▶</span><span>${esc(t("torrents.toolbar.start_queue"))}</span></button>` +
      `<button type="button" id="torrent-stop-queue" class="tool-btn"><span class="tool-icon">⏸</span><span>${esc(t("torrents.toolbar.stop_queue"))}</span></button>` +
      `<button type="button" id="torrent-stop-all" class="tool-btn"><span class="tool-icon">⏹</span><span>${esc(t("torrents.toolbar.stop_all"))}</span></button>` +
      `<span class="tool-sep"></span>` +
      `<button type="button" id="torrent-open" class="tool-btn"><span class="tool-icon">📂</span><span>${esc(t("torrents.toolbar.open_folder"))}</span></button>` +
      `<button type="button" id="torrent-settings" class="tool-btn"><span class="tool-icon">⚙</span><span>${esc(t("torrents.toolbar.settings"))}</span></button>` +
      `</div>` +
      `<p id="torrent-unavailable" class="sub hidden">${esc(t("torrents.unavailable.sub"))}</p>` +
      `<div id="torrent-add-form" class="dl-add-form${state.trAddOpen ? "" : " hidden"}">` +
      `<div class="inline"><input type="text" id="torrent-magnet" placeholder="magnet:?xt=urn:btih:…" style="flex:1 1 320px">` +
      `<button type="button" id="torrent-add-magnet" class="btn primary">＋ ${esc(t("torrents.add.button"))}</button></div>` +
      `<div class="inline" style="margin-top:10px"><input type="text" id="torrent-path" placeholder="${esc(t("torrents.file.placeholder"))}" style="flex:1 1 280px">` +
      `<input type="file" id="torrent-file" accept=".torrent" style="max-width:240px">` +
      `<button type="button" id="torrent-add-file" class="btn">${esc(t("torrents.add.button"))}</button></div></div>` +
      `<div id="torrent-selection" class="selection-bar hidden">` +
      `<span id="torrent-selected-count"></span><div class="inline">` +
      `<button type="button" class="btn small" data-tbulk="resume">▶ ${esc(t("torrents.resume"))}</button>` +
      `<button type="button" class="btn small" data-tbulk="pause">⏸ ${esc(t("torrents.pause"))}</button>` +
      `<button type="button" class="btn small" data-tbulk="remove" title="${esc(t("torrents.action.remove_list.hint"))}">${esc(t("torrents.action.remove_list"))}</button>` +
      `<button type="button" class="btn small danger" data-tbulk="delete" title="${esc(t("torrents.action.delete_file.hint"))}">${esc(t("torrents.action.delete_file"))}</button>` +
      `</div></div></div>` +
      `<div class="card table-card dl-list-card"><table class="dl-table"><thead><tr>` +
      `<th class="dl-check"><input type="checkbox" id="torrent-select-all" title="${esc(t("torrents.select_all"))}"></th>` +
      `<th>${esc(t("torrents.col.name"))}</th><th>${esc(t("torrents.col.size"))}</th><th>${esc(t("torrents.col.status"))}</th>` +
      `<th>${esc(t("torrents.col.speed"))}</th><th>${esc(t("torrents.col.eta"))}</th><th>${esc(t("torrents.col.added"))}</th><th>${esc(t("torrents.col.actions"))}</th>` +
      `</tr></thead><tbody id="torrents-body"></tbody></table>` +
      `<div class="list-footer"><span id="torrents-footer-count"></span><span id="torrents-footer-speed"></span></div></div>`;
    document.getElementById("torrent-add-toggle").addEventListener("click", () => {
      state.trAddOpen = !state.trAddOpen;
      document.getElementById("torrent-add-toggle").classList.toggle("active", state.trAddOpen);
      document.getElementById("torrent-add-form").classList.toggle("hidden", !state.trAddOpen);
    });
    document.getElementById("torrent-add-magnet").addEventListener("click", addTorrentMagnet);
    document.getElementById("torrent-magnet").addEventListener("keydown", (event) => {
      if (event.key === "Enter") addTorrentMagnet();
    });
    document.getElementById("torrent-add-file").addEventListener("click", addTorrentFile);
    document.getElementById("torrent-start-all").addEventListener("click", () => torrentsAction("resume_all", ""));
    document.getElementById("torrent-stop-queue").addEventListener("click", () => torrentsAction("pause_all", ""));
    document.getElementById("torrent-stop-all").addEventListener("click", () => torrentsAction("pause_all", ""));
    document.getElementById("torrent-open").addEventListener("click", () => runAction("dl.open_folder", t("torrents.toolbar.open_folder"), false));
    document.getElementById("torrent-settings").addEventListener("click", () => openSection("settings"));
    document.getElementById("torrent-select-all").addEventListener("change", (event) => {
      const items = (state.data && state.data.torrents) || [];
      state.trSel.clear();
      if (event.target.checked) items.forEach((item) => state.trSel.add(String(item.id)));
      renderTorrents();
    });
    panel.querySelectorAll("button[data-tbulk]").forEach((button) => {
      button.addEventListener("click", () => torrentsBulk(button.dataset.tbulk));
    });
    renderTorrents();
  } else if (section === "terminal") {
    panel.innerHTML = `<h1>${esc(t("terminal.title"))}</h1><p class="sub">${esc(t("web.terminal.sub"))}</p>` +
      `<div class="card"><div class="terminal-log" id="terminal-log"></div>` +
      `<div class="inline" style="margin-top:10px">` +
      `<input type="text" id="terminal-input" placeholder="${esc(t("web.terminal.placeholder"))}" style="flex:1 1 240px">` +
      `<button type="button" id="terminal-send" class="btn primary">${esc(t("web.terminal.send"))}</button>` +
      `<button type="button" id="terminal-stop" class="btn danger">${esc(t("terminal.stop"))}</button>` +
      `<button type="button" id="terminal-clear" class="btn">${esc(t("terminal.clear"))}</button></div></div>`;
    renderTerminalLogs();
    document.getElementById("terminal-send").addEventListener("click", sendCommand);
    document.getElementById("terminal-input").addEventListener("keydown", (event) => {
      if (event.key === "Enter") sendCommand();
    });
    document.getElementById("terminal-stop").addEventListener("click", async () => {
      try { await api("/api/command/stop", { method: "POST", body: {} }); } catch (err) { toast(err.message); }
    });
    document.getElementById("terminal-clear").addEventListener("click", async () => {
      try {
        await api("/api/logs/clear", { method: "POST", body: {} });
        state.logs = [];
        state.logSeq = 0;
        renderTerminalLogs();
      } catch (err) { toast(err.message); }
    });
  } else if (section === "updates") {
    panel.innerHTML = `<h1>${esc(t("home.tab.updates"))}</h1><div id="updates-body"></div>`;
    renderUpdates();
  } else if (section === "account") {
    panel.innerHTML = `<h1>${esc(t("settings.section.account"))}</h1><p class="sub">${esc(t("account.sub"))}</p>` +
      `<div class="card"><div class="row"><div class="row-text"><strong>${esc(t("account.status"))}</strong><small id="account-status"></small></div></div>` +
      `<div class="row"><div class="row-text"><strong>${esc(t("account.user"))}</strong></div><input type="text" id="account-user" autocomplete="username"></div>` +
      `<div class="row"><div class="row-text"><strong>${esc(t("account.password"))}</strong><small>${esc(t("web.account.password_hint"))}</small></div><input type="password" id="account-password" autocomplete="new-password"></div>` +
      `<div class="inline" style="margin-top:12px"><button type="button" id="account-save" class="btn primary">${esc(t("account.save"))}</button>` +
      `<button type="button" id="account-remove" class="btn danger">${esc(t("account.remove"))}</button></div></div>`;
    fillAccount(true);
    document.getElementById("account-save").addEventListener("click", saveAccount);
    document.getElementById("account-remove").addEventListener("click", removeAccount);
  } else if (section === "app") {
    panel.innerHTML = appHtml();
    document.getElementById("uninstall-button").addEventListener("click", uninstallApp);
  }
}

/* ------------------------------------------------------------ tableau de bord */

function dashMetric(icon, tone, label, value, detail) {
  return `<div class="card dash-metric">` +
    `<span class="dash-metric-icon tone-${tone}">${icon}</span>` +
    `<div class="dash-metric-text"><small>${esc(label)}</small><strong>${esc(value)}</strong>` +
    (detail ? `<span>${esc(detail)}</span>` : "") + `</div></div>`;
}

function dashToolRow(label, ok, stateText, tip) {
  return `<div class="dash-tool"${tip ? ` title="${esc(tip)}"` : ""}><span class="dash-dot ${ok ? "ok" : "missing"}"></span>` +
    `<span class="dash-tool-name">${esc(label)}</span>` +
    `<span class="dash-tool-state">${esc(stateText)}</span></div>`;
}

function dashItemRow(item) {
  const status = item.status || "queued";
  const progress = Math.max(0, Math.min(1, Number(item.progress != null ? item.progress : 0)));
  const percent = Math.round(progress * 100);
  const type = fileType(item);
  const statusText = status === "queued" ? t("downloads.status.added") : t(STATUS_KEYS[status] || "downloads.status.added");
  const details = [statusText];
  if (status === "running") details.push(humanSpeed(item.speed));
  if (status === "running" && item.eta) details.push(t("downloads.eta.left", { eta: humanEta(item.eta) }));
  const total = Number(item.total || 0);
  if (total) details.push(humanSize(total));
  return `<div class="dash-item">` +
    `<span class="dl-icon type-${type}">${TYPE_ICONS[type] || TYPE_ICONS.other}</span>` +
    `<div class="dash-item-main">` +
    `<div class="dash-item-head"><strong title="${esc(item.name)}">${esc(item.name)}</strong><span>${percent} %</span></div>` +
    `<div class="progress ${esc(status)}"><span style="width:${percent}%"></span></div>` +
    `<div class="dash-item-sub">${esc(details.join(" · "))}</div>` +
    `</div></div>`;
}

function dashTorrentRow(item) {
  const status = String(item.status || "paused");
  const progress = Math.max(0, Math.min(1, Number(item.progress || 0)));
  const percent = Math.round(progress * 100);
  const details = [t("torrents.status." + status)];
  if (item.down_speed) details.push("⬇ " + humanSpeed(item.down_speed));
  if (item.up_speed) details.push("⬆ " + humanSpeed(item.up_speed));
  return `<div class="dash-item">` +
    `<span class="dl-icon type-torrent">${TYPE_ICONS.torrent}</span>` +
    `<div class="dash-item-main">` +
    `<div class="dash-item-head"><strong title="${esc(item.name)}">${esc(item.name)}</strong><span>${percent} %</span></div>` +
    `<div class="progress ${esc(status)}"><span style="width:${percent}%"></span></div>` +
    `<div class="dash-item-sub">${esc(details.join(" · "))}</div>` +
    `</div></div>`;
}

function dashHistoryRow(entry) {
  const name = String(entry.name || entry.url || "");
  const stamp = Number(entry.time || 0);
  let when = "";
  if (stamp) {
    try {
      when = new Date(stamp * 1000).toLocaleString(state.lang || undefined, {
        day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
      });
    } catch (err) { when = ""; }
  }
  const size = entry.size ? humanSize(entry.size) : "";
  const meta = [when, size].filter(Boolean).join(" · ");
  return `<div class="dash-history-row"><span class="dash-history-icon">✓</span>` +
    `<div class="dash-history-text"><strong title="${esc(name)}">${esc(name)}</strong>` +
    (meta ? `<small>${esc(meta)}</small>` : "") + `</div></div>`;
}

function dashboardHtml() {
  const data = state.data;
  if (!data) return `<div class="card">${esc(t("common.loading"))}</div>`;
  const app = data.app || {};
  const update = data.update || {};
  const task = data.task || {};
  const web = data.web || {};
  const stats = data.download_stats || {};
  const tstats = data.torrent_stats || {};
  const items = data.downloads || [];
  const torrents = data.torrents || [];
  const history = data.history || [];
  const caps = data.capabilities || {};
  const ftpSites = data.ftp_sites || [];
  const languageName = state.languages.find((item) => item[0] === data.language);
  const language = languageName ? languageName[1] : (data.language || "");
  const mode = t("info.mode." + (app.install_mode || "dev"));
  const updateInfo = update.info || {};
  const updateAvailable = Boolean(update.available);
  const updateStatus = String(update.status || "idle");
  const updateText = updateAvailable
    ? t("updates.version_available", { version: updateInfo.version || "" })
    : ((updateStatus !== "idle" && update.message) ? update.message : t("updates.status.idle"));
  const totalSpeed = Number(stats.speed || 0) + Number(tstats.down_speed || 0);
  const limit = Number(stats.speed_limit || 0);
  const activeDownloads = Number(stats.active || 0) + Number(stats.queued || 0);

  let html = `<section class="dash-hero">` +
    `<div class="dash-hero-main">` +
    `<span class="dash-eyebrow">${esc(app.name || state.appName)}</span>` +
    `<h1>${esc(t("web.nav.dashboard"))}</h1>` +
    `<p class="sub">${esc(t("web.dashboard.sub"))}</p>` +
    `<div class="dash-pills">` +
    `<span class="dash-pill accent">v${esc(app.version || "")} · ${esc(mode)}</span>` +
    `<span class="dash-pill${updateAvailable ? " warn" : ""}">${updateAvailable ? "⬆ " : ""}${esc(updateText)}</span>` +
    `<span class="dash-pill${data.account && data.account.protected ? " ok" : ""}">${data.account && data.account.protected ? esc(t("account.protected", { user: data.account.user })) : esc(t("account.open"))}</span>` +
    (task.running ? `<span class="dash-pill warn">${esc(t("web.dashboard.task.running"))}</span>` : "") +
    `</div>` +
    `<div class="dash-hero-actions">` +
    (updateAvailable
      ? `<button type="button" class="btn primary" data-dash="install_update">⬆ ${esc(t("updates.install"))}</button>`
      : `<button type="button" class="btn primary" data-dash="check_update"${updateStatus === "checking" ? " disabled" : ""}>⟳ ${esc(t(updateStatus === "checking" ? "updates.checking" : "updates.check"))}</button>`) +
    `<button type="button" class="btn" data-goto="downloads">⬇ ${esc(t("downloads.title"))}</button>` +
    `<button type="button" class="btn" data-goto="torrent">${TYPE_ICONS.torrent} ${esc(t("nav.torrent"))}</button>` +
    `<button type="button" class="btn" data-goto="settings">⚙ ${esc(t("web.nav.settings"))}</button>` +
    `</div></div>` +
    `<div class="dash-hero-side">` +
    `<div class="dash-side-item"><small>${esc(t("settings.api_enabled"))}</small><strong>${web.running ? esc(window.location.origin + "/") : esc(t("info.web.off"))}</strong></div>` +
    `<div class="dash-side-item"><small>${esc(t("web.dashboard.folder"))}</small><strong title="${esc(stats.folder || "")}">${esc(stats.folder || "—")}</strong></div>` +
    `<div class="dash-side-item"><small>${esc(t("info.language"))}</small><strong>${esc(language)}</strong></div>` +
    `</div></section>`;

  html += `<section class="dash-metrics">` +
    dashMetric("⬇", "blue", t("web.dashboard.active"), String(activeDownloads),
      t("web.dashboard.active_detail", { running: stats.active || 0, queued: stats.queued || 0, done: stats.done || 0 })) +
    dashMetric(TYPE_ICONS.torrent, "violet", t("web.dashboard.torrents"), String(tstats.total || torrents.length || 0),
      t("web.dashboard.torrents_detail", { active: tstats.active || 0, done: tstats.done || 0 })) +
    dashMetric("⤓", "green", t("web.dashboard.speed"), humanSpeed(totalSpeed),
      limit ? t("web.dashboard.limit", { speed: limit + " Ko/s" }) : t("web.dashboard.unlimited")) +
    dashMetric("🕘", "amber", t("web.dashboard.history"), String(stats.history || 0), t("web.dashboard.history_detail")) +
    `</section>`;

  // Actions rapides + outils : les actions de l'application, au bon endroit.
  const quick = [
    ["dl.resume_all", "▶", t("downloads.toolbar.start_queue"), ""],
    ["dl.pause_all", "⏸", t("downloads.toolbar.stop_queue"), ""],
    ["dl.cancel_all", "⏹", t("downloads.toolbar.stop_all"), ""],
    ["dl.open_folder", "📂", t("dl.action.open_folder"), ""],
    ["dl.clear_finished", "🧹", t("dl.action.clear_finished"), ""],
    ["dl.clear_history", "✕", t("dl.action.clear_history"), "danger"],
  ];
  html += `<div class="dash-grid">` +
    `<section class="card dash-quick"><h2>${esc(t("web.dashboard.quick"))}</h2><div class="dash-quick-grid">` +
    quick.map((entry) =>
      `<button type="button" class="dash-quick-btn${entry[3] ? " danger" : ""}" data-dash="${esc(entry[0])}" data-label="${esc(entry[2])}">` +
      `<span class="dash-quick-icon">${entry[1]}</span><span>${esc(entry[2])}</span></button>`
    ).join("") +
    `</div></section>` +
    `<section class="card dash-tools"><h2>${esc(t("web.dashboard.tools"))}</h2>` +
    dashToolRow("yt-dlp", Boolean(caps.yt_dlp), caps.yt_dlp ? (caps.yt_dlp_version ? caps.yt_dlp_version : t("web.dashboard.installed")) : t("web.dashboard.missing")) +
    dashToolRow("ffmpeg", Boolean(caps.ffmpeg), caps.ffmpeg ? t("web.dashboard.installed") : t("web.dashboard.missing")) +
    dashToolRow("libtorrent", Boolean(caps.libtorrent), caps.libtorrent ? t("web.dashboard.installed") : t("web.dashboard.missing"), caps.libtorrent ? "" : (caps.libtorrent_error || "")) +
    `<div class="dash-tool"><span class="dash-tool-icon">⇄</span><span class="dash-tool-name">${esc(t("nav.ftp"))}</span>` +
    `<span class="dash-tool-state">${esc(t("web.dashboard.ftp_sites", { count: ftpSites.length }))}</span></div>` +
    ((!caps.yt_dlp || !caps.ffmpeg || !caps.libtorrent)
      ? `<button type="button" class="btn small primary dash-install-btn" data-dash="dl.install_tools" data-label="${esc(t("dl.action.install_tools"))}">⬇ ${esc(t("dl.action.install_tools"))}</button>`
      : "") +
    `</section></div>`;

  // Transferts en cours et historique récent.
  const currentDownloads = items.filter((item) => item.status !== "done").slice(0, 5);
  const activeTorrents = torrents.filter((item) => item.status === "downloading" || item.status === "checking").slice(0, 3);
  const noActivity = !currentDownloads.length && !activeTorrents.length;
  html += `<div class="dash-grid wide">` +
    `<section class="card dash-activity"><div class="dash-card-head"><h2>${esc(t("web.dashboard.activity"))}</h2>` +
    `<button type="button" class="dash-link" data-goto="downloads">${esc(t("web.dashboard.see_all"))} →</button></div>` +
    (noActivity
      ? `<p class="sub dash-empty">${esc(t("web.dashboard.activity_empty"))}</p>`
      : `<div class="dash-items">` + currentDownloads.map(dashItemRow).join("") + activeTorrents.map(dashTorrentRow).join("") + `</div>`) +
    `</section>` +
    `<section class="card dash-history"><div class="dash-card-head"><h2>${esc(t("web.dashboard.history"))}</h2>` +
    (history.length ? `<button type="button" class="btn small danger" data-dash="dl.clear_history" data-label="${esc(t("dl.action.clear_history"))}">${esc(t("dl.action.clear_history"))}</button>` : "") +
    `</div>` +
    (history.length
      ? `<div class="dash-history-list">` + history.slice(0, 6).map(dashHistoryRow).join("") + `</div>`
      : `<p class="sub dash-empty">${esc(t("web.dashboard.history_empty"))}</p>`) +
    `</section></div>`;
  return html;
}

async function onPanelClick(event) {
  const goto = event.target.closest("[data-goto]");
  if (goto) {
    openSection(goto.dataset.goto);
    return;
  }
  const button = event.target.closest("[data-dash]");
  if (!button) return;
  const name = button.dataset.dash;
  try {
    if (name === "check_update") {
      await api("/api/update/check", { method: "POST", body: {} });
      await refreshState(false);
    } else if (name === "install_update") {
      await api("/api/update/install", { method: "POST", body: {} });
      toast(t("updates.installing"));
    } else if (name === "dl.cancel_all") {
      await api("/api/downloads/cancel_all", { method: "POST", body: {} });
      toast(t("common.done"));
      await refreshState(false);
    } else {
      if (name === "dl.install_tools") toast(t("dl.action.install_tools.wait"));
      await runAction(name, button.dataset.label || button.textContent.trim(), name === "dl.clear_history");
    }
  } catch (err) {
    toast(err.message);
  }
}

/* ------------------------------------------- thème de la page web (navigateur) */

const WEB_THEME_KEY = "ps5dl-web-theme";
const WEB_ACCENTS = {
  blue: {
    label: "web.color.blue", accent: "#3584e4", soft: "rgba(53, 132, 228, 0.13)",
    topA: "#1c3a6e", topB: "#2f6fd0", heroA: "#1f3a63", heroB: "#274a7d", heroC: "#1b2d4d", glow: "rgba(53, 132, 228, 0.35)",
  },
  violet: {
    label: "web.color.violet", accent: "#8b5cf6", soft: "rgba(139, 92, 246, 0.15)",
    topA: "#2a1f5e", topB: "#6b46d6", heroA: "#2a2350", heroB: "#4a3a8f", heroC: "#221c44", glow: "rgba(139, 92, 246, 0.4)",
  },
  green: {
    label: "web.color.green", accent: "#2f9e63", soft: "rgba(47, 158, 99, 0.15)",
    topA: "#113d2b", topB: "#1f8a57", heroA: "#123a2c", heroB: "#1f6b4b", heroC: "#0f2b24", glow: "rgba(47, 158, 99, 0.38)",
  },
  orange: {
    label: "web.color.orange", accent: "#e8710a", soft: "rgba(232, 113, 10, 0.15)",
    topA: "#5e2c08", topB: "#c9630b", heroA: "#4a2a0f", heroB: "#8a4b12", heroC: "#33200f", glow: "rgba(232, 113, 10, 0.38)",
  },
  red: {
    label: "web.color.red", accent: "#e5484d", soft: "rgba(229, 72, 77, 0.15)",
    topA: "#5a1418", topB: "#c8323a", heroA: "#4a1418", heroB: "#8a2229", heroC: "#331015", glow: "rgba(229, 72, 77, 0.38)",
  },
  pink: {
    label: "web.color.pink", accent: "#d6409f", soft: "rgba(214, 64, 159, 0.15)",
    topA: "#52173f", topB: "#b03385", heroA: "#451738", heroB: "#7f2863", heroC: "#2e1129", glow: "rgba(214, 64, 159, 0.38)",
  },
};

function webTheme() {
  try {
    const raw = JSON.parse(localStorage.getItem(WEB_THEME_KEY) || "{}") || {};
    return {
      accent: WEB_ACCENTS[raw.accent] ? raw.accent : "blue",
      scheme: (raw.scheme === "light" || raw.scheme === "dark") ? raw.scheme : "auto",
    };
  } catch (err) {
    return { accent: "blue", scheme: "auto" };
  }
}

function applyWebTheme() {
  const theme = webTheme();
  const palette = WEB_ACCENTS[theme.accent];
  const root = document.documentElement;
  root.style.setProperty("--accent", palette.accent);
  root.style.setProperty("--accent-soft", palette.soft);
  root.style.setProperty("--top-a", palette.topA);
  root.style.setProperty("--top-b", palette.topB);
  root.style.setProperty("--hero-a", palette.heroA);
  root.style.setProperty("--hero-b", palette.heroB);
  root.style.setProperty("--hero-c", palette.heroC);
  root.style.setProperty("--hero-glow", palette.glow);
  if (theme.scheme === "auto") root.removeAttribute("data-web-scheme");
  else root.setAttribute("data-web-scheme", theme.scheme);
  renderWebThemeMenu();
}

function setWebTheme(patch) {
  const theme = Object.assign(webTheme(), patch);
  try { localStorage.setItem(WEB_THEME_KEY, JSON.stringify(theme)); } catch (err) { /* stockage bloqué */ }
  applyWebTheme();
}

function renderWebThemeMenu() {
  const button = document.getElementById("web-theme-btn");
  const panel = document.getElementById("web-theme-panel");
  if (!button || !panel) return;
  const label = t("web.theme.title");
  button.title = label;
  button.setAttribute("aria-label", label);
  button.setAttribute("aria-expanded", panel.classList.contains("hidden") ? "false" : "true");
  const theme = webTheme();
  panel.innerHTML =
    `<p class="theme-title">${esc(label)}</p>` +
    `<p class="theme-label">${esc(t("web.theme.color"))}</p>` +
    `<div class="theme-swatches">` + Object.entries(WEB_ACCENTS).map(([key, palette]) =>
      `<button type="button" class="theme-swatch${theme.accent === key ? " active" : ""}" data-accent="${key}" title="${esc(t(palette.label))}" aria-label="${esc(t(palette.label))}" aria-pressed="${theme.accent === key}" style="background:${palette.accent}"></button>`
    ).join("") + `</div>` +
    `<p class="theme-label">${esc(t("web.theme.scheme"))}</p>` +
    `<div class="theme-schemes">` + [["auto", "web.theme.auto"], ["light", "web.theme.light"], ["dark", "web.theme.dark"]].map(([key, textKey]) =>
      `<button type="button" class="theme-scheme${theme.scheme === key ? " active" : ""}" data-scheme="${key}" aria-pressed="${theme.scheme === key}">${esc(t(textKey))}</button>`
    ).join("") + `</div>`;
}

function initWebTheme() {
  applyWebTheme();
  const button = document.getElementById("web-theme-btn");
  const panel = document.getElementById("web-theme-panel");
  if (!button || !panel) return;
  button.addEventListener("click", (event) => {
    event.stopPropagation();
    panel.classList.toggle("hidden");
    button.setAttribute("aria-expanded", panel.classList.contains("hidden") ? "false" : "true");
  });
  panel.addEventListener("click", (event) => {
    const swatch = event.target.closest("[data-accent]");
    if (swatch) { setWebTheme({ accent: swatch.dataset.accent }); return; }
    const scheme = event.target.closest("[data-scheme]");
    if (scheme) setWebTheme({ scheme: scheme.dataset.scheme });
  });
  document.addEventListener("click", (event) => {
    if (panel.classList.contains("hidden")) return;
    if (panel.contains(event.target) || button.contains(event.target)) return;
    panel.classList.add("hidden");
    button.setAttribute("aria-expanded", "false");
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { panel.classList.add("hidden"); button.setAttribute("aria-expanded", "false"); }
  });
}

/* -------------------------------------------------------------- réglages */

function controlHtml(entry, value) {
  const title = `<span class="row-text"><strong>${esc(entry.title)}</strong>${entry.subtitle ? `<small>${esc(entry.subtitle)}</small>` : ""}</span>`;
  const attrs = `data-key="${esc(entry.key)}" data-type="${esc(entry.type)}"`;
  if (entry.type === "bool") {
    return `<label class="row">${title}<input type="checkbox" ${attrs} ${value ? "checked" : ""}></label>`;
  }
  if (entry.type === "choice" || entry.type === "language") {
    const options = (entry.choices || []).map((item) => (
      `<option value="${esc(item[0])}" ${String(item[0]) === String(value) ? "selected" : ""}>${esc(item[1])}</option>`
    )).join("");
    return `<label class="row">${title}<select ${attrs}>${options}</select></label>`;
  }
  if (entry.type === "int") {
    const min = entry.min !== undefined ? entry.min : 0;
    const max = entry.max !== undefined ? entry.max : 99999;
    return `<label class="row">${title}<input type="number" ${attrs} min="${esc(min)}" max="${esc(max)}" value="${esc(value)}"></label>`;
  }
  return `<label class="row">${title}<input type="text" ${attrs} value="${esc(value)}"></label>`;
}

function renderSettings() {
  const body = document.getElementById("settings-body");
  if (!body || !state.schema) return;
  const groups = [];
  const bySection = {};
  for (const entry of state.schema) {
    if (!bySection[entry.section]) {
      bySection[entry.section] = { title: entry.section_title || entry.section, entries: [] };
      groups.push(bySection[entry.section]);
    }
    bySection[entry.section].entries.push(entry);
  }
  let html = "";
  for (const group of groups) {
    html += `<div class="card" style="margin-bottom:14px"><p class="row-group-title">${esc(group.title)}</p>` +
      group.entries.map((entry) => controlHtml(entry, state.values ? state.values[entry.key] : "")).join("") +
      `</div>`;
  }
  body.innerHTML = html;
  body.querySelectorAll("[data-key]").forEach((input) => {
    input.addEventListener("change", () => {
      const key = input.dataset.key;
      const type = input.dataset.type;
      let value;
      if (type === "bool") value = input.checked;
      else if (type === "int") value = parseInt(input.value, 10);
      else value = input.value;
      setSetting(key, value);
    });
  });
}

/* ---------------------------------------------------------------- actions */

async function runAction(name, label, danger) {
  if (danger && !window.confirm(t("web.confirm", { action: label }))) return;
  try {
    const data = await api("/api/action", { method: "POST", body: { name } });
    const result = data.result || {};
    toast(result.message || t("common.done"));
    await refreshState(false);
  } catch (err) {
    toast(err.message);
  }
}

/* ---------------------------------------------------------- téléchargements */

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = String(text);
}

function humanSpeed(value) {
  const speed = Number(value || 0);
  if (!speed) return "—";
  if (speed < 1024) return `${speed.toFixed(0)} o/s`;
  if (speed < 1024 * 1024) return `${(speed / 1024).toFixed(1)} Ko/s`;
  return `${(speed / (1024 * 1024)).toFixed(2)} Mo/s`;
}

function humanEta(seconds) {
  const total = Number(seconds);
  if (!isFinite(total) || total <= 0) return "—";
  if (total < 60) return `${Math.round(total)} s`;
  if (total < 3600) return `${Math.floor(total / 60)} m ${Math.round(total % 60)} s`;
  return `${Math.floor(total / 3600)} h ${Math.floor((total % 3600) / 60)} m`;
}

function timeAgo(stamp) {
  const value = Number(stamp || 0);
  if (!value) return "—";
  const minutes = Math.floor(Math.max(0, Date.now() - value * 1000) / 60000);
  if (minutes < 1) return t("time.just_now");
  if (minutes < 60) return t("time.minutes", { count: minutes });
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return t("time.hours", { count: hours });
  return t("time.days", { count: Math.floor(hours / 24) });
}

const FILE_TYPES = {
  apps: ["apk", "exe", "msi", "deb", "rpm", "appimage", "pkg", "run", "dmg", "flatpak"],
  music: ["mp3", "flac", "m4a", "wav", "ogg", "opus", "aac", "wma"],
  video: ["mp4", "mkv", "webm", "avi", "mov", "ts", "m2ts", "flv", "wmv", "mpg", "mpeg"],
  image: ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "tiff"],
  document: ["pdf", "doc", "docx", "txt", "md", "odt", "rtf", "xls", "xlsx", "csv", "ppt", "pptx", "epub"],
  archive: ["zip", "rar", "7z", "tar", "gz", "bz2", "xz", "iso"],
};

const TYPE_ICONS = {
  apps: "📦", music: "🎵", video: "🎬", image: "🖼️", document: "📄",
  archive: "🗜️", web: "🌐", ftp: "⇄", torrent: "⚡", other: "📁",
};

function fileType(item) {
  const name = String(item.name || "");
  const ext = name.indexOf(".") !== -1 ? name.split(".").pop().toLowerCase() : "";
  if (item.kind === "ftp") return "ftp";
  if (item.kind === "video") {
    if (item.quality === "audio") return "music";
    for (const [type, exts] of Object.entries(FILE_TYPES)) {
      if (exts.includes(ext)) return type;
    }
    return "video";
  }
  for (const [type, exts] of Object.entries(FILE_TYPES)) {
    if (exts.includes(ext)) return type;
  }
  if (item.site && String(item.site).indexOf(".") !== -1) return "web";
  return "other";
}

function typeLabel(type) {
  return t("downloads.type." + type);
}

const KIND_CHOICES = [
  ["", "downloads.add.kind.auto"],
  ["video", "downloads.add.kind.video"],
  ["video:1080", "downloads.add.kind.1080"],
  ["video:720", "downloads.add.kind.720"],
  ["video:480", "downloads.add.kind.480"],
  ["audio:mp3", "downloads.add.kind.mp3"],
  ["audio:flac", "downloads.add.kind.flac"],
];

async function addDownload() {
  const input = document.getElementById("download-url");
  const kindSelect = document.getElementById("download-kind");
  const url = input.value.trim();
  if (!url) return;
  const body = { url };
  const chosen = kindSelect ? kindSelect.value : "";
  if (chosen === "video") body.kind = "video";
  else if (chosen.startsWith("video:")) { body.kind = "video"; body.quality = chosen.split(":")[1]; }
  else if (chosen.startsWith("audio:")) { body.kind = "audio"; body.quality = "audio"; body.audio_format = chosen.split(":")[1]; }
  try {
    await api("/api/downloads/add", { method: "POST", body });
    input.value = "";
    toast(t("web.downloads.added"));
    await refreshState(false);
  } catch (err) {
    toast(err.message);
  }
}

async function downloadsAction(action, id) {
  try {
    const body = (action === "clear" || action === "cancel_all") ? {} : { id };
    await api("/api/downloads/" + action, { method: "POST", body });
    await refreshState(false);
  } catch (err) {
    toast(err.message);
  }
}

function findDownload(id) {
  return ((state.data && state.data.downloads) || []).find((item) => item.id === id) || null;
}

async function removeDownload(id) {
  try {
    await api("/api/downloads/remove", { method: "POST", body: { id } });
    state.dlSel.delete(id);
    toast(t("downloads.removed_list"));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

async function deleteDownload(id) {
  const item = findDownload(id);
  if (!item) return;
  if (!window.confirm(t("downloads.confirm.delete.sub", { name: item.name }))) return;
  try {
    await api("/api/downloads/delete", { method: "POST", body: { id } });
    state.dlSel.delete(id);
    toast(t("downloads.deleted"));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

async function downloadsBulk(action) {
  const items = ((state.data && state.data.downloads) || []).filter((item) => state.dlSel.has(item.id));
  if (!items.length) return;
  if (action === "delete" && !window.confirm(t("downloads.confirm.delete"))) return;
  try {
    for (const item of items) {
      await api("/api/downloads/" + action, { method: "POST", body: { id: item.id } });
      if (action === "remove" || action === "delete") state.dlSel.delete(item.id);
    }
    if (action === "remove") toast(t("downloads.removed_list"));
    else if (action === "delete") toast(t("downloads.deleted"));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

function renderDownloads() {
  const body = document.getElementById("downloads-body");
  if (!body) return;
  const items = (state.data && state.data.downloads) || [];
  const stats = (state.data && state.data.download_stats) || {};
  const known = new Set(items.map((item) => item.id));
  for (const id of Array.from(state.dlSel)) {
    if (!known.has(id)) state.dlSel.delete(id);
  }
  setText("downloads-footer-count", t("downloads.footer.items", { count: items.length }));
  setText("downloads-footer-speed", "⬇ " + t("downloads.footer.speed", { speed: humanSpeed(stats.speed) }));
  const selBar = document.getElementById("downloads-selection");
  if (selBar) {
    selBar.classList.toggle("hidden", state.dlSel.size === 0);
    setText("downloads-selected-count", t("downloads.selected", { count: state.dlSel.size }));
  }
  const selectAll = document.getElementById("downloads-select-all");
  if (selectAll) {
    selectAll.checked = items.length > 0 && state.dlSel.size === items.length;
    selectAll.indeterminate = state.dlSel.size > 0 && state.dlSel.size < items.length;
    selectAll.disabled = items.length === 0;
  }
  if (!items.length) {
    body.innerHTML = `<tr><td colspan="8" class="empty-cell">${esc(t("downloads.empty.sub"))}</td></tr>`;
    return;
  }
  body.innerHTML = items.map((item) => {
    const status = item.status || "queued";
    const received = Number(item.received || 0);
    const total = Number(item.total || 0);
    const progress = Number(item.progress != null ? item.progress : (total ? received / total : 0));
    const percent = Math.round(Math.min(1, Math.max(0, progress)) * 100);
    const type = fileType(item);
    const selected = state.dlSel.has(item.id);
    const statusText = status === "queued" ? t("downloads.status.added") : t(STATUS_KEYS[status] || "downloads.status.added");
    const showBar = status === "running" || status === "paused" || status === "error";
    const statusHead = showBar ? t("downloads.status.percent", { percent, status: statusText }) : statusText;
    const speed = status === "running" ? humanSpeed(item.speed) : "—";
    const eta = (status === "running" && item.eta) ? t("downloads.eta.left", { eta: humanEta(item.eta) }) : "—";
    const size = total ? humanSize(total) : (received ? humanSize(received) : "—");
    let buttons = "";
    if (status === "running" || status === "queued") {
      buttons = `<button type="button" class="btn small icon-btn" title="${esc(t("downloads.pause"))}" data-dl="pause" data-id="${item.id}">⏸</button>` +
        `<button type="button" class="btn small icon-btn danger" title="${esc(t("downloads.cancel"))}" data-dl="cancel" data-id="${item.id}">⏹</button>`;
    } else if (status === "done") {
      buttons = `<button type="button" class="btn small icon-btn" data-dl="folder" data-id="${item.id}" title="${esc(t("downloads.open_folder"))}">📂</button>` +
        `<button type="button" class="btn small" data-dl="remove" data-id="${item.id}" title="${esc(t("downloads.action.remove_list.hint"))}">${esc(t("downloads.btn.remove"))}</button>` +
        `<button type="button" class="btn small danger" data-dl="delete" data-id="${item.id}" title="${esc(t("downloads.action.delete_file.hint"))}">${esc(t("downloads.btn.delete"))}</button>`;
    } else {
      buttons = `<button type="button" class="btn small primary icon-btn" title="${esc(t("downloads.resume"))}" data-dl="resume" data-id="${item.id}">▶</button>` +
        `<button type="button" class="btn small" data-dl="remove" data-id="${item.id}" title="${esc(t("downloads.action.remove_list.hint"))}">${esc(t("downloads.btn.remove"))}</button>`;
    }
    return `<tr class="${selected ? "selected" : ""}">` +
      `<td class="dl-check"><input type="checkbox" data-dl-check="${item.id}" ${selected ? "checked" : ""}></td>` +
      `<td class="dl-name"><span class="dl-icon type-${type}">${TYPE_ICONS[type] || TYPE_ICONS.other}</span><div><strong title="${esc(item.name)}">${esc(item.name)}</strong><small>${esc(typeLabel(type))}${item.site ? " · " + esc(item.site) : ""}</small></div></td>` +
      `<td class="dl-size">${esc(size)}</td>` +
      `<td class="dl-status"><div class="status-head">${esc(statusHead)}</div>${showBar ? `<div class="progress ${esc(status)}"><span style="width:${percent}%"></span></div>` : ""}${item.error ? `<small class="dl-error">${esc(item.error)}</small>` : ""}</td>` +
      `<td class="dl-speed">${esc(speed)}</td>` +
      `<td class="dl-eta">${esc(eta)}</td>` +
      `<td class="dl-added">${esc(timeAgo(item.created))}</td>` +
      `<td class="dl-actions"><div class="inline">${buttons}</div></td>` +
      `</tr>`;
  }).join("");
  body.querySelectorAll("button[data-dl]").forEach((button) => {
    button.addEventListener("click", () => {
      const action = button.dataset.dl;
      const id = parseInt(button.dataset.id, 10);
      if (action === "remove") removeDownload(id);
      else if (action === "delete") deleteDownload(id);
      else if (action === "folder") runAction("dl.open_folder", t("downloads.open_folder"), false);
      else downloadsAction(action, id);
    });
  });
  body.querySelectorAll("input[data-dl-check]").forEach((box) => {
    box.addEventListener("change", () => {
      const id = parseInt(box.dataset.dlCheck, 10);
      if (box.checked) state.dlSel.add(id); else state.dlSel.delete(id);
      renderDownloads();
    });
  });
}

/* ------------------------------------------------------------------- FTP */

function ftpSite() {
  return state.ftp.sites.find((site) => String(site.id) === String(state.ftp.siteId)) || null;
}

async function loadFtpSites(keep) {
  try {
    const data = await api("/api/ftp/sites");
    state.ftp.sites = data.sites || [];
  } catch (err) {
    state.ftp.sites = [];
  }
  const wanted = keep !== undefined ? keep : state.ftp.siteId;
  if (!state.ftp.sites.some((site) => String(site.id) === String(wanted))) {
    state.ftp.siteId = state.ftp.sites.length ? String(state.ftp.sites[0].id) : "";
  } else {
    state.ftp.siteId = String(wanted);
  }
}

function renderFtpPanel() {
  const panel = document.getElementById("panel");
  if (!panel) return;
  const siteOptions = state.ftp.sites.length
    ? state.ftp.sites.map((site) => `<option value="${esc(site.id)}" ${String(site.id) === String(state.ftp.siteId) ? "selected" : ""}>${esc(site.name || site.host)}</option>`).join("")
    : `<option value="">${esc(t("ftp.site.none"))}</option>`;
  panel.innerHTML = `<h1>${esc(t("nav.ftp"))}</h1><p class="sub">${esc(t("ftp.web.sub"))}</p>` +
    `<div class="card"><h2>${esc(t("ftp.sites"))}</h2><div class="inline">` +
    `<select id="ftp-site-select" style="max-width:280px">${siteOptions}</select>` +
    `<button type="button" id="ftp-site-new" class="btn primary">${esc(t("ftp.site.new"))}</button>` +
    `<button type="button" id="ftp-site-edit" class="btn">${esc(t("ftp.site.edit"))}</button>` +
    `<button type="button" id="ftp-site-delete" class="btn danger">${esc(t("ftp.site.delete"))}</button></div>` +
    `<div id="ftp-site-form" class="ftp-form hidden"></div></div>` +
    `<div class="ftp-panes">` +
    `<div class="card ftp-pane"><h2>${esc(t("ftp.local"))}</h2><div class="path-label" id="ftp-local-path"></div>` +
    `<div class="inline ftp-tools">` +
    `<button type="button" class="btn small" data-ftp="local-up" title="${esc(t("ftp.parent"))}">↑</button>` +
    `<button type="button" class="btn small" data-ftp="local-refresh">${esc(t("ftp.refresh"))}</button>` +
    `<button type="button" class="btn small" data-ftp="local-mkdir">${esc(t("ftp.mkdir"))}</button>` +
    `</div><ul id="ftp-local-list" class="ftp-list"></ul>` +
    `<button type="button" id="ftp-upload" class="btn primary">${esc(t("ftp.upload"))} →</button></div>` +
    `<div class="card ftp-pane"><h2>${esc(t("ftp.remote"))}</h2><div class="path-label" id="ftp-remote-path"></div>` +
    `<div class="inline ftp-tools">` +
    `<button type="button" class="btn small" data-ftp="remote-up" title="${esc(t("ftp.parent"))}">↑</button>` +
    `<button type="button" class="btn small" data-ftp="remote-refresh">${esc(t("ftp.refresh"))}</button>` +
    `<button type="button" class="btn small" data-ftp="remote-mkdir">${esc(t("ftp.mkdir"))}</button>` +
    `<button type="button" class="btn small" data-ftp="remote-delete">${esc(t("ftp.delete"))}</button>` +
    `</div><ul id="ftp-remote-list" class="ftp-list"></ul>` +
    `<button type="button" id="ftp-download" class="btn primary">← ${esc(t("ftp.download"))}</button></div>` +
    `</div>`;

  document.getElementById("ftp-site-select").addEventListener("change", async (event) => {
    state.ftp.siteId = event.target.value;
    const site = ftpSite();
    state.ftp.remoteSel = null;
    state.ftp.remotePath = (site && site.remote_dir) || "/";
    await ftpLoadRemote(state.ftp.remotePath);
  });
  document.getElementById("ftp-site-new").addEventListener("click", () => ftpSiteForm(null));
  document.getElementById("ftp-site-edit").addEventListener("click", () => {
    if (ftpSite()) ftpSiteForm(ftpSite());
  });
  document.getElementById("ftp-site-delete").addEventListener("click", ftpDeleteSite);
  document.querySelectorAll("button[data-ftp]").forEach((button) => {
    button.addEventListener("click", () => ftpTool(button.dataset.ftp));
  });
  document.getElementById("ftp-upload").addEventListener("click", ftpUpload);
  document.getElementById("ftp-download").addEventListener("click", ftpDownload);
  renderFtpLists();
  if (state.ftp.siteId) ftpLoadRemote(state.ftp.remotePath);
  else {
    setText("ftp-remote-path", "/");
    const remote = document.getElementById("ftp-remote-list");
    if (remote) remote.innerHTML = `<li class="empty-cell">${esc(t("ftp.site.none"))}</li>`;
  }
}

function renderFtpLists() {
  const local = document.getElementById("ftp-local-list");
  const remote = document.getElementById("ftp-remote-list");
  setText("ftp-local-path", state.ftp.localPath || "");
  setText("ftp-remote-path", state.ftp.remotePath || "/");
  if (local) {
    local.innerHTML = state.ftp.local.length
      ? state.ftp.local.map((entry, index) => ftpRowHtml(entry, index, "local")).join("")
      : `<li class="empty-cell">${esc(t("ftp.empty"))}</li>`;
    local.querySelectorAll("li[data-index]").forEach((row) => {
      row.addEventListener("click", () => { state.ftp.localSel = state.ftp.local[Number(row.dataset.index)]; renderFtpLists(); });
      row.addEventListener("dblclick", () => ftpOpen("local", Number(row.dataset.index)));
    });
  }
  if (remote) {
    if (!state.ftp.siteId) {
      remote.innerHTML = `<li class="empty-cell">${esc(t("ftp.site.none"))}</li>`;
    } else if (!state.ftp.remote.length) {
      remote.innerHTML = `<li class="empty-cell">${esc(t("ftp.empty"))}</li>`;
    } else {
      remote.innerHTML = state.ftp.remote.map((entry, index) => ftpRowHtml(entry, index, "remote")).join("");
      remote.querySelectorAll("li[data-index]").forEach((row) => {
        row.addEventListener("click", () => { state.ftp.remoteSel = state.ftp.remote[Number(row.dataset.index)]; renderFtpLists(); });
        row.addEventListener("dblclick", () => ftpOpen("remote", Number(row.dataset.index)));
      });
    }
  }
}

function ftpRowHtml(entry, index, side) {
  const selected = state.ftp[side + "Sel"];
  const active = selected && selected.path === entry.path ? " active" : "";
  const meta = entry.is_dir ? t("ftp.folder") : humanSize(entry.size);
  return `<li data-index="${index}" class="${active}"><span class="ftp-icon">${entry.is_dir ? "📁" : "📄"}</span>` +
    `<span class="ftp-name">${esc(entry.name)}</span><small>${esc(meta)}</small></li>`;
}

async function ftpLoadLocal(path) {
  try {
    const data = await api("/api/ftp/local", { method: "POST", body: { path: path || null } });
    state.ftp.localPath = data.path || "";
    state.ftp.local = data.entries || [];
    state.ftp.localSel = null;
  } catch (err) {
    toast(err.message);
  }
  renderFtpLists();
}

async function ftpLoadRemote(path) {
  if (!state.ftp.siteId) { renderFtpLists(); return; }
  try {
    const data = await api("/api/ftp/list", { method: "POST", body: { site_id: state.ftp.siteId, path: path || null } });
    state.ftp.remotePath = data.path || "/";
    state.ftp.remote = data.entries || [];
    state.ftp.remoteSel = null;
  } catch (err) {
    state.ftp.remote = [];
    toast(err.message);
  }
  renderFtpLists();
}

async function ftpOpen(side, index) {
  const entry = state.ftp[side][index];
  if (!entry || !entry.is_dir) return;
  if (side === "local") await ftpLoadLocal(entry.path);
  else await ftpLoadRemote(entry.path);
}

async function ftpTool(action) {
  const side = action.startsWith("local") ? "local" : "remote";
  const name = action.split("-")[1];
  if (name === "refresh") {
    if (side === "local") await ftpLoadLocal(state.ftp.localPath);
    else await ftpLoadRemote(state.ftp.remotePath);
    return;
  }
  if (name === "up") {
    const current = String(side === "local" ? state.ftp.localPath : state.ftp.remotePath).replace(/\/+$/, "");
    const index = current.lastIndexOf("/");
    const parent = index > 0 ? current.slice(0, index) : (side === "remote" ? "/" : current);
    if (parent === current) return;
    if (side === "local") await ftpLoadLocal(parent);
    else await ftpLoadRemote(parent);
    return;
  }
  if (name === "mkdir") {
    if (side === "local") { toast(t("ftp.web.local_mkdir_hint")); return; }
    const folder = window.prompt(t("ftp.mkdir.remote"), "");
    if (!folder || !folder.trim()) return;
    try {
      const target = String(state.ftp.remotePath).replace(/\/+$/, "") + "/" + folder.trim().replace(/^\/+/, "");
      await api("/api/ftp/mkdir", { method: "POST", body: { site_id: state.ftp.siteId, path: target } });
      await ftpLoadRemote(state.ftp.remotePath);
    } catch (err) { toast(err.message); }
    return;
  }
  if (name === "delete") {
    if (side !== "remote") return;
    const entry = state.ftp.remoteSel;
    if (!entry) { toast(t("ftp.select.first")); return; }
    if (!window.confirm(t("ftp.delete.body", { name: entry.name }))) return;
    try {
      await api("/api/ftp/delete", { method: "POST", body: { site_id: state.ftp.siteId, path: entry.path, is_dir: !!entry.is_dir } });
      await ftpLoadRemote(state.ftp.remotePath);
    } catch (err) { toast(err.message); }
  }
}

async function ftpUpload() {
  if (!state.ftp.siteId) { toast(t("ftp.site.none")); return; }
  const entry = state.ftp.localSel;
  if (!entry) { toast(t("ftp.select.first")); return; }
  if (entry.is_dir) { toast(t("ftp.select.file")); return; }
  toast(t("ftp.upload.start", { name: entry.name }));
  try {
    await api("/api/ftp/upload", { method: "POST", body: { site_id: state.ftp.siteId, local: entry.path, remote_dir: state.ftp.remotePath } });
    toast(t("ftp.upload.done", { name: entry.name }));
    await ftpLoadRemote(state.ftp.remotePath);
  } catch (err) { toast(err.message); }
}

async function ftpDownload() {
  if (!state.ftp.siteId) { toast(t("ftp.site.none")); return; }
  const entry = state.ftp.remoteSel;
  if (!entry) { toast(t("ftp.select.first")); return; }
  if (entry.is_dir) { toast(t("ftp.select.file")); return; }
  try {
    await api("/api/ftp/download", { method: "POST", body: { site_id: state.ftp.siteId, path: entry.path } });
    toast(t("ftp.download.added", { name: entry.name }));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

function ftpSiteForm(site) {
  const form = document.getElementById("ftp-site-form");
  if (!form) return;
  const editing = site || {};
  form.classList.remove("hidden");
  form.dataset.id = editing.id || "";
  form.innerHTML =
    `<div class="form-grid">` +
    `<label>${esc(t("ftp.site.name"))}<input type="text" id="ftp-f-name" value="${esc(editing.name || "")}"></label>` +
    `<label>${esc(t("ftp.site.host"))}<input type="text" id="ftp-f-host" value="${esc(editing.host || "")}" placeholder="ftp.exemple.org"></label>` +
    `<label>${esc(t("ftp.site.port"))}<input type="number" id="ftp-f-port" value="${esc(editing.port || 21)}" min="1" max="65535"></label>` +
    `<label>${esc(t("ftp.site.user"))}<input type="text" id="ftp-f-user" value="${esc(editing.user || "")}"></label>` +
    `<label>${esc(t("ftp.site.password"))}<input type="password" id="ftp-f-pass" value="" placeholder="${esc(editing.id ? t("ftp.site.pass.keep") : "")}"></label>` +
    `<label>${esc(t("ftp.site.remote_dir"))}<input type="text" id="ftp-f-dir" value="${esc(editing.remote_dir || "/")}"></label>` +
    `<label class="check"><input type="checkbox" id="ftp-f-tls" ${editing.tls ? "checked" : ""}> ${esc(t("ftp.site.tls"))}</label>` +
    `<label class="check"><input type="checkbox" id="ftp-f-passive" ${editing.passive !== false ? "checked" : ""}> ${esc(t("ftp.site.passive"))}</label>` +
    `</div><div class="inline" style="margin-top:10px">` +
    `<button type="button" id="ftp-f-save" class="btn primary">${esc(t("common.save"))}</button>` +
    `<button type="button" id="ftp-f-cancel" class="btn">${esc(t("common.cancel"))}</button></div>`;
  document.getElementById("ftp-f-save").addEventListener("click", ftpSaveSite);
  document.getElementById("ftp-f-cancel").addEventListener("click", () => form.classList.add("hidden"));
}

async function ftpSaveSite() {
  const form = document.getElementById("ftp-site-form");
  const body = {
    id: form.dataset.id || "",
    name: document.getElementById("ftp-f-name").value.trim(),
    host: document.getElementById("ftp-f-host").value.trim(),
    port: parseInt(document.getElementById("ftp-f-port").value, 10) || 21,
    user: document.getElementById("ftp-f-user").value.trim(),
    password: document.getElementById("ftp-f-pass").value,
    remote_dir: document.getElementById("ftp-f-dir").value.trim() || "/",
    tls: document.getElementById("ftp-f-tls").checked,
    passive: document.getElementById("ftp-f-passive").checked,
  };
  try {
    const data = await api("/api/ftp/sites", { method: "POST", body });
    await loadFtpSites(data.site ? String(data.site.id) : state.ftp.siteId);
    state.ftp.remotePath = (data.site && data.site.remote_dir) || "/";
    toast(t("ftp.site.saved"));
    renderFtpPanel();
  } catch (err) { toast(err.message); }
}

async function ftpDeleteSite() {
  const site = ftpSite();
  if (!site) return;
  if (!window.confirm(t("ftp.site.delete.body", { name: site.name || site.host }))) return;
  try {
    await api("/api/ftp/sites", { method: "POST", body: { action: "delete", id: site.id } });
    toast(t("ftp.site.deleted", { name: site.name || site.host }));
    await loadFtpSites("");
    state.ftp.remote = [];
    state.ftp.remoteSel = null;
    renderFtpPanel();
  } catch (err) { toast(err.message); }
}

/* --------------------------------------------------------------- torrents */

const TORRENT_STATUS_KEYS = {
  queued: "torrents.status.queued",
  downloading: "torrents.status.downloading",
  seeding: "torrents.status.seeding",
  paused: "torrents.status.paused",
  checking: "torrents.status.checking",
  error: "torrents.status.error",
};

function renderTorrents() {
  const body = document.getElementById("torrents-body");
  if (!body) return;
  const caps = (state.data && state.data.capabilities) || {};
  const available = caps.libtorrent !== false;
  const notice = document.getElementById("torrent-unavailable");
  if (notice) notice.classList.toggle("hidden", available);
  if (state.trAddOpen) {
    ["torrent-magnet", "torrent-path", "torrent-file", "torrent-add-magnet", "torrent-add-file"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.disabled = !available;
    });
  }
  const items = (state.data && state.data.torrents) || [];
  const stats = (state.data && state.data.torrent_stats) || {};
  const known = new Set(items.map((item) => String(item.id)));
  for (const id of Array.from(state.trSel)) {
    if (!known.has(id)) state.trSel.delete(id);
  }
  setText("torrents-footer-count", t("torrents.footer.items", { count: items.length }));
  setText("torrents-footer-speed", "⬇ " + t("torrents.footer.speed", { speed: humanSpeed(stats.down_speed) }) + " · ⬆ " + humanSpeed(stats.up_speed));
  const selBar = document.getElementById("torrent-selection");
  if (selBar) {
    selBar.classList.toggle("hidden", state.trSel.size === 0);
    setText("torrent-selected-count", t("torrents.selected", { count: state.trSel.size }));
  }
  const selectAll = document.getElementById("torrent-select-all");
  if (selectAll) {
    selectAll.checked = items.length > 0 && state.trSel.size === items.length;
    selectAll.indeterminate = state.trSel.size > 0 && state.trSel.size < items.length;
    selectAll.disabled = items.length === 0;
  }
  if (!items.length) {
    body.innerHTML = `<tr><td colspan="8" class="empty-cell">${esc(t("torrents.empty"))}</td></tr>`;
    return;
  }
  body.innerHTML = items.map((item) => {
    const status = item.status || "downloading";
    const progress = Number(item.progress || 0);
    const percent = Math.round(Math.min(1, Math.max(0, progress)) * 100);
    const statusText = t(TORRENT_STATUS_KEYS[status] || "torrents.status.downloading");
    const showBar = status === "downloading" || status === "paused" || status === "checking" || status === "error";
    const statusHead = showBar ? t("downloads.status.percent", { percent, status: statusText }) : statusText;
    let type = fileType({ name: item.name, kind: "torrent" });
    if (type === "other" || type === "web") type = "torrent";
    const selected = state.trSel.has(String(item.id));
    const speed = status === "seeding" ? humanSpeed(item.up_speed) : (status === "downloading" ? humanSpeed(item.down_speed) : "—");
    const eta = (status === "downloading" && item.eta) ? t("downloads.eta.left", { eta: humanEta(item.eta) }) : "—";
    const size = Number(item.total) ? humanSize(item.total) : humanSize(item.received);
    const meta = [t("torrents.type"), item.peers ? t("torrents.peers", { count: item.peers }) : ""].filter(Boolean).join(" · ");
    const id = esc(item.id);
    const toggle = status === "paused"
      ? `<button type="button" class="btn small primary icon-btn" title="${esc(t("torrents.resume"))}" data-tr="resume" data-id="${id}">▶</button>`
      : `<button type="button" class="btn small icon-btn" title="${esc(t("torrents.pause"))}" data-tr="pause" data-id="${id}">⏸</button>`;
    const buttons = toggle +
      `<button type="button" class="btn small" data-tr="remove" data-id="${id}" title="${esc(t("torrents.action.remove_list.hint"))}">${esc(t("torrents.btn.remove"))}</button>` +
      `<button type="button" class="btn small danger" data-tr="delete" data-id="${id}" title="${esc(t("torrents.action.delete_file.hint"))}">${esc(t("torrents.btn.delete"))}</button>`;
    return `<tr class="${selected ? "selected" : ""}">` +
      `<td class="dl-check"><input type="checkbox" data-tr-check="${id}" ${selected ? "checked" : ""}></td>` +
      `<td class="dl-name"><span class="dl-icon type-${type}">${TYPE_ICONS[type] || TYPE_ICONS.torrent}</span><div><strong title="${esc(item.name)}">${esc(item.name)}</strong><small>${esc(meta)}</small></div></td>` +
      `<td class="dl-size">${esc(size)}</td>` +
      `<td class="dl-status"><div class="status-head">${esc(statusHead)}</div>${showBar ? `<div class="progress ${esc(status)}"><span style="width:${percent}%"></span></div>` : ""}${item.error ? `<small class="dl-error">${esc(item.error)}</small>` : ""}</td>` +
      `<td class="dl-speed">${esc(speed)}</td>` +
      `<td class="dl-eta">${esc(eta)}</td>` +
      `<td class="dl-added">${esc(timeAgo(item.created))}</td>` +
      `<td class="dl-actions"><div class="inline">${buttons}</div></td>` +
      `</tr>`;
  }).join("");
  body.querySelectorAll("button[data-tr]").forEach((button) => {
    button.addEventListener("click", () => {
      const action = button.dataset.tr;
      const id = button.dataset.id;
      if (action === "remove") removeTorrent(id);
      else if (action === "delete") deleteTorrent(id);
      else torrentsAction(action, id);
    });
  });
  body.querySelectorAll("input[data-tr-check]").forEach((box) => {
    box.addEventListener("change", () => {
      const id = String(box.dataset.trCheck);
      if (box.checked) state.trSel.add(id); else state.trSel.delete(id);
      renderTorrents();
    });
  });
}

async function torrentsAction(action, id) {
  try {
    const body = id ? { id } : {};
    await api("/api/torrents/" + action, { method: "POST", body });
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

async function removeTorrent(id) {
  try {
    await api("/api/torrents/remove", { method: "POST", body: { id } });
    state.trSel.delete(String(id));
    toast(t("torrents.removed_list"));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

async function deleteTorrent(id) {
  const item = ((state.data && state.data.torrents) || []).find((entry) => String(entry.id) === String(id));
  const name = item ? item.name : "";
  if (!window.confirm(t("torrents.confirm.delete.sub", { name }))) return;
  try {
    await api("/api/torrents/delete", { method: "POST", body: { id } });
    state.trSel.delete(String(id));
    toast(t("torrents.deleted"));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

async function torrentsBulk(action) {
  const items = ((state.data && state.data.torrents) || []).filter((item) => state.trSel.has(String(item.id)));
  if (!items.length) return;
  if (action === "pause" || action === "resume") {
    await torrentsAction(action + "_all", "");
    return;
  }
  if (action === "delete" && !window.confirm(t("torrents.confirm.delete"))) return;
  try {
    for (const item of items) {
      const endpoint = action === "delete" ? "delete" : "remove";
      await api("/api/torrents/" + endpoint, { method: "POST", body: { id: item.id } });
      state.trSel.delete(String(item.id));
    }
    toast(action === "delete" ? t("torrents.deleted") : t("torrents.removed_list"));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

async function addTorrentMagnet() {
  const input = document.getElementById("torrent-magnet");
  const magnet = input.value.trim();
  if (!magnet) return;
  try {
    await api("/api/torrents/add", { method: "POST", body: { magnet } });
    input.value = "";
    toast(t("torrents.added"));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

async function addTorrentFile() {
  const pathInput = document.getElementById("torrent-path");
  const fileInput = document.getElementById("torrent-file");
  try {
    if (fileInput && fileInput.files && fileInput.files.length) {
      const base64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error(t("torrents.file.error")));
        reader.readAsDataURL(fileInput.files[0]);
      });
      await api("/api/torrents/add", { method: "POST", body: { data: base64 } });
      fileInput.value = "";
    } else if (pathInput && pathInput.value.trim()) {
      await api("/api/torrents/add", { method: "POST", body: { path: pathInput.value.trim() } });
      pathInput.value = "";
    } else {
      toast(t("torrents.file.needed"));
      return;
    }
    toast(t("torrents.added"));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

/* -------------------------------------------------------------- terminal */

function logLineHtml(entry) {
  const tag = entry.tag || "out";
  return `<span class="${esc(tag)}">${esc(entry.line)}</span>`;
}

function renderTerminalLogs() {
  const log = document.getElementById("terminal-log");
  if (!log) return;
  log.innerHTML = state.logs.map(logLineHtml).join("\n");
  log.scrollTop = log.scrollHeight;
}

async function pollLogs() {
  try {
    const data = await api("/api/logs?since=" + state.logSeq);
    if (data.seq < state.logSeq) {
      state.logs = [];
      state.logSeq = 0;
    }
    if (data.lines && data.lines.length) {
      state.logs = state.logs.concat(data.lines).slice(-500);
      state.logSeq = data.seq;
      if (state.section === "terminal") renderTerminalLogs();
    }
  } catch (err) { /* rien */ }
}

async function sendCommand() {
  const input = document.getElementById("terminal-input");
  const command = input.value.trim();
  if (!command) return;
  try {
    await api("/api/command", { method: "POST", body: { command } });
    input.value = "";
  } catch (err) {
    toast(err.message);
  }
}

/* -------------------------------------------------------------- mises à jour */

function renderUpdates() {
  const body = document.getElementById("updates-body");
  if (!body) return;
  const data = state.data || {};
  const update = data.update || {};
  const info = update.info || {};
  const app = data.app || {};
  const status = update.status || "idle";
  const busy = status === "checking" || status === "installing";
  const message = update.message || t("updates.status.idle");
  let badge = "";
  if (update.available) badge = `<span class="badge warn">${esc(t("updates.version_available", { version: info.version || "" }))}</span>`;
  else if (status === "error") badge = `<span class="badge err">${esc(t("downloads.status.error"))}</span>`;
  else if (status === "checking" || status === "installing") badge = `<span class="chip">${esc(message)}</span>`;
  body.innerHTML = `<div class="card">` +
    `<div class="row"><div class="row-text"><strong>${esc(t("updates.installed"))}</strong><small>${esc(app.version || "")}</small></div></div>` +
    `<div class="row"><div class="row-text"><strong>${esc(t("updates.latest"))}</strong><small>${esc(info.version || (status === "done" ? app.version : "—"))}</small></div>${badge}</div>` +
    `<div class="row"><div class="row-text"><strong>${esc(t("updates.state"))}</strong><small>${esc(message)}</small></div></div>` +
    `<div class="inline" style="margin-top:12px">` +
    `<button type="button" id="update-check" class="btn" ${busy ? "disabled" : ""}>${esc(t("updates.check"))}</button>` +
    `<button type="button" id="update-install" class="btn primary" ${(!update.available || busy) ? "disabled" : ""}>${esc(t("updates.install"))}</button>` +
    `</div></div>`;
  document.getElementById("update-check").addEventListener("click", async () => {
    try { await api("/api/update/check", { method: "POST", body: {} }); } catch (err) { toast(err.message); }
  });
  document.getElementById("update-install").addEventListener("click", async () => {
    try { await api("/api/update/install", { method: "POST", body: {} }); toast(t("updates.installing")); } catch (err) { toast(err.message); }
  });
}

/* ---------------------------------------------------------------- compte */

function fillAccount(syncUser) {
  const account = (state.data && state.data.account) || state.account || { user: "", protected: false };
  const status = document.getElementById("account-status");
  const user = document.getElementById("account-user");
  const removeButton = document.getElementById("account-remove");
  if (!status || !user) return;
  status.textContent = account.protected ? t("account.protected", { user: account.user }) : t("account.open");
  // Le champ n'est rempli qu'à l'ouverture du panneau : le rafraîchissement
  // automatique ne doit jamais effacer une saisie en cours.
  if (syncUser === true) user.value = account.user || "";
  if (removeButton) removeButton.disabled = !account.protected;
}

async function saveAccount() {
  const user = document.getElementById("account-user").value.trim();
  const password = document.getElementById("account-password").value;
  try {
    await api("/api/account", { method: "POST", body: { user, password } });
    document.getElementById("account-password").value = "";
    toast(t("account.saved"));
    showLogin();
  } catch (err) {
    toast(err.message);
  }
}

async function removeAccount() {
  try {
    await api("/api/account", { method: "POST", body: { clear: true } });
    toast(t("account.removed"));
    await refreshState(false);
    fillAccount(true);
  } catch (err) {
    toast(err.message);
  }
}

/* ---------------------------------------------------------------- app */

function appHtml() {
  const app = (state.data && state.data.app) || {};
  return `<h1>${esc(t("web.nav.app"))}</h1>` +
    `<div class="card">` +
    `<div class="row"><div class="row-text"><strong>${esc(t("info.version"))}</strong></div><span>${esc(app.version || "")}</span></div>` +
    `<div class="row"><div class="row-text"><strong>${esc(t("info.mode"))}</strong></div><span>${esc(t("info.mode." + (app.install_mode || "dev")))}</span></div>` +
    `<div class="row"><div class="row-text"><strong>${esc(t("info.license"))}</strong></div><span>${esc(app.license || "")}</span></div>` +
    `<div class="row"><div class="row-text"><strong>${esc(t("info.repo"))}</strong><small><a href="${esc(app.repo || "#")}" target="_blank" rel="noopener">${esc(app.repo || "")}</a></small></div></div>` +
    `</div>` +
    `<div class="card"><h2>${esc(t("uninstall.title"))}</h2><p class="sub">${esc(t("uninstall.sub"))}</p>` +
    `<div class="inline" style="margin-top:12px"><button type="button" id="uninstall-button" class="btn danger">${esc(t("uninstall.button"))}</button></div></div>`;
}

async function uninstallApp() {
  if (!window.confirm(t("uninstall.confirm.body"))) return;
  try {
    await api("/api/uninstall", { method: "POST", body: {} });
    toast(t("uninstall.start"));
  } catch (err) {
    toast(err.message);
  }
}

/* ---------------------------------------------------------- mises à jour live */

function updateLive() {
  const section = state.section;
  if (section === "dashboard") {
    const panel = document.getElementById("panel");
    if (panel) panel.innerHTML = dashboardHtml();
  } else if (section === "downloads") {
    renderDownloads();
  } else if (section === "torrent") {
    renderTorrents();
  } else if (section === "updates") {
    renderUpdates();
  } else if (section === "account") {
    fillAccount();
  }
}

/* --------------------------------------------------------------- langue */

async function onLanguageChange() {
  const select = document.getElementById("lang-select");
  await setSetting("language", select.value);
  state.schema = null;
  await refreshState(true);
}

/* --------------------------------------------------------------- init */

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("login-form").addEventListener("submit", submitLogin);
  document.getElementById("logout-btn").addEventListener("click", logout);
  document.getElementById("lang-select").addEventListener("change", onLanguageChange);
  const panelEl = document.getElementById("panel");
  if (panelEl) panelEl.addEventListener("click", onPanelClick);
  initWebTheme();
  startApp().catch(() => showLogin());
});
