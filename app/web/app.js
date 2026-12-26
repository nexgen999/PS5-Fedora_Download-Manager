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
    viewMode: "tiles",
    filter: "",
    connected: false,
    localPath: "",
    remotePath: "/",
    local: [],
    remote: [],
    localSel: null,
    remoteSel: null,
    localLoaded: false,
    remoteLoading: false,
    remoteError: "",
    remoteNeedLoad: false,
    editing: null,
  },
  git: {
    repos: [],
    categories: [],
    tokens: [],
    providers: {},
    summary: {},
    viewMode: "tiles",
    filter: "",
    category: "all",
    provider: "all",
    loaded: false,
    detail: null,
    readmeOpen: false,
    readme: {},
  },
  torrentAvailable: true,
};

const SECTIONS = [
  ["dashboard", "web.nav.dashboard", "▦"],
  ["settings", "web.nav.settings", "⚙"],
  ["downloads", "downloads.title", "⬇"],
  ["ftp", "nav.ftp", "⇄"],
  ["git", "nav.git", "⑂"],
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
    try { state.ftp.viewMode = localStorage.getItem(FTP_VIEW_KEY) || "tiles"; } catch (err) { /* ignore */ }
    renderFtpPanel();
    loadFtpSites().then(() => {
      if (state.section === "ftp" && !state.ftp.connected) renderFtpSites();
      else if (state.section === "ftp") renderFtpBrowser();
    });
  } else if (section === "git") {
    try { state.git.viewMode = localStorage.getItem(GIT_VIEW_KEY) || "tiles"; } catch (err) { /* ignore */ }
    renderGitPanel();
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
    `<button type="button" class="btn" data-goto="git">⑂ ${esc(t("nav.git"))}</button>` +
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
    `<div class="dash-tool"><span class="dash-tool-icon">⑂</span><span class="dash-tool-name">${esc(t("nav.git"))}</span>` +
    `<span class="dash-tool-state">${esc(t("web.dashboard.git_repos", { count: (data.git && data.git.repos) || 0 }))}</span></div>` +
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

const FTP_ICONS = ["🌐", "🖥️", "🗄️", "📡", "🔐", "☁️", "🏠", "🎮", "🎬", "🎵", "📦", "⚡", "🛠️", "🧪", "🏢", "🔒"];
const FTP_COLORS = ["", "#3584e4", "#8b6cf6", "#e0567a", "#f0a020", "#26a269", "#14a3b8", "#64748b"];
const FTP_VIEW_KEY = "ps5dl-ftp-view";

let ftpKeysBound = false;

function ftpSite() {
  return state.ftp.sites.find((site) => String(site.id) === String(state.ftp.siteId)) || null;
}

function ftpSiteIconHtml(site, extra) {
  const color = (site && site.color) || "";
  const cls = "ftp-site-icon" + (color ? " custom" : "") + (extra ? " " + extra : "");
  const style = color ? ` style="--site-color:${esc(color)}"` : "";
  return `<span class="${cls}"${style}>${esc((site && site.icon) || "🌐")}</span>`;
}

function ftpFileIcon(entry) {
  if (entry.is_dir) return "📁";
  const name = String(entry.name || "").toLowerCase();
  const ext = name.includes(".") ? name.split(".").pop() : "";
  if (["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "ico"].includes(ext)) return "🖼️";
  if (["mp4", "mkv", "avi", "mov", "webm", "ts", "m2ts"].includes(ext)) return "🎬";
  if (["mp3", "flac", "wav", "ogg", "m4a", "aac"].includes(ext)) return "🎵";
  if (["zip", "rar", "7z", "tar", "gz", "xz", "bz2"].includes(ext)) return "🗜️";
  if (["pkg", "exe", "run", "appimage", "deb", "rpm"].includes(ext)) return "📦";
  if (["json", "js", "ts", "py", "sh", "html", "css", "xml", "yml", "yaml", "txt", "md"].includes(ext)) return "📜";
  return "📄";
}

function ftpDate(ts) {
  const value = Number(ts || 0);
  if (!value) return "";
  try {
    return new Date(value * 1000).toLocaleString(state.lang, {
      day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit",
    });
  } catch (err) {
    return "";
  }
}

function ftpJoin(dir, name) {
  const base = String(dir || "/").replace(/\/+$/, "");
  return base + "/" + String(name).replace(/^\/+/, "");
}

function ftpParent(side, path) {
  const current = String(path || "/").replace(/\/+$/, "");
  if (!current) return "/";
  const index = current.lastIndexOf("/");
  const parent = index > 0 ? current.slice(0, index) : "/";
  return parent || "/";
}

function ftpBindKeys() {
  if (ftpKeysBound) return;
  ftpKeysBound = true;
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (document.querySelector(".ftp-menu")) { ftpCloseMenu(); return; }
    if (document.querySelector(".ftp-overlay")) ftpCloseDialog();
  });
  window.addEventListener("resize", () => ftpCloseMenu());
  if (document.getElementById("panel")) {
    document.getElementById("panel").addEventListener("scroll", () => ftpCloseMenu(), true);
  }
}

async function ftpCopy(text) {
  const value = String(text || "");
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(value);
    } else {
      throw new Error("clipboard");
    }
  } catch (err) {
    const area = document.createElement("textarea");
    area.value = value;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try { document.execCommand("copy"); } catch (e) { /* ignore */ }
    area.remove();
  }
  toast(t("ftp.site.copied", { text: value }));
}

/* ----------------------------------------------------------- menus & dialogues */

function ftpCloseMenu() {
  const menus = document.querySelectorAll(".ftp-menu");
  if (!menus.length) return;
  menus.forEach((menu) => {
    menu.classList.remove("open");
    setTimeout(() => menu.remove(), 150);
  });
  document.removeEventListener("pointerdown", ftpMenuOutside, true);
}

function ftpMenuOutside(event) {
  if (event.target && event.target.closest && event.target.closest(".ftp-menu")) return;
  ftpCloseMenu();
}

function ftpOpenMenu(items, x, y) {
  ftpCloseMenu();
  const menu = document.createElement("div");
  menu.className = "ftp-menu";
  menu.setAttribute("role", "menu");
  for (const item of items) {
    if (!item || item.sep) {
      const sep = document.createElement("div");
      sep.className = "ftp-menu-sep";
      menu.appendChild(sep);
      continue;
    }
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ftp-menu-item" + (item.danger ? " danger" : "");
    button.disabled = !!item.disabled;
    button.setAttribute("role", "menuitem");
    button.innerHTML = `<span class="ftp-menu-icon">${item.icon || ""}</span>` +
      `<span class="ftp-menu-label">${esc(item.label)}</span>` +
      (item.hint ? `<small>${esc(item.hint)}</small>` : "");
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      ftpCloseMenu();
      if (item.run) item.run();
    });
    menu.appendChild(button);
  }
  document.body.appendChild(menu);
  const rect = menu.getBoundingClientRect();
  const pad = 8;
  const left = Math.min(Math.max(pad, x), Math.max(pad, window.innerWidth - rect.width - pad));
  const top = Math.min(Math.max(pad, y), Math.max(pad, window.innerHeight - rect.height - pad));
  menu.style.left = left + "px";
  menu.style.top = top + "px";
  // Origine de l'animation : le point d'ouverture (clic ou bouton).
  menu.style.transformOrigin = `${Math.max(0, x - left)}px ${Math.max(0, y - top)}px`;
  requestAnimationFrame(() => menu.classList.add("open"));
  setTimeout(() => document.addEventListener("pointerdown", ftpMenuOutside, true), 0);
  const first = menu.querySelector("button:not(:disabled)");
  if (first) first.focus({ preventScroll: true });
  return menu;
}

function ftpCloseDialog() {
  document.querySelectorAll(".ftp-overlay").forEach((node) => node.remove());
}

function ftpOpenDialog(options) {
  ftpCloseMenu();
  ftpCloseDialog();
  const overlay = document.createElement("div");
  overlay.className = "ftp-overlay";
  overlay.innerHTML = `<div class="ftp-modal" role="dialog" aria-modal="true">` +
    `<div class="ftp-modal-head"><span class="ftp-modal-icon">${options.icon || ""}</span>` +
    `<h2>${esc(options.title || "")}</h2>` +
    `<button type="button" class="ftp-icon-btn" data-dialog-close title="${esc(t("common.close"))}">✕</button></div>` +
    `<div class="ftp-modal-body">${options.body || ""}</div>` +
    `<div class="ftp-modal-foot">` +
    `<button type="button" class="btn" data-dialog-close>${esc(options.cancelLabel || t("common.cancel"))}</button>` +
    `<button type="button" class="btn ${options.danger ? "danger" : "primary"}" id="ftp-dialog-ok">${esc(options.confirmLabel || t("common.save"))}</button>` +
    `</div></div>`;
  document.body.appendChild(overlay);
  requestAnimationFrame(() => overlay.classList.add("open"));
  overlay.addEventListener("mousedown", (event) => { if (event.target === overlay) ftpCloseDialog(); });
  overlay.querySelectorAll("[data-dialog-close]").forEach((button) => button.addEventListener("click", ftpCloseDialog));
  overlay.querySelector("#ftp-dialog-ok").addEventListener("click", () => {
    if (options.onConfirm && options.onConfirm(overlay) === false) return;
    ftpCloseDialog();
  });
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.target && event.target.tagName === "INPUT") {
      event.preventDefault();
      const ok = overlay.querySelector("#ftp-dialog-ok");
      if (ok) ok.click();
    }
  });
  if (options.onOpen) options.onOpen(overlay);
  const focus = overlay.querySelector("[data-autofocus]") || overlay.querySelector("input");
  if (focus) setTimeout(() => { focus.focus(); if (focus.select) focus.select(); }, 80);
  return overlay;
}

function ftpConfirm(title, body, confirmLabel, onConfirm, danger) {
  return ftpOpenDialog({
    title, body, confirmLabel, icon: danger === false ? "❓" : "🗑️",
    danger: danger !== false,
    onConfirm: () => { if (onConfirm) onConfirm(); return true; },
  });
}

function ftpPrompt(title, label, value, onConfirm, icon) {
  const overlay = ftpOpenDialog({
    title, icon: icon || "✏️", confirmLabel: t("common.ok"),
    body: `<label class="ftp-field"><span>${esc(label)}</span>` +
      `<input type="text" id="ftp-dialog-input" data-autofocus value="${esc(value || "")}"></label>`,
    onConfirm: (root) => {
      const input = root.querySelector("#ftp-dialog-input");
      const text = input ? input.value.trim() : "";
      if (!text) { if (input) input.focus(); return false; }
      if (onConfirm) onConfirm(text);
      return true;
    },
  });
  return overlay;
}

/* ------------------------------------------------------------- sites (tuiles / liste) */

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
  ftpBindKeys();
  if (state.ftp.connected) renderFtpBrowser(panel);
  else renderFtpSites(panel);
}

function renderFtpSites(panel) {
  panel = panel || document.getElementById("panel");
  if (!panel) return;
  ftpCloseMenu();
  const view = state.ftp.viewMode === "list" ? "list" : "tiles";
  const query = String(state.ftp.filter || "").trim().toLowerCase();
  const sites = state.ftp.sites.filter((site) => {
    if (!query) return true;
    return [site.name, site.host, site.user].some((value) => String(value || "").toLowerCase().includes(query));
  });
  panel.innerHTML =
    `<div class="ftp-top"><div><h1>${esc(t("nav.ftp"))}</h1><p class="sub">${esc(t("ftp.web.sub"))}</p></div>` +
    `<div class="ftp-top-actions">` +
    `<div class="ftp-search"><span class="ftp-search-icon">🔍</span>` +
    `<input type="search" id="ftp-search" placeholder="${esc(t("ftp.sites.search"))}" value="${esc(state.ftp.filter || "")}"></div>` +
    `<div class="ftp-seg" role="group">` +
    `<button type="button" data-ftp-view="tiles" class="${view === "tiles" ? "active" : ""}" title="${esc(t("ftp.view.tiles"))}">▦<span>${esc(t("ftp.view.tiles"))}</span></button>` +
    `<button type="button" data-ftp-view="list" class="${view === "list" ? "active" : ""}" title="${esc(t("ftp.view.list"))}">☰<span>${esc(t("ftp.view.list"))}</span></button>` +
    `</div>` +
    `<button type="button" id="ftp-site-new" class="btn primary">＋ ${esc(t("ftp.site.new"))}</button>` +
    `</div></div>` +
    `<div class="ftp-sites-bar"><span class="chip">${esc(t("ftp.sites.count", { count: state.ftp.sites.length }))}</span></div>` +
    `<div id="ftp-sites-view" class="ftp-sites ${view}"></div>`;

  const container = document.getElementById("ftp-sites-view");
  if (!state.ftp.sites.length) {
    container.innerHTML = `<div class="card ftp-empty">` +
      `<div class="ftp-empty-art">📡</div><h2>${esc(t("ftp.sites.empty.title"))}</h2>` +
      `<p class="sub">${esc(t("ftp.sites.empty.sub"))}</p>` +
      `<button type="button" class="btn primary" data-empty-new>＋ ${esc(t("ftp.site.new"))}</button></div>`;
    container.querySelector("[data-empty-new]").addEventListener("click", () => ftpSiteDialog(null));
  } else if (!sites.length) {
    container.innerHTML = `<div class="card ftp-empty"><div class="ftp-empty-art">🔍</div>` +
      `<p class="sub">${esc(t("ftp.sites.search"))}</p></div>`;
  } else if (view === "tiles") {
    container.innerHTML = sites.map((site) => {
      const tags =
        (site.tls ? `<span class="chip ftp-tag tls">🔒 FTPS</span>` : "") +
        (site.passive !== false ? `<span class="chip ftp-tag">${esc(t("ftp.site.passive"))}</span>` : "") +
        `<span class="chip ftp-tag path">${esc(site.remote_dir || "/")}</span>`;
      return `<article class="ftp-site-card" data-site="${esc(site.id)}" tabindex="0">` +
        `<button type="button" class="ftp-icon-btn ftp-site-more" data-site-menu="${esc(site.id)}" title="${esc(t("ftp.site.more"))}">⋯</button>` +
        `<div class="ftp-card-top">${ftpSiteIconHtml(site)}` +
        `<div class="ftp-card-title"><strong>${esc(site.name || site.host)}</strong>` +
        `<small>${esc(site.user || "anonymous")}@${esc(site.host)}:${esc(site.port)}</small></div></div>` +
        `<div class="ftp-card-tags">${tags}</div>` +
        `<div class="ftp-card-actions">` +
        `<button type="button" class="btn primary" data-connect>▶ ${esc(t("ftp.site.connect"))}</button>` +
        `<button type="button" class="btn" data-edit title="${esc(t("ftp.site.edit"))}">✏️</button>` +
        `</div></article>`;
    }).join("");
  } else {
    container.innerHTML = sites.map((site) => {
      const tags =
        (site.tls ? `<span class="chip ftp-tag tls">🔒 FTPS</span>` : "") +
        (site.passive !== false ? `<span class="chip ftp-tag">${esc(t("ftp.site.passive"))}</span>` : "");
      return `<div class="ftp-site-row" data-site="${esc(site.id)}" tabindex="0">` +
        `${ftpSiteIconHtml(site, "small")}` +
        `<div class="ftp-row-main"><strong>${esc(site.name || site.host)}</strong>` +
        `<small>${esc(site.user || "anonymous")}@${esc(site.host)}:${esc(site.port)} · ${esc(site.remote_dir || "/")}</small></div>` +
        `<div class="ftp-row-tags">${tags}</div>` +
        `<div class="ftp-row-actions">` +
        `<button type="button" class="btn small primary" data-connect>▶ ${esc(t("ftp.site.connect"))}</button>` +
        `<button type="button" class="ftp-icon-btn" data-edit title="${esc(t("ftp.site.edit"))}">✏️</button>` +
        `<button type="button" class="ftp-icon-btn" data-site-menu="${esc(site.id)}" title="${esc(t("ftp.site.more"))}">⋯</button>` +
        `</div></div>`;
    }).join("");
  }

  document.getElementById("ftp-site-new").addEventListener("click", () => ftpSiteDialog(null));
  panel.querySelectorAll("button[data-ftp-view]").forEach((button) => {
    button.addEventListener("click", () => {
      state.ftp.viewMode = button.dataset.ftpView;
      try { localStorage.setItem(FTP_VIEW_KEY, state.ftp.viewMode); } catch (err) { /* ignore */ }
      renderFtpSites();
    });
  });
  const search = document.getElementById("ftp-search");
  if (search) {
    search.addEventListener("input", () => {
      state.ftp.filter = search.value;
      const caret = search.selectionStart;
      renderFtpSites();
      const again = document.getElementById("ftp-search");
      if (again) { again.focus(); try { again.setSelectionRange(caret, caret); } catch (err) { /* ignore */ } }
    });
  }
  const siteById = (id) => state.ftp.sites.find((site) => String(site.id) === String(id));
  const viewEl = document.getElementById("ftp-sites-view");
  viewEl.addEventListener("click", (event) => {
    const target = event.target;
    const holder = target.closest("[data-site]");
    if (!holder) return;
    const site = siteById(holder.dataset.site);
    if (!site) return;
    if (target.closest("[data-connect]")) { ftpConnect(site.id); return; }
    if (target.closest("[data-edit]")) { ftpSiteDialog(site); return; }
    const more = target.closest("[data-site-menu]");
    if (more) {
      const rect = more.getBoundingClientRect();
      ftpSiteMenu(site, rect.right, rect.bottom + 4);
    }
  });
  viewEl.addEventListener("dblclick", (event) => {
    const holder = event.target.closest("[data-site]");
    if (!holder || event.target.closest("button")) return;
    const site = siteById(holder.dataset.site);
    if (site) ftpConnect(site.id);
  });
  viewEl.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.target.closest("button")) return;
    const holder = event.target.closest("[data-site]");
    const site = holder && siteById(holder.dataset.site);
    if (site) ftpConnect(site.id);
  });
  viewEl.addEventListener("contextmenu", (event) => {
    const holder = event.target.closest("[data-site]");
    if (!holder) return;
    const site = siteById(holder.dataset.site);
    if (!site) return;
    event.preventDefault();
    ftpSiteMenu(site, event.clientX, event.clientY);
  });

  if (!state.ftp.localLoaded) {
    state.ftp.localLoaded = true;
    ftpLoadLocal("");
  }
}

function ftpSiteMenu(site, x, y) {
  ftpOpenMenu([
    { icon: "▶", label: t("ftp.site.connect"), run: () => ftpConnect(site.id) },
    { icon: "🔌", label: t("ftp.site.test"), run: () => ftpTestSite(site) },
    { icon: "✏️", label: t("ftp.site.edit"), run: () => ftpSiteDialog(site) },
    { icon: "⧉", label: t("ftp.site.duplicate"), run: () => ftpDuplicateSite(site) },
    { icon: "📋", label: t("ftp.site.copy_host"), run: () => ftpCopy(`${site.host}:${site.port}`) },
    { sep: true },
    { icon: "🗑️", label: t("ftp.site.delete"), danger: true, run: () => ftpDeleteSite(site) },
  ], x, y);
}

async function ftpTestSite(site) {
  toast(t("ftp.site.testing"));
  try {
    const data = await api("/api/ftp/test", { method: "POST", body: { site_id: site.id } });
    toast(t("ftp.site.test.ok", { path: data.path || "/" }));
  } catch (err) {
    toast(t("ftp.site.test.fail", { error: err.message }));
  }
}

async function ftpDuplicateSite(site) {
  try {
    const data = await api("/api/ftp/sites", { method: "POST", body: { action: "duplicate", id: site.id } });
    toast(t("ftp.site.saved"));
    await loadFtpSites(state.ftp.siteId);
    if (state.section === "ftp" && !state.ftp.connected) renderFtpSites();
    return data.site;
  } catch (err) { toast(err.message); return null; }
}

function ftpDeleteSite(site) {
  const name = site.name || site.host;
  ftpConfirm(
    t("ftp.site.delete.title"),
    `<p>${esc(t("ftp.site.delete.body", { name }))}</p>`,
    t("ftp.site.delete"),
    async () => {
      try {
        await api("/api/ftp/sites", { method: "POST", body: { action: "delete", id: site.id } });
        toast(t("ftp.site.deleted", { name }));
        await loadFtpSites("");
        if (state.ftp.siteId === String(site.id)) {
          state.ftp.remote = [];
          state.ftp.remoteSel = null;
        }
        if (state.section === "ftp") renderFtpSites();
      } catch (err) { toast(err.message); }
    }
  );
}

function ftpSiteDialog(site) {
  const editing = site ? Object.assign({}, site) : { port: 21, remote_dir: "/", passive: true, icon: "🌐", color: "" };
  let icon = editing.icon || "🌐";
  let color = editing.color || "";
  const updating = !!(editing.id);
  const iconChoices = FTP_ICONS.concat(FTP_ICONS.includes(icon) ? [] : [icon]);
  const body =
    `<div class="ftp-site-preview">${ftpSiteIconHtml(editing)}` +
    `<div><strong id="ftp-preview-name">${esc(editing.name || editing.host || t("ftp.site.new"))}</strong>` +
    `<small id="ftp-preview-host">${esc((editing.user || "anonymous") + "@" + (editing.host || "…") + ":" + (editing.port || 21))}</small></div></div>` +
    `<div class="ftp-form-grid">` +
    `<label class="ftp-field"><span>${esc(t("ftp.site.name"))}</span><input type="text" id="ftp-f-name" value="${esc(editing.name || "")}"></label>` +
    `<label class="ftp-field"><span>${esc(t("ftp.site.host"))}</span><input type="text" id="ftp-f-host" value="${esc(editing.host || "")}" placeholder="ftp.exemple.org" data-autofocus></label>` +
    `<label class="ftp-field"><span>${esc(t("ftp.site.port"))}</span><input type="number" id="ftp-f-port" value="${esc(editing.port || 21)}" min="1" max="65535"></label>` +
    `<label class="ftp-field"><span>${esc(t("ftp.site.user"))}</span><input type="text" id="ftp-f-user" value="${esc(editing.user || "")}" placeholder="anonymous"></label>` +
    `<label class="ftp-field"><span>${esc(t("ftp.site.password"))}</span><input type="password" id="ftp-f-pass" value="" placeholder="${esc(updating ? t("ftp.site.pass.keep") : "")}"></label>` +
    `<label class="ftp-field"><span>${esc(t("ftp.site.remote_dir"))}</span><input type="text" id="ftp-f-dir" value="${esc(editing.remote_dir || "/")}"></label>` +
    `</div>` +
    `<div class="ftp-checks">` +
    `<label class="ftp-toggle"><input type="checkbox" id="ftp-f-tls" ${editing.tls ? "checked" : ""}><span>🔒 ${esc(t("ftp.site.tls"))}</span></label>` +
    `<label class="ftp-toggle"><input type="checkbox" id="ftp-f-passive" ${editing.passive !== false ? "checked" : ""}><span>⇄ ${esc(t("ftp.site.passive"))}</span></label>` +
    `</div>` +
    `<div class="ftp-custom-row"><span class="ftp-custom-label">${esc(t("ftp.site.icon"))}</span>` +
    `<div class="ftp-icon-picker">` +
    iconChoices.map((item) => `<button type="button" class="ftp-icon-choice${item === icon ? " active" : ""}" data-icon="${esc(item)}">${esc(item)}</button>`).join("") +
    `</div>` +
    `<input type="text" id="ftp-f-icon" class="ftp-icon-input" maxlength="4" value="${esc(icon)}" placeholder="${esc(t("ftp.site.icon.custom"))}" title="${esc(t("ftp.site.icon.custom"))}">` +
    `</div>` +
    `<div class="ftp-custom-row"><span class="ftp-custom-label">${esc(t("ftp.site.color"))}</span>` +
    `<div class="ftp-color-picker">` +
    FTP_COLORS.map((item) => `<button type="button" class="ftp-color-choice${item === color ? " active" : ""}" data-color="${esc(item)}"` +
      (item ? ` style="background:${esc(item)}"` : "") + ` title="${esc(item || t("ftp.site.color.default"))}">${item ? "" : "A"}</button>`).join("") +
    `</div></div>` +
    (updating ? `<div class="ftp-test-line hidden" id="ftp-site-test"></div>` : "");

  ftpOpenDialog({
    title: updating ? t("ftp.site.edit") : t("ftp.site.new"),
    icon: "🖥️", confirmLabel: t("common.save"), body,
    onOpen: (root) => {
      const preview = root.querySelector(".ftp-site-preview");
      const refresh = () => {
        preview.innerHTML = ftpSiteIconHtml({ icon, color }) +
          `<div><strong id="ftp-preview-name">${esc(root.querySelector("#ftp-f-name").value.trim() || root.querySelector("#ftp-f-host").value.trim() || t("ftp.site.new"))}</strong>` +
          `<small id="ftp-preview-host">${esc((root.querySelector("#ftp-f-user").value.trim() || "anonymous") + "@" + (root.querySelector("#ftp-f-host").value.trim() || "…") + ":" + (parseInt(root.querySelector("#ftp-f-port").value, 10) || 21))}</small></div>`;
      };
      ["ftp-f-name", "ftp-f-host", "ftp-f-user", "ftp-f-port"].forEach((id) => {
        root.querySelector("#" + id).addEventListener("input", refresh);
      });
      root.querySelectorAll("[data-icon]").forEach((button) => {
        button.addEventListener("click", () => {
          icon = button.dataset.icon;
          root.querySelector("#ftp-f-icon").value = icon;
          root.querySelectorAll("[data-icon]").forEach((other) => other.classList.toggle("active", other === button));
          refresh();
        });
      });
      root.querySelector("#ftp-f-icon").addEventListener("input", (event) => {
        icon = event.target.value.trim() || "🌐";
        root.querySelectorAll("[data-icon]").forEach((other) => other.classList.toggle("active", other.dataset.icon === icon));
        refresh();
      });
      root.querySelectorAll("[data-color]").forEach((button) => {
        button.addEventListener("click", () => {
          color = button.dataset.color;
          root.querySelectorAll("[data-color]").forEach((other) => other.classList.toggle("active", other === button));
          refresh();
        });
      });
      if (updating) {
        const testLine = root.querySelector("#ftp-site-test");
        const testButton = document.createElement("button");
        testButton.type = "button";
        testButton.className = "btn small ftp-test-btn";
        testButton.textContent = "🔌 " + t("ftp.site.test");
        testLine.after(testButton);
        testButton.addEventListener("click", async () => {
          testLine.className = "ftp-test-line";
          testLine.textContent = t("ftp.site.testing");
          try {
            const data = await api("/api/ftp/test", { method: "POST", body: { site_id: editing.id } });
            testLine.className = "ftp-test-line ok";
            testLine.textContent = "✓ " + t("ftp.site.test.ok", { path: data.path || "/" });
          } catch (err) {
            testLine.className = "ftp-test-line err";
            testLine.textContent = "✕ " + t("ftp.site.test.fail", { error: err.message });
          }
        });
      }
    },
    onConfirm: async (root) => {
      const payload = {
        id: editing.id || "",
        name: root.querySelector("#ftp-f-name").value.trim(),
        host: root.querySelector("#ftp-f-host").value.trim(),
        port: parseInt(root.querySelector("#ftp-f-port").value, 10) || 21,
        user: root.querySelector("#ftp-f-user").value.trim(),
        password: root.querySelector("#ftp-f-pass").value,
        remote_dir: root.querySelector("#ftp-f-dir").value.trim() || "/",
        tls: root.querySelector("#ftp-f-tls").checked,
        passive: root.querySelector("#ftp-f-passive").checked,
        icon,
        color,
      };
      if (!payload.host) {
        toast(t("ftp.site.host"));
        root.querySelector("#ftp-f-host").focus();
        return false;
      }
      try {
        const data = await api("/api/ftp/sites", { method: "POST", body: payload });
        await loadFtpSites(data.site ? String(data.site.id) : state.ftp.siteId);
        toast(t("ftp.site.saved"));
        ftpCloseDialog();
        if (state.section === "ftp") {
          if (state.ftp.connected) renderFtpBrowser(); else renderFtpSites();
        }
      } catch (err) { toast(err.message); return false; }
      return true;
    },
  });
}

/* ------------------------------------------------------------------- connexion */

async function ftpConnect(siteId) {
  const site = state.ftp.sites.find((item) => String(item.id) === String(siteId));
  if (!site) return;
  state.ftp.siteId = String(site.id);
  state.ftp.remotePath = site.remote_dir || "/";
  state.ftp.remote = [];
  state.ftp.remoteSel = null;
  state.ftp.remoteLoading = true;
  state.ftp.remoteError = "";
  state.ftp.remoteNeedLoad = true;
  state.ftp.connected = true;
  ftpCloseMenu();
  toast(t("ftp.connecting", { name: site.name || site.host }));
  if (site.local_dir) {
    state.ftp.localLoaded = true;
    try {
      const data = await api("/api/ftp/local", { method: "POST", body: { path: site.local_dir } });
      state.ftp.localPath = data.path || state.ftp.localPath;
      state.ftp.local = data.entries || [];
    } catch (err) {
      state.ftp.localLoaded = false;
    }
  }
  if (state.section === "ftp") renderFtpBrowser();
}

function ftpDisconnect() {
  state.ftp.connected = false;
  state.ftp.remote = [];
  state.ftp.remoteSel = null;
  state.ftp.remoteError = "";
  ftpCloseMenu();
  if (state.section === "ftp") renderFtpSites();
}

/* --------------------------------------------------------------- explorateur */

function ftpPaneHtml(side) {
  const isLocal = side === "local";
  const title = t(isLocal ? "ftp.local" : "ftp.remote");
  return `<div class="card ftp-pane" data-side="${side}">` +
    `<div class="ftp-pane-head">` +
    `<div class="ftp-pane-title"><span class="ftp-pane-dot ${side}"></span><h2>${esc(title)}</h2></div>` +
    `<div class="ftp-pane-tools">` +
    `<button type="button" class="ftp-icon-btn" data-pane-menu="${side}" title="${esc(t("ftp.more"))}">☰</button>` +
    `<button type="button" class="ftp-icon-btn" data-ftp="${side}-mkdir" title="${esc(t("ftp.mkdir"))}">＋</button>` +
    `<button type="button" class="ftp-icon-btn" data-ftp="${side}-up" title="${esc(t("ftp.parent"))}">↑</button>` +
    `<button type="button" class="ftp-icon-btn" data-ftp="${side}-refresh" title="${esc(t("ftp.refresh"))}">⟳</button>` +
    `</div></div>` +
    `<div class="ftp-crumbs" data-crumbs="${side}"></div>` +
    `<ul class="ftp-list" id="ftp-${side}-list" data-side="${side}" tabindex="0"></ul>` +
    `<div class="ftp-pane-foot"><span class="ftp-sel-info" id="ftp-${side}-info"></span>` +
    `<button type="button" class="btn small primary" id="ftp-${isLocal ? "upload" : "download"}">` +
    `${isLocal ? "⤴ " + esc(t("ftp.upload")) : "⤵ " + esc(t("ftp.download"))}</button></div>` +
    `</div>`;
}

function renderFtpBrowser(panel) {
  panel = panel || document.getElementById("panel");
  if (!panel) return;
  const site = ftpSite();
  if (!site) { state.ftp.connected = false; renderFtpSites(panel); return; }
  ftpCloseMenu();
  panel.innerHTML =
    `<div class="card ftp-conn">` +
    `<button type="button" class="ftp-icon-btn" id="ftp-back" title="${esc(t("ftp.back"))}">←</button>` +
    ftpSiteIconHtml(site, "small") +
    `<div class="ftp-conn-text"><strong>${esc(site.name || site.host)}</strong>` +
    `<small>${esc(site.user || "anonymous")}@${esc(site.host)}:${esc(site.port)}</small></div>` +
    `<span class="ftp-conn-state"><span class="ftp-conn-dot"></span>${esc(t("ftp.site.connected"))}</span>` +
    (site.tls ? `<span class="chip ftp-tag tls">🔒 FTPS</span>` : "") +
    `<div class="ftp-conn-actions">` +
    `<button type="button" class="btn small" id="ftp-refresh-all">⟳ ${esc(t("ftp.refresh"))}</button>` +
    `<button type="button" class="btn small" id="ftp-disconnect">${esc(t("ftp.site.disconnect"))}</button>` +
    `</div></div>` +
    `<div class="ftp-panes">` + ftpPaneHtml("local") + ftpPaneHtml("remote") + `</div>`;

  document.getElementById("ftp-back").addEventListener("click", ftpDisconnect);
  document.getElementById("ftp-disconnect").addEventListener("click", ftpDisconnect);
  document.getElementById("ftp-refresh-all").addEventListener("click", async () => {
    await Promise.all([ftpLoadLocal(state.ftp.localPath), ftpLoadRemote(state.ftp.remotePath)]);
  });
  panel.querySelectorAll("button[data-ftp]").forEach((button) => {
    button.addEventListener("click", () => {
      const parts = button.dataset.ftp.split("-");
      ftpTool(parts[0], parts[1]);
    });
  });
  panel.querySelectorAll("button[data-pane-menu]").forEach((button) => {
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      const rect = button.getBoundingClientRect();
      ftpFolderMenu(button.dataset.paneMenu, rect.right - 190, rect.bottom + 6);
    });
  });
  document.getElementById("ftp-upload").addEventListener("click", () => {
    const entry = state.ftp.localSel;
    if (!entry) { toast(t("ftp.select.first")); return; }
    ftpUploadEntry(entry);
  });
  document.getElementById("ftp-download").addEventListener("click", () => {
    const entry = state.ftp.remoteSel;
    if (!entry) { toast(t("ftp.select.first")); return; }
    ftpDownloadEntry("remote", entry);
  });
  ftpBindPane("local");
  ftpBindPane("remote");

  if (!state.ftp.localLoaded) {
    state.ftp.localLoaded = true;
    ftpLoadLocal(state.ftp.localPath || "");
  }
  if (state.ftp.remoteNeedLoad) {
    state.ftp.remoteNeedLoad = false;
    ftpLoadRemote(state.ftp.remotePath);
  }
  renderFtpLists();
}

function ftpBindPane(side) {
  const list = document.getElementById(`ftp-${side}-list`);
  const crumbs = document.querySelector(`[data-crumbs="${side}"]`);
  if (!list) return;
  list.addEventListener("click", (event) => {
    const row = event.target.closest(".ftp-row");
    if (!row) return;
    const entry = state.ftp[side][Number(row.dataset.index)];
    if (!entry) return;
    state.ftp[side + "Sel"] = entry;
    const moreButton = event.target.closest(".ftp-row-more");
    const rect = moreButton ? moreButton.getBoundingClientRect() : null;
    renderFtpLists();
    if (moreButton && rect) ftpFileMenu(side, entry, rect.right, rect.bottom + 4);
  });
  list.addEventListener("dblclick", (event) => {
    const row = event.target.closest(".ftp-row");
    if (!row || event.target.closest(".ftp-row-more")) return;
    const entry = state.ftp[side][Number(row.dataset.index)];
    if (entry && entry.is_dir) ftpOpenEntry(side, entry);
  });
  list.addEventListener("keydown", (event) => {
    const entry = state.ftp[side + "Sel"];
    if (!entry) return;
    if (event.key === "Enter" && entry.is_dir) { event.preventDefault(); ftpOpenEntry(side, entry); }
    if (event.key === "Delete") { event.preventDefault(); ftpDeleteEntry(side, entry); }
    if (event.key === "F2") {
      event.preventDefault();
      if (side === "local") ftpRenameLocalDialog(entry); else ftpRenameRemoteDialog(entry);
    }
  });
  list.addEventListener("contextmenu", (event) => {
    event.preventDefault();
    const row = event.target.closest(".ftp-row");
    if (row) {
      const entry = state.ftp[side][Number(row.dataset.index)];
      if (!entry) return;
      state.ftp[side + "Sel"] = entry;
      renderFtpLists();
      ftpFileMenu(side, entry, event.clientX, event.clientY);
    } else {
      ftpFolderMenu(side, event.clientX, event.clientY);
    }
  });
  if (crumbs) {
    crumbs.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-crumb]");
      if (!button) return;
      if (side === "local") ftpLoadLocal(button.dataset.crumb);
      else ftpLoadRemote(button.dataset.crumb);
    });
  }
}

function ftpCrumbsHtml(side, path) {
  const value = String(path || "/");
  const parts = value.split("/").filter(Boolean);
  // Racine : "/" pour le distant, et pour le local le premier "/" du chemin absolu.
  const html = [`<button type="button" class="ftp-crumb" data-crumb="/" title="/">${side === "local" ? "🖥️" : "🖧"} /</button>`];
  let current = "";
  parts.forEach((part) => {
    current += "/" + part;
    html.push(`<span class="ftp-crumb-sep">›</span><button type="button" class="ftp-crumb" data-crumb="${esc(current)}" title="${esc(current)}">${esc(part)}</button>`);
  });
  return html.join("");
}

function renderFtpLists() {
  const local = document.getElementById("ftp-local-list");
  const remote = document.getElementById("ftp-remote-list");
  if (!local || !remote) return;

  const localCrumbs = document.querySelector('[data-crumbs="local"]');
  if (localCrumbs) localCrumbs.innerHTML = ftpCrumbsHtml("local", state.ftp.localPath || "/");
  const remoteCrumbs = document.querySelector('[data-crumbs="remote"]');
  if (remoteCrumbs) remoteCrumbs.innerHTML = ftpCrumbsHtml("remote", state.ftp.remotePath || "/");

  local.innerHTML = state.ftp.local.length
    ? state.ftp.local.map((entry, index) => ftpRowHtml(entry, index, "local")).join("")
    : `<li class="ftp-empty-cell">📂 ${esc(t("ftp.empty"))}</li>`;

  if (state.ftp.remoteLoading) {
    remote.innerHTML = `<li class="ftp-empty-cell ftp-loading"><span class="ftp-spinner"></span> ${esc(t("common.loading"))}</li>`;
  } else if (state.ftp.remoteError) {
    remote.innerHTML = `<li class="ftp-empty-cell ftp-error">⚠️ ${esc(state.ftp.remoteError)}</li>`;
  } else if (!state.ftp.remote.length) {
    remote.innerHTML = `<li class="ftp-empty-cell">📂 ${esc(t("ftp.empty"))}</li>`;
  } else {
    remote.innerHTML = state.ftp.remote.map((entry, index) => ftpRowHtml(entry, index, "remote")).join("");
  }
  ftpUpdateInfo("local");
  ftpUpdateInfo("remote");
  ftpUpdateTransferButtons();
}

function ftpUpdateTransferButtons() {
  const upload = document.getElementById("ftp-upload");
  const download = document.getElementById("ftp-download");
  const site = ftpSite();
  if (upload) upload.disabled = !site || !state.ftp.localSel;
  if (download) download.disabled = !site || !state.ftp.remoteSel;
}

function ftpRowHtml(entry, index, side) {
  const selected = state.ftp[side + "Sel"];
  const active = selected && selected.path === entry.path ? " active" : "";
  const meta = [];
  meta.push(entry.is_dir ? t("ftp.folder") : humanSize(entry.size));
  const date = ftpDate(entry.mtime);
  if (date) meta.push(date);
  const mode = /^[0-7]{3,4}$/.test(entry.mode || "") ? entry.mode.slice(-3) : "";
  return `<li class="ftp-row${active}" data-index="${index}" tabindex="-1">` +
    `<span class="ftp-file-icon ${entry.is_dir ? "dir" : "file"}">${ftpFileIcon(entry)}</span>` +
    `<span class="ftp-file-main"><span class="ftp-name">${esc(entry.name)}</span>` +
    `<small>${esc(meta.join(" · "))}</small></span>` +
    (mode ? `<span class="ftp-mode" title="${esc(t("ftp.perms"))}">${esc(mode)}</span>` : "") +
    `<button type="button" class="ftp-icon-btn ftp-row-more" title="${esc(t("ftp.more"))}">⋮</button></li>`;
}

function ftpUpdateInfo(side) {
  const info = document.getElementById(`ftp-${side}-info`);
  if (!info) return;
  const entry = state.ftp[side + "Sel"];
  if (!entry) { info.textContent = ""; return; }
  const parts = [entry.name, entry.is_dir ? t("ftp.folder") : humanSize(entry.size)];
  if (/^[0-7]{3,4}$/.test(entry.mode || "")) parts.push("chmod " + entry.mode.slice(-3));
  info.textContent = parts.join(" · ");
  info.title = entry.path || "";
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
  if (state.ftp.connected) renderFtpLists();
}

async function ftpLoadRemote(path) {
  if (!state.ftp.siteId) { renderFtpLists(); return; }
  state.ftp.remoteLoading = true;
  state.ftp.remoteError = "";
  if (state.ftp.connected) renderFtpLists();
  try {
    const data = await api("/api/ftp/list", { method: "POST", body: { site_id: state.ftp.siteId, path: path || null } });
    state.ftp.remotePath = data.path || "/";
    state.ftp.remote = data.entries || [];
    state.ftp.remoteSel = null;
  } catch (err) {
    state.ftp.remote = [];
    state.ftp.remoteError = err.message;
    toast(err.message);
  }
  state.ftp.remoteLoading = false;
  if (state.ftp.connected) renderFtpLists();
}

async function ftpReloadSide(side) {
  if (side === "local") await ftpLoadLocal(state.ftp.localPath);
  else await ftpLoadRemote(state.ftp.remotePath);
}

async function ftpOpenEntry(side, entry) {
  if (!entry || !entry.is_dir) return;
  if (side === "local") await ftpLoadLocal(entry.path);
  else await ftpLoadRemote(entry.path);
}

async function ftpTool(side, name) {
  if (name === "refresh") { await ftpReloadSide(side); return; }
  if (name === "up") {
    const current = side === "local" ? state.ftp.localPath : state.ftp.remotePath;
    const parent = ftpParent(side, current);
    if (parent === String(current).replace(/\/+$/, "")) return;
    if (side === "local") await ftpLoadLocal(parent);
    else await ftpLoadRemote(parent);
    return;
  }
  if (name === "mkdir") {
    if (side === "remote" && !state.ftp.siteId) { toast(t("ftp.site.none")); return; }
    ftpMkdirDialog(side);
  }
}

/* --------------------------------------------------------------- menus d'actions */

function ftpFileMenu(side, entry, x, y) {
  const items = [];
  const isLocal = side === "local";
  const site = ftpSite();
  if (entry.is_dir) {
    items.push({ icon: "📂", label: t("ftp.open"), run: () => ftpOpenEntry(side, entry) });
  }
  if (isLocal) {
    items.push({
      icon: "⤴", label: t("ftp.upload"), disabled: !site,
      run: () => ftpUploadEntry(entry),
    });
  } else {
    items.push({ icon: "⤵", label: t("ftp.download"), run: () => ftpDownloadEntry(side, entry) });
  }
  items.push({ sep: true });
  items.push({ icon: "＋", label: t("ftp.mkdir"), run: () => ftpMkdirDialog(side) });
  items.push({ icon: "⟳", label: t("ftp.refresh"), run: () => ftpReloadSide(side) });
  items.push({ sep: true });
  items.push({
    icon: "✏️", label: t("ftp.rename"),
    run: () => (isLocal ? ftpRenameLocalDialog(entry) : ftpRenameRemoteDialog(entry)),
  });
  items.push({
    icon: "🔑", label: t("ftp.chmod"),
    run: () => ftpChmodDialog(side, entry),
  });
  items.push({ icon: "📋", label: t("ftp.copy_path"), run: () => ftpCopy(entry.path) });
  if (isLocal) {
    items.push({
      icon: "🖥️", label: t("ftp.open_in_manager"),
      run: () => ftpOpenInManager(entry.is_dir ? entry.path : state.ftp.localPath),
    });
  }
  items.push({ sep: true });
  items.push({ icon: "🗑️", label: t("ftp.delete"), danger: true, run: () => ftpDeleteEntry(side, entry) });
  ftpOpenMenu(items, x, y);
}

function ftpFolderMenu(side, x, y) {
  const isLocal = side === "local";
  const path = isLocal ? state.ftp.localPath : state.ftp.remotePath;
  const atRoot = !path || path === "/" || ftpParent(side, path) === String(path).replace(/\/+$/, "");
  const items = [
    { icon: "＋", label: t("ftp.mkdir"), run: () => ftpMkdirDialog(side) },
    { icon: "↑", label: t("ftp.parent"), disabled: atRoot, run: () => ftpTool(side, "up") },
    { icon: "⟳", label: t("ftp.refresh"), run: () => ftpReloadSide(side) },
    { icon: "📋", label: t("ftp.copy_path"), run: () => ftpCopy(path) },
  ];
  if (isLocal) {
    items.push({ icon: "🖥️", label: t("ftp.open_in_manager"), run: () => ftpOpenInManager(path) });
  } else {
    items.push({ sep: true });
    items.push({ icon: "🔌", label: t("ftp.site.test"), run: () => { const site = ftpSite(); if (site) ftpTestSite(site); } });
  }
  ftpOpenMenu(items, x, y);
}

/* ---------------------------------------------------------------- commandes */

function ftpMkdirDialog(side) {
  const isLocal = side === "local";
  if (!isLocal && !state.ftp.siteId) { toast(t("ftp.site.none")); return; }
  ftpPrompt(t(isLocal ? "ftp.mkdir.local" : "ftp.mkdir.remote"), t("ftp.name.placeholder"), "", async (name) => {
    if (name.includes("/")) { toast(t("ftp.name.invalid")); return; }
    try {
      if (isLocal) {
        await api("/api/ftp/local/mkdir", { method: "POST", body: { path: ftpJoin(state.ftp.localPath, name) } });
      } else {
        await api("/api/ftp/mkdir", { method: "POST", body: { site_id: state.ftp.siteId, path: ftpJoin(state.ftp.remotePath, name) } });
      }
      await ftpReloadSide(side);
    } catch (err) { toast(err.message); }
  }, "📁");
}

function ftpRenameLocalDialog(entry) {
  ftpPrompt(t("ftp.rename.title", { name: entry.name }), t("ftp.site.name"), entry.name, async (name) => {
    if (name === entry.name) return;
    if (name.includes("/")) { toast(t("ftp.name.invalid")); return; }
    try {
      await api("/api/ftp/local/rename", { method: "POST", body: { old: entry.path, new: ftpJoin(ftpParent("local", entry.path), name) } });
      toast(t("ftp.renamed", { name }));
      await ftpLoadLocal(state.ftp.localPath);
    } catch (err) { toast(err.message); }
  });
}

function ftpRenameRemoteDialog(entry) {
  if (!state.ftp.siteId) { toast(t("ftp.site.none")); return; }
  ftpPrompt(t("ftp.rename.title", { name: entry.name }), t("ftp.site.name"), entry.name, async (name) => {
    if (name === entry.name) return;
    if (name.includes("/")) { toast(t("ftp.name.invalid")); return; }
    try {
      await api("/api/ftp/rename", {
        method: "POST",
        body: { site_id: state.ftp.siteId, old: entry.path, new: ftpJoin(ftpParent("remote", entry.path), name) },
      });
      toast(t("ftp.renamed", { name }));
      await ftpLoadRemote(state.ftp.remotePath);
    } catch (err) { toast(err.message); }
  });
}

function ftpChmodDialog(side, entry) {
  const isLocal = side === "local";
  if (!isLocal && !state.ftp.siteId) { toast(t("ftp.site.none")); return; }
  const current = /^[0-7]{3,4}$/.test(entry.mode || "") ? entry.mode.slice(-3) : (entry.is_dir ? "755" : "644");
  const label = (key, text) => `<span class="ftp-chmod-label" title="${esc(text)}">${esc(text)}</span>`;
  const columns = [
    ["owner", t("ftp.chmod.owner")],
    ["group", t("ftp.chmod.group")],
    ["other", t("ftp.chmod.other")],
  ];
  const bits = [["r", t("ftp.chmod.read")], ["w", t("ftp.chmod.write")], ["x", t("ftp.chmod.exec")]];
  const body =
    `<p class="ftp-chmod-file">${ftpFileIcon(entry)} <strong>${esc(entry.name)}</strong> <span class="path-label">${esc(entry.path)}</span></p>` +
    `<div class="ftp-chmod-grid">` +
    columns.map(([group, title]) => `<div class="ftp-chmod-col"><div class="ftp-chmod-head">${esc(title)}</div>` +
      bits.map(([bit, tip]) => `<label class="ftp-chmod-box" title="${esc(tip)}">` +
        `<input type="checkbox" data-chmod="${group}-${bit}">${label(group + bit, bit)}</label>`).join("") +
      `</div>`).join("") +
    `</div>` +
    `<div class="ftp-chmod-row"><label class="ftp-field"><span>${esc(t("ftp.chmod.octal"))}</span>` +
    `<input type="text" id="ftp-chmod-octal" data-autofocus maxlength="4" value="${esc(current)}" inputmode="numeric"></label>` +
    `<div class="ftp-presets"><span class="ftp-custom-label">${esc(t("ftp.chmod.presets"))}</span>` +
    ["644", "755", "600", "700", "775", "777"].map((code) => `<button type="button" class="ftp-preset" data-preset="${code}">${code}</button>`).join("") +
    `</div></div>`;

  ftpOpenDialog({
    title: t("ftp.chmod.title", { name: entry.name }),
    icon: "🔑", confirmLabel: t("common.ok"), body,
    onOpen: (root) => {
      const boxes = {};
      root.querySelectorAll("[data-chmod]").forEach((box) => { boxes[box.dataset.chmod] = box; });
      const octal = root.querySelector("#ftp-chmod-octal");
      const boxesFromOctal = (code) => {
        const clean = String(code || "").replace(/[^0-7]/g, "").slice(-3).padStart(3, "0");
        columns.forEach(([group], index) => {
          const value = parseInt(clean[index], 10) || 0;
          boxes[`${group}-r`].checked = !!(value & 4);
          boxes[`${group}-w`].checked = !!(value & 2);
          boxes[`${group}-x`].checked = !!(value & 1);
        });
      };
      const currentOctal = () => columns.map(([group]) => {
        let value = 0;
        if (boxes[`${group}-r`].checked) value += 4;
        if (boxes[`${group}-w`].checked) value += 2;
        if (boxes[`${group}-x`].checked) value += 1;
        return String(value);
      }).join("");
      boxesFromOctal(current);
      Object.values(boxes).forEach((box) => box.addEventListener("change", () => {
        octal.value = currentOctal();
      }));
      octal.addEventListener("input", () => {
        const clean = octal.value.replace(/[^0-7]/g, "").slice(0, 3);
        if (clean.length === 3) boxesFromOctal(clean);
      });
      root.querySelectorAll("[data-preset]").forEach((button) => {
        button.addEventListener("click", () => {
          octal.value = button.dataset.preset;
          boxesFromOctal(button.dataset.preset);
        });
      });
    },
    onConfirm: async (root) => {
      const code = String(root.querySelector("#ftp-chmod-octal").value || "").replace(/[^0-7]/g, "");
      if (code.length < 3) { toast(t("ftp.chmod.octal")); return false; }
      const mode = "0" + code.slice(-3);
      try {
        if (isLocal) {
          await api("/api/ftp/local/chmod", { method: "POST", body: { path: entry.path, mode } });
        } else {
          await api("/api/ftp/chmod", { method: "POST", body: { site_id: state.ftp.siteId, path: entry.path, mode } });
        }
        toast(t("ftp.chmod.done", { name: entry.name, mode: code.slice(-3) }));
        ftpCloseDialog();
        await ftpReloadSide(side);
      } catch (err) { toast(err.message); return false; }
      return true;
    },
  });
}

function ftpDeleteEntry(side, entry) {
  const isLocal = side === "local";
  if (!isLocal && !state.ftp.siteId) { toast(t("ftp.site.none")); return; }
  const body = `<p>${esc(t("ftp.delete.body", { name: entry.name }))}</p>` +
    (entry.is_dir ? `<p class="ftp-warn">⚠️ ${esc(t("ftp.delete.folder.warn"))}</p>` : "");
  ftpConfirm(t("ftp.delete.title"), body, t("ftp.delete"), async () => {
    try {
      if (isLocal) {
        await api("/api/ftp/local/delete", { method: "POST", body: { path: entry.path, is_dir: !!entry.is_dir } });
      } else {
        await api("/api/ftp/delete", { method: "POST", body: { site_id: state.ftp.siteId, path: entry.path, is_dir: !!entry.is_dir } });
      }
      toast(t("ftp.deleted", { name: entry.name }));
      await ftpReloadSide(side);
    } catch (err) { toast(err.message); }
  });
}

async function ftpUploadEntry(entry) {
  if (!state.ftp.siteId) { toast(t("ftp.site.none")); return; }
  const isDir = !!entry.is_dir;
  toast(t(isDir ? "ftp.upload.folder.start" : "ftp.upload.start", { name: entry.name }));
  try {
    await api("/api/ftp/upload", {
      method: "POST",
      body: { site_id: state.ftp.siteId, local: entry.path, remote_dir: state.ftp.remotePath },
    });
    toast(t(isDir ? "ftp.upload.folder.done" : "ftp.upload.done", { name: entry.name }));
    await ftpLoadRemote(state.ftp.remotePath);
  } catch (err) { toast(err.message); }
}

async function ftpDownloadEntry(side, entry) {
  if (!state.ftp.siteId) { toast(t("ftp.site.none")); return; }
  if (entry.is_dir) { toast(t("ftp.select.file")); return; }
  try {
    await api("/api/ftp/download", { method: "POST", body: { site_id: state.ftp.siteId, path: entry.path } });
    toast(t("ftp.download.added", { name: entry.name }));
    await refreshState(false);
  } catch (err) { toast(err.message); }
}

async function ftpOpenInManager(path) {
  try {
    await api("/api/ftp/local/open", { method: "POST", body: { path: path || state.ftp.localPath } });
    toast(t("ftp.open.done"));
  } catch (err) { toast(t("ftp.open_folder.fail", { error: err.message })); }
}

/* ------------------------------------------------------------------- git */

const GIT_VIEW_KEY = "ps5dl-git-view";
const GIT_ICONS = ["📦", "🐙", "🦊", "🍵", "🎮", "🛠️", "🧰", "🧪", "🎬", "🎵", "🖼️", "📡", "🔐", "⚡", "🧠", "🚀", "🐧", "🕹️", "📱", "🧩", "📚", "☁️", "🔧"];
const GIT_CATEGORY_ICONS = ["🗂️", "📁", "🧰", "🎮", "🕹️", "🎬", "🎵", "🛠️", "🧪", "📚", "🚀", "🔐", "⚡", "🌐", "📦", "🔧"];
const GIT_COLORS = ["", "#3584e4", "#8b6cf6", "#e0567a", "#f0a020", "#26a269", "#14a3b8", "#64748b"];
const GIT_PROVIDER_ORDER = ["github", "gitlab", "gitea", "forgejo"];
const GIT_MAX_BODY = 420;

function gitProviderInfo(provider) {
  const providers = state.git.providers || {};
  return providers[provider] || { label: provider || "Git", host: "", icon: "📦" };
}

function gitProviderBadge(provider, compact) {
  const info = gitProviderInfo(provider);
  const cls = "git-provider p-" + esc(provider || "gitlab");
  if (compact) return `<span class="${cls} compact" title="${esc(info.label)}">${esc(info.icon || "")}</span>`;
  return `<span class="${cls}">${esc(info.icon || "")} ${esc(info.label)}</span>`;
}

function gitCategoryById(id) {
  return (state.git.categories || []).find((cat) => String(cat.id) === String(id || "")) || null;
}

function gitCategoryTree() {
  const cats = state.git.categories || [];
  const byParent = {};
  for (const cat of cats) {
    const parent = String(cat.parent || "");
    if (!byParent[parent]) byParent[parent] = [];
    byParent[parent].push(cat);
  }
  for (const key of Object.keys(byParent)) {
    byParent[key].sort((a, b) => String(a.name).localeCompare(String(b.name), state.lang));
  }
  const known = new Set(cats.map((cat) => String(cat.id)));
  const rows = [];
  const seen = new Set();
  function walk(parent, depth, names) {
    for (const cat of byParent[parent] || []) {
      const id = String(cat.id);
      if (seen.has(id)) continue;
      seen.add(id);
      rows.push({ cat, depth, path: names.concat(cat.name) });
      walk(id, depth + 1, names.concat(cat.name));
    }
  }
  walk("", 0, []);
  for (const cat of cats) {
    const parent = String(cat.parent || "");
    if (!seen.has(String(cat.id))) {
      rows.push({ cat, depth: 0, path: [cat.name] });
    }
    if (parent && !known.has(parent)) {
      rows[rows.length - 1].path = [cat.name];
    }
  }
  return rows;
}

function gitDescendants(categoryId) {
  const result = new Set([String(categoryId)]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const cat of state.git.categories || []) {
      if (result.has(String(cat.parent || "")) && !result.has(String(cat.id))) {
        result.add(String(cat.id));
        changed = true;
      }
    }
  }
  return result;
}

function gitCategoryLabel(cat) {
  const rows = gitCategoryTree();
  const row = rows.find((item) => String(item.cat.id) === String(cat.id));
  return row ? row.path.join(" / ") : String(cat.name || "");
}

function gitCategoryChip(repo) {
  const cat = gitCategoryById(repo.category);
  if (!cat) return "";
  const color = cat.color || "";
  const style = color ? ` style="--cat-color:${esc(color)}"` : "";
  return `<span class="git-cat-chip${color ? " custom" : ""}"${style}>${esc(cat.icon || "🗂️")} ${esc(cat.name)}</span>`;
}

function gitRepoIconHtml(repo, extra) {
  const color = (repo && repo.color) || "";
  const provider = (repo && repo.provider) || "github";
  const cls = "git-repo-icon" + (color ? " custom" : "") + (extra ? " " + extra : "");
  const style = color ? ` style="--repo-color:${esc(color)}"` : "";
  return `<span class="git-icon-wrap"><span class="${cls}"${style}>${esc((repo && repo.icon) || "📦")}</span>` +
    `<span class="git-badge p-${esc(provider)}" title="${esc(gitProviderInfo(provider).label || provider)}">${esc(gitProviderInfo(provider).icon || "")}</span></span>`;
}

function gitDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  try {
    return date.toLocaleDateString(state.lang, { day: "2-digit", month: "short", year: "numeric" });
  } catch (err) {
    return date.toISOString().slice(0, 10);
  }
}

function gitAssetEmoji(name) {
  const lower = String(name || "").toLowerCase();
  const ext = lower.includes(".") ? lower.split(".").pop() : "";
  if (["png", "jpg", "jpeg", "gif", "webp", "svg", "ico"].includes(ext)) return "🖼️";
  if (["mp4", "mkv", "avi", "mov", "webm"].includes(ext)) return "🎬";
  if (["apk", "ipa", "pkg", "exe", "run", "appimage", "deb", "rpm", "msi"].includes(ext)) return "📦";
  if (["zip", "7z", "rar", "gz", "xz", "bz2", "tar"].includes(ext) || lower.endsWith(".tar.gz")) return "🗜️";
  if (["txt", "md", "json", "yml", "yaml", "pdf", "html", "xml"].includes(ext)) return "📄";
  if (["py", "js", "ts", "sh", "c", "cpp", "h", "go", "rs"].includes(ext)) return "📜";
  return "📎";
}

function gitParseInput(text, provider, host) {
  let raw = String(text || "").trim();
  let rawHost = "";
  let rawPath = "";
  if (!raw) return { provider: provider || "github", host: host || gitProviderInfo(provider || "github").host || "github.com", path: "", url: "" };
  if (raw.startsWith("git@")) {
    const idx = raw.indexOf(":");
    rawHost = idx > 0 ? raw.slice(4, idx) : "";
    rawPath = idx > 0 ? raw.slice(idx + 1) : "";
  } else if (raw.includes("://")) {
    try {
      const parsed = new URL(raw);
      rawHost = parsed.host;
      rawPath = parsed.pathname;
    } catch (err) {
      rawPath = raw;
    }
  } else {
    const parts = raw.replace(/^\/+|\/+$/g, "").split("/");
    if (parts.length >= 2 && (parts[0].includes(".") || parts[0].includes(":"))) {
      rawHost = parts[0];
      rawPath = parts.slice(1).join("/");
    } else {
      rawPath = parts.join("/");
    }
  }
  rawPath = rawPath.replace(/^\/+|\/+$/g, "");
  if (rawPath.toLowerCase().endsWith(".git")) rawPath = rawPath.slice(0, -4);
  rawPath = rawPath.replace(/\/{2,}/g, "/");
  let chosenHost = (rawHost || host || "").toLowerCase();
  let chosenProvider = String(provider || "").toLowerCase();
  if (!chosenHost) chosenHost = (gitProviderInfo(chosenProvider || "github").host || "github.com");
  if (!chosenProvider) {
    if (chosenHost.includes("github")) chosenProvider = "github";
    else if (chosenHost.includes("gitlab")) chosenProvider = "gitlab";
    else if (chosenHost === "codeberg.org") chosenProvider = "forgejo";
    else chosenProvider = "gitea";
  }
  return { provider: chosenProvider, host: chosenHost, path: rawPath, url: rawHost ? raw : "" };
}

function gitDetectProvider(host) {
  const value = String(host || "").toLowerCase().split("/")[0];
  if (!value) return "";
  if (value === "github.com" || value.endsWith(".github.com") || value.includes("github")) return "github";
  if (value === "gitlab.com" || value.includes("gitlab")) return "gitlab";
  if (value === "gitea.com" || value.includes("gitea")) return "gitea";
  if (value === "codeberg.org" || value === "forgejo.org" || value.includes("forgejo") || value.includes("codeberg")) return "forgejo";
  return "";
}

/* ------------------------------------------------------- menus (sous-menus) */

function gitCloseSubmenus() {
  document.querySelectorAll(".ftp-menu.git-submenu").forEach((node) => node.remove());
}

function gitOpenSubmenu(anchor, children) {
  gitCloseSubmenus();
  const sub = gitBuildMenu(children, true);
  document.body.appendChild(sub);
  const rect = sub.getBoundingClientRect();
  const anchorRect = anchor.getBoundingClientRect();
  const pad = 8;
  let left = anchorRect.right + 4;
  if (left + rect.width > window.innerWidth - pad) left = Math.max(pad, anchorRect.left - rect.width - 4);
  let top = anchorRect.top;
  if (top + rect.height > window.innerHeight - pad) top = Math.max(pad, window.innerHeight - rect.height - pad);
  sub.style.left = left + "px";
  sub.style.top = top + "px";
  requestAnimationFrame(() => sub.classList.add("open"));
  return sub;
}

function gitBuildMenu(items, isSub) {
  const menu = document.createElement("div");
  menu.className = "ftp-menu git-menu" + (isSub ? " git-submenu" : "");
  menu.setAttribute("role", "menu");
  for (const item of items) {
    if (!item || item.sep) {
      const sep = document.createElement("div");
      sep.className = "ftp-menu-sep";
      menu.appendChild(sep);
      continue;
    }
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ftp-menu-item" + (item.danger ? " danger" : "") + (item.children ? " has-sub" : "");
    button.disabled = !!item.disabled;
    button.setAttribute("role", "menuitem");
    button.innerHTML = `<span class="ftp-menu-icon">${item.icon || ""}</span>` +
      `<span class="ftp-menu-label">${esc(item.label)}</span>` +
      (item.hint ? `<small>${esc(item.hint)}</small>` : "") +
      (item.children ? `<span class="git-menu-arrow">▸</span>` : "");
    if (item.children) {
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        const already = button.dataset.subOpen === "1";
        gitCloseSubmenus();
        button.dataset.subOpen = "";
        if (already) return;
        button.dataset.subOpen = "1";
        gitOpenSubmenu(button, item.children);
      });
      button.addEventListener("mouseenter", () => gitOpenSubmenu(button, item.children));
    } else {
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        ftpCloseMenu();
        gitCloseSubmenus();
        if (item.run) item.run();
      });
      button.addEventListener("mouseenter", () => { if (!isSub) gitCloseSubmenus(); });
    }
    menu.appendChild(button);
  }
  return menu;
}

function gitOpenMenu(items, x, y) {
  ftpCloseMenu();
  gitCloseSubmenus();
  const menu = gitBuildMenu(items, false);
  document.body.appendChild(menu);
  const rect = menu.getBoundingClientRect();
  const pad = 8;
  const left = Math.min(Math.max(pad, x), Math.max(pad, window.innerWidth - rect.width - pad));
  const top = Math.min(Math.max(pad, y), Math.max(pad, window.innerHeight - rect.height - pad));
  menu.style.left = left + "px";
  menu.style.top = top + "px";
  menu.style.transformOrigin = `${Math.max(0, x - left)}px ${Math.max(0, y - top)}px`;
  requestAnimationFrame(() => menu.classList.add("open"));
  setTimeout(() => document.addEventListener("pointerdown", ftpMenuOutside, true), 0);
  const first = menu.querySelector("button:not(:disabled)");
  if (first) first.focus({ preventScroll: true });
  return menu;
}

/* ------------------------------------------------------------ modale Git */

function gitModal(title, icon, bodyHtml, footHtml, wide) {
  ftpCloseMenu();
  gitCloseSubmenus();
  ftpCloseDialog();
  const overlay = document.createElement("div");
  overlay.className = "ftp-overlay git-overlay";
  overlay.innerHTML = `<div class="ftp-modal${wide ? " wide" : ""} git-modal" role="dialog" aria-modal="true">` +
    `<div class="ftp-modal-head"><span class="ftp-modal-icon">${icon || ""}</span>` +
    `<h2 class="git-modal-title">${esc(title || "")}</h2>` +
    `<button type="button" class="ftp-icon-btn" data-git-close title="${esc(t("common.close"))}">✕</button></div>` +
    `<div class="ftp-modal-body git-modal-body">${bodyHtml || ""}</div>` +
    `<div class="ftp-modal-foot git-modal-foot">${footHtml || ""}</div></div>`;
  document.body.appendChild(overlay);
  requestAnimationFrame(() => overlay.classList.add("open"));
  overlay.addEventListener("mousedown", (event) => { if (event.target === overlay) overlay.remove(); });
  overlay.querySelectorAll("[data-git-close]").forEach((button) => button.addEventListener("click", () => overlay.remove()));
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.stopPropagation(); overlay.remove(); }
    if (event.key === "Enter" && event.target && event.target.tagName === "INPUT" && event.target.type !== "checkbox") {
      event.preventDefault();
      const ok = overlay.querySelector("[data-git-ok]");
      if (ok && !ok.disabled) ok.click();
    }
  });
  return {
    overlay,
    body: overlay.querySelector(".git-modal-body"),
    foot: overlay.querySelector(".git-modal-foot"),
    title: overlay.querySelector(".git-modal-title"),
    close: () => overlay.remove(),
  };
}

function gitField(label, control, hint) {
  return `<label class="git-field"><span>${esc(label)}</span>${control}${hint ? `<small class="git-hint">${esc(hint)}</small>` : ""}</label>`;
}

function gitIconPickerHtml(icons, current) {
  const choices = icons.concat(icons.includes(current) ? [] : [current || "📦"]);
  return `<div class="ftp-custom-row"><span class="ftp-custom-label">${esc(t("ftp.site.icon"))}</span>` +
    `<div class="git-icon-picker">` +
    choices.map((item) => `<button type="button" class="ftp-icon-choice${item === current ? " active" : ""}" data-git-icon="${esc(item)}">${esc(item)}</button>`).join("") +
    `</div><input type="text" class="ftp-icon-input" data-git-icon-input maxlength="8" value="${esc(current || "📦")}" title="${esc(t("ftp.site.icon.custom"))}"></div>`;
}

function gitColorPickerHtml(current) {
  return `<div class="ftp-custom-row"><span class="ftp-custom-label">${esc(t("ftp.site.color"))}</span>` +
    `<div class="ftp-color-picker">` +
    GIT_COLORS.map((code) => `<button type="button" class="ftp-color-choice${(current || "") === code ? " active" : ""}" data-git-color="${esc(code)}"` +
      (code ? ` style="background:${esc(code)};border-color:${esc(code)}"` : "") +
      ` title="${esc(code || t("ftp.site.color.default"))}">${code ? "" : "A"}</button>`).join("") +
    `</div></div>`;
}

function gitBindPickers(root, onChange) {
  let icon = root.dataset.icon || "";
  let color = root.dataset.color || "";
  const input = root.querySelector("[data-git-icon-input]");
  root.querySelectorAll("[data-git-icon]").forEach((button) => {
    button.addEventListener("click", () => {
      icon = button.dataset.gitIcon;
      root.querySelectorAll("[data-git-icon]").forEach((other) => other.classList.toggle("active", other === button));
      if (input) input.value = icon;
      onChange(icon, color);
    });
  });
  if (input) {
    input.addEventListener("input", () => {
      icon = input.value.trim() || "📦";
      root.querySelectorAll("[data-git-icon]").forEach((other) => other.classList.toggle("active", other.dataset.gitIcon === icon));
      onChange(icon, color);
    });
  }
  root.querySelectorAll("[data-git-color]").forEach((button) => {
    button.addEventListener("click", () => {
      color = button.dataset.gitColor || "";
      root.querySelectorAll("[data-git-color]").forEach((other) => other.classList.toggle("active", other === button));
      onChange(icon, color);
    });
  });
  return () => ({ icon, color });
}

/* --------------------------------------------------------------- données */

async function loadGit() {
  try {
    const data = await api("/api/git/repos");
    state.git.repos = data.repos || [];
    state.git.categories = data.categories || [];
    state.git.tokens = data.tokens || [];
    state.git.providers = data.providers || {};
    state.git.summary = data.summary || {};
    state.git.loaded = true;
  } catch (err) {
    state.git.loaded = true;
    toast(err.message);
  }
  return state.git;
}

function gitRepoById(id) {
  return (state.git.repos || []).find((repo) => String(repo.id) === String(id)) || null;
}

function gitCategoryName(categoryId) {
  const cat = gitCategoryById(categoryId);
  return cat ? cat.name : t("git.repo.category.none");
}

function gitFilteredRepos() {
  const query = String(state.git.filter || "").trim().toLowerCase();
  const providerFilter = state.git.provider || "all";
  const categoryFilter = state.git.category || "all";
  const allowed = categoryFilter !== "all" && categoryFilter !== "favorites" && categoryFilter !== "none"
    ? gitDescendants(categoryFilter) : null;
  return (state.git.repos || []).filter((repo) => {
    if (providerFilter !== "all" && repo.provider !== providerFilter) return false;
    if (categoryFilter === "favorites" && !repo.pinned) return false;
    if (categoryFilter === "none" && repo.category) return false;
    if (allowed && !allowed.has(String(repo.category || ""))) return false;
    if (!query) return true;
    const cat = gitCategoryById(repo.category);
    return [repo.name, repo.path, repo.description, repo.latest_tag, gitProviderInfo(repo.provider).label, cat ? gitCategoryLabel(cat) : ""]
      .some((value) => String(value || "").toLowerCase().includes(query));
  });
}

/* ------------------------------------------------------------ rendu principal */

function renderGitPanel() {
  const panel = document.getElementById("panel");
  if (!panel) return;
  ftpBindKeys();
  if (!state.git.loaded) {
    panel.innerHTML = `<h1>${esc(t("nav.git"))}</h1><p class="sub">${esc(t("git.sub"))}</p>` +
      `<div class="card ftp-empty"><div class="ftp-spinner"></div><p class="sub">${esc(t("common.loading"))}</p></div>`;
    loadGit().then(() => { if (state.section === "git") renderGitPanel(); });
    return;
  }
  if (state.git.detail && gitRepoById(state.git.detail)) {
    renderGitDetail();
    return;
  }
  state.git.detail = null;
  state.git.readmeOpen = false;
  renderGitMain();
}

function gitSideHtml() {
  const repos = state.git.repos || [];
  const total = repos.length;
  const favorites = repos.filter((repo) => repo.pinned).length;
  const uncategorized = repos.filter((repo) => !repo.category).length;
  const rows = gitCategoryTree();
  const counts = {};
  for (const row of rows) {
    counts[String(row.cat.id)] = repos.filter((repo) => gitDescendants(row.cat.id).has(String(repo.category || ""))).length;
  }
  const selected = state.git.category || "all";
  let html = `<div class="git-side-head"><span class="ftp-custom-label">${esc(t("git.filter.categories"))}</span>` +
    `<button type="button" class="ftp-icon-btn git-side-add" data-git-cat-add title="${esc(t("git.category.new"))}">＋</button></div>` +
    `<div class="git-side-list">` +
    `<div class="git-side-item${selected === "all" ? " active" : ""}" data-git-cat="all" role="button" tabindex="0"><span class="git-side-icon">📚</span><span class="git-side-name">${esc(t("git.filter.all"))}</span><span class="git-side-count">${total}</span></div>` +
    `<div class="git-side-item${selected === "favorites" ? " active" : ""}" data-git-cat="favorites" role="button" tabindex="0"><span class="git-side-icon">⭐</span><span class="git-side-name">${esc(t("git.filter.favorites"))}</span><span class="git-side-count">${favorites}</span></div>` +
    `<div class="git-side-item${selected === "none" ? " active" : ""}" data-git-cat="none" role="button" tabindex="0"><span class="git-side-icon">🗃️</span><span class="git-side-name">${esc(t("git.filter.uncategorized"))}</span><span class="git-side-count">${uncategorized}</span></div>`;
  if (rows.length) {
    html += `<div class="git-side-sep"></div>`;
    html += rows.map((row) => {
      const cat = row.cat;
      const color = cat.color || "";
      const style = (color ? `--cat-color:${esc(color)};` : "") + `padding-inline-start:${10 + row.depth * 14}px`;
      return `<div class="git-side-item git-side-cat${String(selected) === String(cat.id) ? " active" : ""}" data-git-cat="${esc(cat.id)}" role="button" tabindex="0" style="${style}" title="${esc(row.path.join(" / "))}">` +
        `<span class="git-side-icon">${esc(cat.icon || "🗂️")}</span><span class="git-side-name">${esc(cat.name)}</span>` +
        `<span class="git-side-count">${counts[String(cat.id)] || 0}</span>` +
        `<button type="button" class="git-side-more" data-cat-menu="${esc(cat.id)}" title="${esc(t("ftp.site.more"))}">⋯</button></div>`;
    }).join("");
  } else {
    html += `<div class="git-side-sep"></div><p class="git-side-empty sub">${esc(t("git.category.empty"))}</p>`;
  }
  html += `</div>`;
  return html;
}

function gitViewsHtml(repos, view) {
  const releaseLine = (repo) => {
    if (!repo.fetched_at) return `<span class="git-release-none">${esc(t("git.repo.not_fetched"))}</span>`;
    if (!repo.latest_tag) return `<span class="git-release-none">${esc(t("git.repo.no_release"))}</span>`;
    return `<span class="git-tag-pill">🏷️ ${esc(repo.latest_tag)}</span>` +
      (repo.latest_published ? `<span class="git-release-date">${esc(gitDate(repo.latest_published))}</span>` : "");
  };
  if (view === "table") {
    const body = repos.map((repo) => {
      const assets = repo.releases && repo.releases[0] ? (repo.releases[0].assets || []).length : 0;
      return `<tr data-repo="${esc(repo.id)}">` +
        `<td class="git-cell-repo"><div class="git-table-repo">${gitRepoIconHtml(repo, "small")}` +
        `<div class="git-table-text"><strong class="git-name-link" data-detail title="${esc(t("git.repo.detail"))}">${esc(repo.name)}</strong><small>${esc(repo.path)}</small></div></div></td>` +
        `<td>${gitProviderBadge(repo.provider)}</td>` +
        `<td>${gitCategoryChip(repo) || `<span class="git-muted">${esc(t("git.repo.category.none"))}</span>`}</td>` +
        `<td>${releaseLine(repo)}</td>` +
        `<td>${Number(repo.release_count || 0) ? esc(t("git.repo.assets", { count: assets })) : "—"}</td>` +
        `<td><div class="inline git-row-actions">` +
        `<button type="button" class="btn small primary" data-releases>${esc(t("git.repo.releases"))}</button>` +
        `<button type="button" class="ftp-icon-btn" data-refresh title="${esc(t("ftp.refresh"))}">⟳</button>` +
        `<button type="button" class="ftp-icon-btn" data-edit title="${esc(t("ftp.site.edit"))}">✏️</button>` +
        `<button type="button" class="ftp-icon-btn" data-repo-menu title="${esc(t("ftp.site.more"))}">⋯</button>` +
        `</div></td></tr>`;
    }).join("");
    return `<div class="card table-card git-table-card"><table class="dl-table git-table"><thead><tr>` +
      `<th>${esc(t("git.col.repo"))}</th><th>${esc(t("git.col.server"))}</th><th>${esc(t("git.col.category"))}</th>` +
      `<th>${esc(t("git.col.release"))}</th><th>${esc(t("git.col.assets"))}</th><th>${esc(t("git.col.actions"))}</th>` +
      `</tr></thead><tbody>${body}</tbody></table></div>`;
  }
  if (view === "list") {
    return `<div class="git-repos list">` + repos.map((repo) => (
      `<div class="ftp-site-row git-row" data-repo="${esc(repo.id)}" tabindex="0">` +
      `${gitRepoIconHtml(repo, "small")}` +
      `<div class="ftp-row-main"><strong><span class="git-name-link" data-detail title="${esc(t("git.repo.detail"))}">${esc(repo.name)}</span> <span class="git-row-path">${esc(repo.path)}</span></strong>` +
      `<small>${esc(repo.description || repo.path)}</small></div>` +
      `<div class="ftp-row-tags">${gitProviderBadge(repo.provider)}${gitCategoryChip(repo)}${repo.latest_tag ? `<span class="chip ftp-tag">🏷️ ${esc(repo.latest_tag)}</span>` : ""}${repo.has_token ? `<span class="chip ftp-tag tls">🔑</span>` : ""}</div>` +
      `<div class="ftp-row-actions">` +
      `<button type="button" class="btn small primary" data-releases>${esc(t("git.repo.releases"))}</button>` +
      `<button type="button" class="ftp-icon-btn" data-refresh title="${esc(t("ftp.refresh"))}">⟳</button>` +
      `<button type="button" class="ftp-icon-btn" data-edit title="${esc(t("ftp.site.edit"))}">✏️</button>` +
      `<button type="button" class="ftp-icon-btn" data-repo-menu title="${esc(t("ftp.site.more"))}">⋯</button>` +
      `</div></div>`
    )).join("") + `</div>`;
  }
  return `<div class="git-repos tiles">` + repos.map((repo) => (
    `<article class="ftp-site-card git-card" data-repo="${esc(repo.id)}" tabindex="0">` +
    `<button type="button" class="git-pin-btn${repo.pinned ? " active" : ""}" data-pin title="${esc(repo.pinned ? t("git.repo.unpin") : t("git.repo.pin"))}">${repo.pinned ? "★" : "☆"}</button>` +
    `<button type="button" class="ftp-icon-btn ftp-site-more" data-repo-menu title="${esc(t("ftp.site.more"))}">⋯</button>` +
    `<div class="ftp-card-top">${gitRepoIconHtml(repo)}` +
    `<div class="ftp-card-title"><strong class="git-name-link" data-detail title="${esc(t("git.repo.detail"))}">${esc(repo.name)}</strong>` +
    `<small title="${esc(repo.path)}">${esc(repo.path)}</small></div></div>` +
    `<div class="git-card-desc">${esc(repo.description || "")}</div>` +
    `<div class="ftp-card-tags">${gitProviderBadge(repo.provider)}${gitCategoryChip(repo)}${repo.has_token ? `<span class="chip ftp-tag tls">🔑 ${esc(t("git.token.badge"))}</span>` : ""}${repo.language ? `<span class="chip ftp-tag">${esc(repo.language)}</span>` : ""}` +
    (repo.stars ? `<span class="chip ftp-tag">⭐ ${esc(repo.stars)}</span>` : "") + `</div>` +
    `<div class="git-card-release">${releaseLine(repo)}` +
    (repo.release_count ? `<span class="git-release-count">🏷️ ${esc(t("git.repo.release_count", { count: Number(repo.release_count) }))}</span>` : "") + `</div>` +
    (repo.fetch_error ? `<div class="git-card-error" title="${esc(repo.fetch_error)}">⚠️ ${esc(repo.fetch_error)}</div>` : "") +
    `<div class="ftp-card-actions">` +
    `<button type="button" class="btn primary" data-releases>🚀 ${esc(t("git.repo.releases"))}</button>` +
    `<button type="button" class="btn" data-refresh title="${esc(t("ftp.refresh"))}">⟳</button>` +
    `<button type="button" class="btn" data-edit title="${esc(t("ftp.site.edit"))}">✏️</button>` +
    `</div></article>`
  )).join("") + `</div>`;
}

function renderGitMain() {
  const panel = document.getElementById("panel");
  if (!panel) return;
  ftpCloseMenu();
  gitCloseSubmenus();
  const view = ["tiles", "list", "table"].includes(state.git.viewMode) ? state.git.viewMode : "tiles";
  const repos = gitFilteredRepos();
  const all = state.git.repos || [];
  const providerCounts = {};
  for (const repo of all) providerCounts[repo.provider] = (providerCounts[repo.provider] || 0) + 1;
  const provider = state.git.provider || "all";
  const providerChips = `<button type="button" class="git-chip-btn${provider === "all" ? " active" : ""}" data-git-provider="all">${esc(t("git.filter.all"))} <small>${all.length}</small></button>` +
    GIT_PROVIDER_ORDER.filter((key) => providerCounts[key] || key === provider).map((key) => {
      const info = gitProviderInfo(key);
      return `<button type="button" class="git-chip-btn${provider === key ? " active" : ""}" data-git-provider="${esc(key)}">${esc(info.icon || "")} ${esc(info.label)} <small>${providerCounts[key] || 0}</small></button>`;
    }).join("");

  panel.innerHTML =
    `<div class="ftp-top"><div><h1>${esc(t("nav.git"))}</h1><p class="sub">${esc(t("git.sub"))}</p></div>` +
    `<div class="ftp-top-actions">` +
    `<div class="ftp-search"><span class="ftp-search-icon">🔍</span>` +
    `<input type="search" id="git-search" placeholder="${esc(t("git.search"))}" value="${esc(state.git.filter || "")}"></div>` +
    `<div class="ftp-seg" role="group">` +
    `<button type="button" data-git-view="tiles" class="${view === "tiles" ? "active" : ""}" title="${esc(t("ftp.view.tiles"))}">▦<span>${esc(t("ftp.view.tiles"))}</span></button>` +
    `<button type="button" data-git-view="list" class="${view === "list" ? "active" : ""}" title="${esc(t("ftp.view.list"))}">☰<span>${esc(t("ftp.view.list"))}</span></button>` +
    `<button type="button" data-git-view="table" class="${view === "table" ? "active" : ""}" title="${esc(t("git.view.table"))}">▤<span>${esc(t("git.view.table"))}</span></button>` +
    `</div>` +
    `<button type="button" id="git-repo-new" class="btn primary">＋ ${esc(t("git.repo.new"))}</button>` +
    `</div></div>` +
    `<div class="git-toolbar">` +
    `<button type="button" class="btn small" id="git-cats-manage">🗂️ ${esc(t("git.categories.manage"))}</button>` +
    `<button type="button" class="btn small" id="git-tokens-manage">🔑 ${esc(t("git.tokens.manage"))}` +
    ((state.git.tokens || []).length ? ` <span class="chip git-mini-chip">${(state.git.tokens || []).length}</span>` : "") + `</button>` +
    `<button type="button" class="btn small" id="git-refresh-all">⟳ ${esc(t("git.repo.refresh_all"))}</button>` +
    `<span class="chip">${esc(t("git.count", { count: repos.length }))}</span>` +
    `</div>` +
    `<div class="git-layout">` +
    `<aside class="card git-side">${gitSideHtml()}</aside>` +
    `<section class="git-main"><div class="git-provider-bar">${providerChips}</div>` +
    `<div id="git-view" class="${view === "table" ? "" : "git-view"}">${gitViewsHtml(repos, view)}</div></section>` +
    `</div>`;

  const viewEl = document.getElementById("git-view");
  if (!all.length) {
    viewEl.className = "";
    viewEl.innerHTML = `<div class="card ftp-empty git-empty">` +
      `<div class="ftp-empty-art">⑂</div><h2>${esc(t("git.empty.title"))}</h2>` +
      `<p class="sub">${esc(t("git.empty.sub"))}</p>` +
      `<button type="button" class="btn primary" id="git-empty-new">＋ ${esc(t("git.repo.new"))}</button></div>`;
    document.getElementById("git-empty-new").addEventListener("click", () => gitRepoDialog(null));
  } else if (!repos.length) {
    viewEl.className = "";
    viewEl.innerHTML = `<div class="card ftp-empty"><div class="ftp-empty-art">🔍</div>` +
      `<p class="sub">${esc(t("git.filter.empty"))}</p></div>`;
  } else if (view === "table") {
    viewEl.className = "git-table-wrap";
  }

  panel.querySelectorAll("button[data-git-view]").forEach((button) => {
    button.addEventListener("click", () => {
      state.git.viewMode = button.dataset.gitView;
      try { localStorage.setItem(GIT_VIEW_KEY, state.git.viewMode); } catch (err) { /* ignore */ }
      renderGitMain();
    });
  });
  const search = document.getElementById("git-search");
  if (search) {
    search.addEventListener("input", () => {
      state.git.filter = search.value;
      const caret = search.selectionStart;
      renderGitMain();
      const again = document.getElementById("git-search");
      if (again) { again.focus(); try { again.setSelectionRange(caret, caret); } catch (err) { /* ignore */ } }
    });
  }
  document.getElementById("git-repo-new").addEventListener("click", () => gitRepoDialog(null));
  document.getElementById("git-cats-manage").addEventListener("click", () => gitCategoriesDialog());
  document.getElementById("git-tokens-manage").addEventListener("click", () => gitTokensDialog());
  document.getElementById("git-refresh-all").addEventListener("click", () => gitRefreshAll());

  panel.querySelectorAll("[data-git-provider]").forEach((button) => {
    button.addEventListener("click", () => {
      state.git.provider = button.dataset.gitProvider;
      renderGitMain();
    });
  });
  panel.querySelectorAll("aside.git-side [data-git-cat]").forEach((row) => {
    row.addEventListener("click", (event) => {
      const more = event.target.closest("[data-cat-menu]");
      if (more) {
        event.stopPropagation();
        const cat = gitCategoryById(more.dataset.catMenu);
        const rect = more.getBoundingClientRect();
        if (cat) gitCategoryMenu(cat, rect.left, rect.bottom + 4);
        return;
      }
      state.git.category = row.dataset.gitCat || "all";
      renderGitMain();
    });
    row.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        state.git.category = row.dataset.gitCat || "all";
        renderGitMain();
      }
    });
    row.addEventListener("contextmenu", (event) => {
      const cat = gitCategoryById(row.dataset.gitCat);
      if (!cat) return;
      event.preventDefault();
      gitCategoryMenu(cat, event.clientX, event.clientY);
    });
  });
  const addCat = panel.querySelector("[data-git-cat-add]");
  if (addCat) addCat.addEventListener("click", () => gitCategoryDialog(null));

  if (all.length && repos.length) {
    const repoFromEvent = (event) => {
      const holder = event.target.closest("[data-repo]");
      return holder ? gitRepoById(holder.dataset.repo) : null;
    };
    viewEl.addEventListener("click", (event) => {
      const repo = repoFromEvent(event);
      if (!repo) return;
      if (event.target.closest("[data-detail]")) { gitOpenDetail(repo.id); return; }
      if (event.target.closest("[data-releases]")) { gitOpenReleases(repo.id); return; }
      if (event.target.closest("[data-edit]")) { gitRepoDialog(repo); return; }
      if (event.target.closest("[data-refresh]")) { gitRefreshRepo(repo, event.target.closest("[data-refresh]")); return; }
      if (event.target.closest("[data-pin]")) { gitTogglePin(repo); return; }
      const more = event.target.closest("[data-repo-menu]");
      if (more) {
        const rect = more.getBoundingClientRect();
        gitRepoMenu(repo, rect.right, rect.bottom + 4);
      }
    });
    viewEl.addEventListener("dblclick", (event) => {
      if (event.target.closest("button")) return;
      const repo = repoFromEvent(event);
      if (repo) gitOpenDetail(repo.id);
    });
    viewEl.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" || event.target.closest("button")) return;
      const repo = repoFromEvent(event);
      if (repo) gitOpenDetail(repo.id);
    });
    viewEl.addEventListener("contextmenu", (event) => {
      const repo = repoFromEvent(event);
      if (!repo) return;
      event.preventDefault();
      gitRepoMenu(repo, event.clientX, event.clientY);
    });
  }
}

/* --------------------------------------------------------- actions dépôts */

async function gitReloadAndRender() {
  await loadGit();
  if (state.section === "git") renderGitPanel();
}

async function gitRefreshRepo(repo, button) {
  if (button) { button.disabled = true; button.classList.add("git-spin"); }
  try {
    await api("/api/git/repos", { method: "POST", body: { action: "refresh", id: repo.id } });
    toast(t("git.repo.refreshed", { name: repo.name }));
    return await gitReloadAndRender();
  } catch (err) {
    toast(t("git.release.download_fail", { error: err.message }));
    await gitReloadAndRender();
    return null;
  } finally {
    if (button) { button.disabled = false; button.classList.remove("git-spin"); }
  }
}

async function gitRefreshAll() {
  toast(t("git.repo.refreshing"));
  try {
    const data = await api("/api/git/repos", { method: "POST", body: { action: "refresh_all" } });
    const errors = data.errors || [];
    if (errors.length) toast(t("git.repo.refresh_all.errors", { ok: data.ok || 0, count: errors.length }));
    else toast(t("git.repo.refresh_all.done", { ok: data.ok || 0 }));
  } catch (err) {
    toast(err.message);
  }
  await gitReloadAndRender();
}

async function gitTogglePin(repo) {
  try {
    await api("/api/git/repos", { method: "POST", body: { action: "pin", id: repo.id, pinned: !repo.pinned } });
    toast(repo.pinned ? t("git.repo.unpinned.done") : t("git.repo.pinned.done"));
    await gitReloadAndRender();
  } catch (err) { toast(err.message); }
}

async function gitMoveRepo(repo, categoryId) {
  try {
    await api("/api/git/repos", { method: "POST", body: { action: "move", id: repo.id, category: categoryId || "" } });
    toast(categoryId ? t("git.repo.moved", { category: gitCategoryName(categoryId) }) : t("git.repo.moved.none"));
    await gitReloadAndRender();
  } catch (err) { toast(err.message); }
}

async function gitDuplicateRepo(repo) {
  try {
    await api("/api/git/repos", { method: "POST", body: { action: "duplicate", id: repo.id } });
    toast(t("git.repo.duplicated"));
    await gitReloadAndRender();
  } catch (err) { toast(err.message); }
}

function gitDeleteRepo(repo) {
  ftpConfirm(
    t("git.repo.delete.title"),
    `<p>${esc(t("git.repo.delete.body", { name: repo.name }))}</p>`,
    t("git.repo.delete"),
    async () => {
      try {
        await api("/api/git/repos", { method: "POST", body: { action: "delete", id: repo.id } });
        toast(t("git.repo.deleted", { name: repo.name }));
        if (String(state.git.detail || "") === String(repo.id)) state.git.detail = null;
        await gitReloadAndRender();
      } catch (err) { toast(err.message); }
    }
  );
}

async function gitCopy(text) {
  const value = String(text || "");
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(value);
    else throw new Error("clipboard");
  } catch (err) {
    const area = document.createElement("textarea");
    area.value = value;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try { document.execCommand("copy"); } catch (e) { /* ignore */ }
    area.remove();
  }
  toast(t("ftp.site.copied", { text: value }));
}

function gitRepoMenu(repo, x, y) {
  const categoryItems = [{ icon: "🗃️", label: t("git.repo.category.none"), run: () => gitMoveRepo(repo, "") }]
    .concat(gitCategoryTree().map((row) => ({
      icon: row.cat.icon || "🗂️",
      label: row.path.join(" / "),
      run: () => gitMoveRepo(repo, row.cat.id),
    })));
  gitOpenMenu([
    { icon: "ℹ️", label: t("git.repo.detail"), run: () => gitOpenDetail(repo.id) },
    { icon: "🚀", label: t("git.repo.releases"), run: () => gitOpenReleases(repo.id) },
    { icon: "⟳", label: t("ftp.refresh"), run: () => gitRefreshRepo(repo) },
    { icon: "🌐", label: t("git.repo.open"), disabled: !repo.url, run: () => window.open(repo.url, "_blank", "noopener") },
    { icon: "📋", label: t("git.repo.copy_url"), run: () => gitCopy(repo.url) },
    { icon: "⑂", label: t("git.repo.copy_clone"), run: () => gitCopy(`git clone ${repo.clone_url}`) },
    { sep: true },
    { icon: repo.pinned ? "☆" : "⭐", label: repo.pinned ? t("git.repo.unpin") : t("git.repo.pin"), run: () => gitTogglePin(repo) },
    { icon: "🗂️", label: t("git.repo.move"), children: categoryItems },
    { icon: "✏️", label: t("ftp.site.edit"), run: () => gitRepoDialog(repo) },
    { icon: "⧉", label: t("ftp.site.duplicate"), run: () => gitDuplicateRepo(repo) },
    { sep: true },
    { icon: "🗑️", label: t("git.repo.delete"), danger: true, run: () => gitDeleteRepo(repo) },
  ], x, y);
}

/* ------------------------------------------------------- formulaire dépôt */

function gitCategoryOptionsHtml(selected, excludeId) {
  const excluded = excludeId ? gitDescendants(excludeId) : new Set();
  let html = `<option value="">${esc(t("git.repo.category.none"))}</option>`;
  for (const row of gitCategoryTree()) {
    if (excluded.has(String(row.cat.id))) continue;
    const prefix = row.depth ? "— ".repeat(row.depth) : "";
    html += `<option value="${esc(row.cat.id)}"${String(selected || "") === String(row.cat.id) ? " selected" : ""}>${esc(prefix + row.cat.icon + " " + row.cat.name)}</option>`;
  }
  return html;
}

function gitRepoDialog(repo) {
  const editing = repo ? Object.assign({}, repo) : {
    id: "", name: "", url: "", provider: "github", host: "", description: "",
    icon: "📦", color: "", category: "", pinned: false,
  };
  const modal = gitModal(
    repo ? t("git.repo.edit") : t("git.repo.new"),
    repo ? "✏️" : "＋",
    `<div class="git-repo-preview" data-preview></div>` +
    `<div class="git-form-grid">` +
    gitField(t("git.repo.url"), `<input type="text" id="git-repo-url" data-autofocus placeholder="https://github.com/owner/repo" value="${esc(editing.url || "")}">`, t("git.repo.url.sub")) +
    gitField(t("git.repo.provider"), `<select id="git-repo-provider">${GIT_PROVIDER_ORDER.map((key) => `<option value="${key}"${editing.provider === key ? " selected" : ""}>${esc(gitProviderInfo(key).label)}</option>`).join("")}</select>`) +
    gitField(t("git.repo.host"), `<input type="text" id="git-repo-host" placeholder="${esc(gitProviderInfo(editing.provider).host || "")}" value="${esc(editing.host || "")}">`, t("git.repo.host.sub")) +
    gitField(t("git.repo.name"), `<input type="text" id="git-repo-name" value="${esc(editing.name || "")}">`) +
    gitField(t("git.repo.category"), `<select id="git-repo-category">${gitCategoryOptionsHtml(editing.category)}</select>`) +
    `</div>` +
    `<div data-git-pickers class="git-picker-box">${gitIconPickerHtml(GIT_ICONS, editing.icon || "📦")}${gitColorPickerHtml(editing.color || "")}</div>` +
    gitField(t("git.repo.description"), `<textarea id="git-repo-desc" rows="2" placeholder="${esc(t("git.repo.description.sub"))}">${esc(editing.description || "")}</textarea>`) +
    `<label class="ftp-toggle git-pin-toggle"><input type="checkbox" id="git-repo-pinned"${editing.pinned ? " checked" : ""}><span>⭐ ${esc(t("git.filter.favorites"))}</span></label>`,
    `<button type="button" class="btn" data-git-close>${esc(t("common.cancel"))}</button>` +
    `<button type="button" class="btn primary" data-git-ok>${esc(t("common.save"))}</button>`,
    true
  );
  modal.overlay.querySelectorAll("[data-git-close]").forEach((button) => button.addEventListener("click", () => modal.close()));
  const urlInput = modal.body.querySelector("#git-repo-url");
  const providerSelect = modal.body.querySelector("#git-repo-provider");
  const hostInput = modal.body.querySelector("#git-repo-host");
  const nameInput = modal.body.querySelector("#git-repo-name");
  const categorySelect = modal.body.querySelector("#git-repo-category");
  const descInput = modal.body.querySelector("#git-repo-desc");
  const pinnedInput = modal.body.querySelector("#git-repo-pinned");
  const preview = modal.body.querySelector("[data-preview]");
  const pickerBox = modal.body.querySelector("[data-git-pickers]");
  pickerBox.dataset.icon = editing.icon || "📦";
  pickerBox.dataset.color = editing.color || "";
  const getPickers = gitBindPickers(pickerBox, () => drawPreview());
  let hostTouched = !!(editing.host && editing.host !== (gitProviderInfo(editing.provider).host || ""));

  function parsed() {
    return gitParseInput(urlInput.value, providerSelect.value, hostTouched ? hostInput.value : "");
  }
  function drawPreview() {
    const info = parsed();
    const picks = getPickers();
    const name = nameInput.value.trim() || info.path.split("/").pop() || t("git.repo.new");
    const cat = gitCategoryById(categorySelect.value);
    preview.innerHTML = `<span class="git-icon-wrap"><span class="git-repo-icon${picks.color ? " custom" : ""}" style="${picks.color ? `--repo-color:${picks.color}` : ""}">${esc(picks.icon)}</span>` +
      `<span class="git-badge p-${esc(info.provider)}">${esc(gitProviderInfo(info.provider).icon || "")}</span></span>` +
      `<div><strong>${esc(name)}</strong><small>${esc(gitProviderInfo(info.provider).label)} · ${esc(info.host || "—")}/${esc(info.path || "…")}</small>` +
      (cat ? `<small>${esc(cat.icon + " " + cat.name)}</small>` : "") + `</div>`;
  }
  function syncFromUrl() {
    const rawInfo = gitParseInput(urlInput.value, "", hostTouched ? hostInput.value : "");
    const detected = gitDetectProvider(rawInfo.host);
    if (detected && providerSelect.value !== detected) {
      providerSelect.value = detected;
      if (!hostTouched) hostInput.value = "";
    }
    hostInput.placeholder = gitProviderInfo(providerSelect.value).host || "";
    drawPreview();
  }
  urlInput.addEventListener("input", syncFromUrl);
  providerSelect.addEventListener("change", () => {
    hostInput.placeholder = gitProviderInfo(providerSelect.value).host || "";
    if (!hostTouched) hostInput.value = "";
    drawPreview();
  });
  hostInput.addEventListener("input", () => { hostTouched = hostInput.value.trim() !== ""; drawPreview(); });
  nameInput.addEventListener("input", drawPreview);
  categorySelect.addEventListener("change", drawPreview);
  drawPreview();

  modal.foot.querySelector("[data-git-ok]").addEventListener("click", async () => {
    const info = parsed();
    if (!info.path || info.path.split("/").filter(Boolean).length < 2) {
      toast(t("git.repo.url.sub"));
      urlInput.focus();
      return;
    }
    const picks = getPickers();
    const payload = {
      action: "save",
      id: editing.id || "",
      url: urlInput.value.trim() || info.path,
      provider: providerSelect.value,
      host: hostTouched ? hostInput.value.trim() : "",
      name: nameInput.value.trim(),
      description: descInput.value.trim(),
      icon: picks.icon || "📦",
      color: picks.color || "",
      category: categorySelect.value || "",
      pinned: pinnedInput.checked,
    };
    try {
      await api("/api/git/repos", { method: "POST", body: payload });
      modal.close();
      toast(t("git.repo.saved"));
      await gitReloadAndRender();
    } catch (err) {
      toast(err.message);
    }
  });
  setTimeout(() => { if (urlInput) urlInput.focus(); if (urlInput && urlInput.select) urlInput.select(); }, 80);
}

/* ------------------------------------------------------------- catégories */

function gitCategoryMenu(cat, x, y) {
  gitOpenMenu([
    { icon: "✏️", label: t("git.category.edit"), run: () => gitCategoryDialog(cat) },
    { icon: "＋", label: t("git.category.sub"), run: () => gitCategoryDialog({ parent: cat.id }) },
    { sep: true },
    { icon: "🗑️", label: t("git.category.delete"), danger: true, run: () => gitDeleteCategory(cat) },
  ], x, y);
}

function gitDeleteCategory(cat) {
  const reopen = !!document.querySelector(".git-categories-modal");
  ftpConfirm(
    t("git.category.delete.title"),
    `<p>${esc(t("git.category.delete.body", { name: cat.name }))}</p>`,
    t("git.category.delete"),
    async () => {
      try {
        await api("/api/git/categories", { method: "POST", body: { action: "delete", id: cat.id } });
        toast(t("git.category.deleted"));
        if (String(state.git.category) === String(cat.id)) state.git.category = "all";
        await loadGit();
        if (state.section === "git") renderGitMain();
        if (reopen) gitCategoriesDialog();
      } catch (err) { toast(err.message); }
    }
  );
}

function gitCategoriesDialog() {
  const modal = gitModal(
    t("git.categories.manage"), "🗂️",
    `<div class="git-cat-manage"></div>`,
    `<button type="button" class="btn" data-git-close>${esc(t("common.close"))}</button>` +
    `<button type="button" class="btn primary" data-cat-new>＋ ${esc(t("git.category.new"))}</button>`,
    true
  );
  modal.overlay.classList.add("git-categories-modal");
  modal.overlay.querySelectorAll("[data-git-close]").forEach((button) => button.addEventListener("click", () => modal.close()));
  const holder = modal.body.querySelector(".git-cat-manage");
  const rows = gitCategoryTree();
  const repos = state.git.repos || [];
  if (!rows.length) {
    holder.innerHTML = `<div class="ftp-empty"><div class="ftp-empty-art">🗂️</div><p class="sub">${esc(t("git.category.empty"))}</p></div>`;
  } else {
    holder.innerHTML = rows.map((row) => {
      const cat = row.cat;
      const count = repos.filter((repo) => gitDescendants(cat.id).has(String(repo.category || ""))).length;
      return `<div class="git-cat-row" data-cat="${esc(cat.id)}" style="--cat-color:${esc(cat.color || "")};padding-inline-start:${12 + row.depth * 18}px">` +
        `<span class="git-cat-ico">${esc(cat.icon || "🗂️")}</span>` +
        `<div class="git-cat-text"><strong>${esc(cat.name)}</strong><small>${esc(row.path.join(" / "))} · ${esc(t("git.count", { count }))}</small></div>` +
        `<div class="inline">` +
        `<button type="button" class="ftp-icon-btn" data-cat-sub title="${esc(t("git.category.sub"))}">＋</button>` +
        `<button type="button" class="ftp-icon-btn" data-cat-edit title="${esc(t("git.category.edit"))}">✏️</button>` +
        `<button type="button" class="ftp-icon-btn" data-cat-del title="${esc(t("git.category.delete"))}">🗑️</button>` +
        `</div></div>`;
    }).join("");
    holder.addEventListener("click", (event) => {
      const row = event.target.closest("[data-cat]");
      if (!row) return;
      const cat = gitCategoryById(row.dataset.cat);
      if (!cat) return;
      if (event.target.closest("[data-cat-edit]")) { modal.close(); gitCategoryDialog(cat); return; }
      if (event.target.closest("[data-cat-sub]")) { modal.close(); gitCategoryDialog({ parent: cat.id }); return; }
      if (event.target.closest("[data-cat-del]")) { gitDeleteCategory(cat); return; }
    });
  }
  modal.foot.querySelector("[data-cat-new]").addEventListener("click", () => { modal.close(); gitCategoryDialog(null); });
}

function gitCategoryDialog(cat) {
  const editing = cat ? Object.assign({}, cat) : { id: "", name: "", icon: "🗂️", color: "", parent: "" };
  const modal = gitModal(
    editing.id ? t("git.category.edit") : (editing.parent ? t("git.category.sub") : t("git.category.new")),
    "🗂️",
    `<div data-preview class="git-repo-preview"></div>` +
    gitField(t("git.category.name"), `<input type="text" id="git-cat-name" data-autofocus value="${esc(editing.name || "")}" maxlength="60">`) +
    gitField(t("git.category.parent"), `<select id="git-cat-parent">${gitCategoryOptionsHtml(editing.parent || "", editing.id || "")}</select>`) +
    `<div data-git-pickers class="git-picker-box">${gitIconPickerHtml(GIT_CATEGORY_ICONS, editing.icon || "🗂️")}${gitColorPickerHtml(editing.color || "")}</div>`,
    `<button type="button" class="btn" data-git-cancel>${esc(t("common.back"))}</button>` +
    `<button type="button" class="btn primary" data-git-ok>${esc(t("common.save"))}</button>`,
    false
  );
  const nameInput = modal.body.querySelector("#git-cat-name");
  const parentSelect = modal.body.querySelector("#git-cat-parent");
  const preview = modal.body.querySelector("[data-preview]");
  const pickerBox = modal.body.querySelector("[data-git-pickers]");
  pickerBox.dataset.icon = editing.icon || "🗂️";
  pickerBox.dataset.color = editing.color || "";
  const getPickers = gitBindPickers(pickerBox, () => drawPreview());
  function drawPreview() {
    const picks = getPickers();
    preview.innerHTML = `<span class="git-cat-ico big${picks.color ? " custom" : ""}" style="${picks.color ? `--cat-color:${picks.color}` : ""}">${esc(picks.icon)}</span>` +
      `<div><strong>${esc(nameInput.value.trim() || t("git.category.new"))}</strong><small>${esc(parentSelect.value ? gitCategoryName(parentSelect.value) : t("git.category.root"))}</small></div>`;
  }
  nameInput.addEventListener("input", drawPreview);
  parentSelect.addEventListener("change", drawPreview);
  drawPreview();
  const back = () => { modal.close(); gitCategoriesDialog(); };
  modal.overlay.querySelectorAll("[data-git-close], [data-git-cancel]").forEach((button) => button.addEventListener("click", back));
  modal.foot.querySelector("[data-git-ok]").addEventListener("click", async () => {
    const picks = getPickers();
    const name = nameInput.value.trim();
    if (!name) { toast(t("git.category.name")); nameInput.focus(); return; }
    try {
      await api("/api/git/categories", { method: "POST", body: {
        action: "save", id: editing.id || "", name, parent: parentSelect.value || "",
        icon: picks.icon || "🗂️", color: picks.color || "",
      } });
      toast(t("git.category.saved"));
      await loadGit();
      if (state.section === "git") renderGitMain();
      modal.close();
      gitCategoriesDialog();
    } catch (err) { toast(err.message); }
  });
}

/* ----------------------------------------------------------------- jetons */

function gitTokensDialog() {
  const modal = gitModal(
    t("git.tokens"), "🔑",
    `<p class="sub git-tokens-sub">${esc(t("git.tokens.sub"))}</p><div class="git-token-list"></div>`,
    `<button type="button" class="btn" data-git-close>${esc(t("common.close"))}</button>` +
    `<button type="button" class="btn primary" data-token-new>＋ ${esc(t("git.token.new"))}</button>`,
    true
  );
  modal.overlay.classList.add("git-tokens-modal");
  modal.overlay.querySelectorAll("[data-git-close]").forEach((button) => button.addEventListener("click", () => modal.close()));
  const holder = modal.body.querySelector(".git-token-list");
  const tokens = state.git.tokens || [];
  if (!tokens.length) {
    holder.innerHTML = `<div class="ftp-empty"><div class="ftp-empty-art">🔑</div><p class="sub">${esc(t("git.token.empty"))}</p></div>`;
  } else {
    holder.innerHTML = tokens.map((token) => (
      `<div class="git-token-row" data-token="${esc(token.id)}">` +
      `${gitProviderBadge(token.provider)}` +
      `<div class="git-cat-text"><strong>${esc(token.label || gitProviderInfo(token.provider).label)}</strong>` +
      `<small>${esc(token.host || t("git.token.host.all"))} · ${esc(token.masked || "••••")}</small></div>` +
      `<div class="inline">` +
      `<button type="button" class="btn small" data-token-test>🔌 ${esc(t("git.token.test"))}</button>` +
      `<button type="button" class="ftp-icon-btn" data-token-edit title="${esc(t("ftp.site.edit"))}">✏️</button>` +
      `<button type="button" class="ftp-icon-btn" data-token-del title="${esc(t("git.token.delete"))}">🗑️</button>` +
      `</div></div>`
    )).join("");
    holder.addEventListener("click", async (event) => {
      const row = event.target.closest("[data-token]");
      if (!row) return;
      const token = tokens.find((item) => String(item.id) === String(row.dataset.token));
      if (!token) return;
      if (event.target.closest("[data-token-edit]")) { modal.close(); gitTokenDialog(token); return; }
      if (event.target.closest("[data-token-del]")) { gitDeleteToken(token); return; }
      if (event.target.closest("[data-token-test]")) {
        const button = event.target.closest("[data-token-test]");
        button.disabled = true;
        try {
          const data = await api("/api/git/tokens", { method: "POST", body: { action: "test", id: token.id } });
          toast(t("git.token.test.ok", { login: data.login || "?" }));
        } catch (err) { toast(t("git.token.test.fail", { error: err.message })); }
        finally { button.disabled = false; }
      }
    });
  }
  modal.foot.querySelector("[data-token-new]").addEventListener("click", () => { modal.close(); gitTokenDialog(null); });
}

function gitDeleteToken(token) {
  const reopen = !!document.querySelector(".git-tokens-modal");
  ftpConfirm(
    t("git.token.delete.title"),
    `<p>${esc(t("git.token.delete.body", { label: token.label || token.provider }))}</p>`,
    t("git.token.delete"),
    async () => {
      try {
        await api("/api/git/tokens", { method: "POST", body: { action: "delete", id: token.id } });
        toast(t("git.token.deleted"));
        await loadGit();
        if (state.section === "git") renderGitMain();
        if (reopen) gitTokensDialog();
      } catch (err) { toast(err.message); }
    }
  );
}

function gitTokenDialog(token) {
  const editing = token ? Object.assign({}, token) : { id: "", provider: "github", host: "", label: "", token: "" };
  const modal = gitModal(
    editing.id ? t("git.token.edit") : t("git.token.new"), "🔑",
    `<div class="git-form-grid">` +
    gitField(t("git.token.provider"), `<select id="git-token-provider">${GIT_PROVIDER_ORDER.map((key) => `<option value="${key}"${editing.provider === key ? " selected" : ""}>${esc(gitProviderInfo(key).label)}</option>`).join("")}</select>`) +
    gitField(t("git.token.host"), `<input type="text" id="git-token-host" placeholder="${esc(gitProviderInfo(editing.provider).host || "")}" value="${esc(editing.host || "")}">`, t("git.token.host.sub")) +
    gitField(t("git.token.label"), `<input type="text" id="git-token-label" value="${esc(editing.label || "")}">`) +
    `</div>` +
    gitField(t("git.token.value"), `<input type="password" id="git-token-value" data-autofocus autocomplete="off" placeholder="${esc(editing.id ? t("git.token.keep") : "")}">`, editing.id ? t("git.token.masked", { masked: editing.masked || "••••" }) : "") +
    `<p class="git-test-line" data-token-status></p>`,
    `<button type="button" class="btn" data-git-cancel>${esc(t("common.back"))}</button>` +
    `<button type="button" class="btn" data-token-test>🔌 ${esc(t("git.token.test"))}</button>` +
    `<button type="button" class="btn primary" data-git-ok>${esc(t("common.save"))}</button>`,
    false
  );
  const providerSelect = modal.body.querySelector("#git-token-provider");
  const hostInput = modal.body.querySelector("#git-token-host");
  const labelInput = modal.body.querySelector("#git-token-label");
  const valueInput = modal.body.querySelector("#git-token-value");
  const statusLine = modal.body.querySelector("[data-token-status]");
  providerSelect.addEventListener("change", () => {
    hostInput.placeholder = gitProviderInfo(providerSelect.value).host || "";
  });
  const back = () => { modal.close(); gitTokensDialog(); };
  modal.overlay.querySelectorAll("[data-git-close], [data-git-cancel]").forEach((button) => button.addEventListener("click", back));

  async function testToken(button) {
    const value = valueInput.value.trim();
    if (!value && !editing.id) { toast(t("git.token.empty")); valueInput.focus(); return; }
    if (button) button.disabled = true;
    statusLine.className = "git-test-line";
    statusLine.textContent = t("git.token.testing");
    try {
      const data = await api("/api/git/tokens", { method: "POST", body: {
        action: "test", id: editing.id || "", provider: providerSelect.value, host: hostInput.value.trim(), token: value,
      } });
      const text = t("git.token.test.ok", { login: data.login || "?" });
      statusLine.className = "git-test-line ok";
      statusLine.textContent = "✓ " + text;
      toast(text);
    } catch (err) {
      const text = t("git.token.test.fail", { error: err.message });
      statusLine.className = "git-test-line err";
      statusLine.textContent = "✕ " + text;
      toast(text);
    } finally {
      if (button) button.disabled = false;
    }
  }
  modal.foot.querySelector("[data-token-test]").addEventListener("click", (event) => testToken(event.currentTarget));
  modal.foot.querySelector("[data-git-ok]").addEventListener("click", async () => {
    const value = valueInput.value.trim();
    if (!value && !editing.id) { toast(t("git.token.empty")); valueInput.focus(); return; }
    try {
      await api("/api/git/tokens", { method: "POST", body: {
        action: "save", id: editing.id || "", provider: providerSelect.value,
        host: hostInput.value.trim(), label: labelInput.value.trim(), token: value,
      } });
      toast(t("git.token.saved"));
      await loadGit();
      if (state.section === "git") renderGitMain();
      modal.close();
      gitTokensDialog();
    } catch (err) { toast(err.message); }
  });
}

/* --------------------------------------------------------------- releases */

async function gitFetchReleases(repoId, refresh) {
  const data = await api("/api/git/releases", { method: "POST", body: { repo_id: repoId, refresh: refresh !== false } });
  const index = (state.git.repos || []).findIndex((repo) => String(repo.id) === String(repoId));
  if (index >= 0) state.git.repos[index] = data.repo;
  return data.repo;
}

function gitReleaseBodyHtml(release) {
  const body = String(release.body || "").trim();
  if (!body) return "";
  const shown = body.length > GIT_MAX_BODY ? body.slice(0, GIT_MAX_BODY) + "\n…" : body;
  return `<div class="git-release-body md-body">${mdRender(shown, { pageUrl: release.html_url || "" })}</div>`;
}

function gitReleasesHtml(repo, loading, error) {
  if (loading) {
    return `<div class="ftp-empty"><div class="ftp-spinner"></div><p class="sub">${esc(t("git.release.loading"))}</p></div>`;
  }
  let html = "";
  if (error) html += `<div class="git-error-box">⚠️ ${esc(error)}</div>`;
  const releases = repo.releases || [];
  if (!releases.length) {
    return html + `<div class="ftp-empty"><div class="ftp-empty-art">🚀</div><p class="sub">${esc(t("git.release.empty"))}</p></div>`;
  }
  html += releases.map((release, index) => {
    const isLatest = index === 0 && !release.prerelease;
    const assets = release.assets || [];
    const assetHtml = assets.length ? assets.map((asset) => (
      `<div class="git-asset" data-release="${esc(release.tag)}" data-asset="${esc(asset.name)}">` +
      `<span class="git-asset-ico">${esc(gitAssetEmoji(asset.name))}</span>` +
      `<div class="git-asset-main"><strong title="${esc(asset.name)}">${esc(asset.name)}</strong>` +
      `<small>${esc(humanSize(asset.size))}${asset.downloads ? ` · ⬇ ${esc(asset.downloads)}` : ""}</small></div>` +
      `<div class="inline">` +
      `<button type="button" class="btn small" data-copy-asset title="${esc(t("git.release.copy"))}">📋</button>` +
      `<button type="button" class="btn small primary" data-dl-asset>⬇ ${esc(t("git.release.download"))}</button>` +
      `</div></div>`
    )).join("") : `<p class="sub git-release-none">${esc(t("git.release.assets.empty"))}</p>`;
    return `<article class="git-release${release.prerelease ? " pre" : ""}">` +
      `<div class="git-release-head">` +
      `<span class="git-tag-pill big">🏷️ ${esc(release.tag)}</span>` +
      `<div class="git-release-title"><strong>${esc(release.name || release.tag)}</strong>` +
      `<small>${release.published ? esc(t("git.release.published", { date: gitDate(release.published) })) : ""}${assets.length ? ` · ${esc(t("git.repo.assets", { count: assets.length }))}` : ` · ${esc(t("git.release.no_assets"))}`}</small></div>` +
      `<div class="git-release-badges">` +
      (isLatest ? `<span class="chip git-badge-latest">${esc(t("git.release.latest"))}</span>` : "") +
      (release.prerelease ? `<span class="chip git-badge-pre">${esc(t("git.release.prerelease"))}</span>` : "") +
      (release.html_url ? `<a class="btn small" href="${esc(release.html_url)}" target="_blank" rel="noopener">${esc(t("git.release.open"))} ↗</a>` : "") +
      `</div></div>` +
      gitReleaseBodyHtml(release) +
      `<div class="git-assets">${assetHtml}</div></article>`;
  }).join("");
  return html;
}

function gitBindReleases(holder, repo) {
  holder.onclick = async (event) => {
    const row = event.target.closest("[data-asset]");
    if (!row) return;
    const tag = row.dataset.release;
    const assetName = row.dataset.asset;
    const release = (repo.releases || []).find((item) => String(item.tag) === tag);
    const asset = ((release && release.assets) || []).find((item) => String(item.name) === assetName);
    if (event.target.closest("[data-copy-asset]")) {
      if (asset) gitCopy(asset.url);
      return;
    }
    const button = event.target.closest("[data-dl-asset]");
    if (!button || !asset) return;
    button.disabled = true;
    try {
      await api("/api/git/download", { method: "POST", body: { repo_id: repo.id, tag, asset: assetName } });
      toast(t("git.release.downloaded", { name: assetName }));
      button.textContent = "✓";
    } catch (err) {
      toast(t("git.release.download_fail", { error: err.message }));
      button.disabled = false;
    }
  };
  holder.oncontextmenu = (event) => {
    const row = event.target.closest("[data-asset]");
    if (!row) return;
    const release = (repo.releases || []).find((item) => String(item.tag) === row.dataset.release);
    const asset = ((release && release.assets) || []).find((item) => String(item.name) === row.dataset.asset);
    if (!asset) return;
    event.preventDefault();
    gitOpenMenu([
      { icon: "⬇", label: t("git.release.download"), run: () => row.querySelector("[data-dl-asset]").click() },
      { icon: "📋", label: t("git.release.copy"), run: () => gitCopy(asset.url) },
    ], event.clientX, event.clientY);
  };
}

/* ------------------------------------------------ rendu Markdown (README) */

function mdResolve(url, base, pageUrl) {
  const u = String(url == null ? "" : url).trim();
  if (!u) return "";
  if (u.startsWith("#")) return String(pageUrl || base || "") + u;
  if (/^(https?:|mailto:|data:image\/)/i.test(u)) return u;
  if (u.startsWith("//")) return "https:" + u;
  if (base) {
    try { return new URL(u, base).href; } catch (_e) { return u; }
  }
  return u;
}

function mdEscape(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function mdEmph(text) {
  let s = text;
  s = s.replace(/\*\*\*([^*\n]+)\*\*\*/g, "<strong><em>$1</em></strong>");
  s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/__([^_]+)__/g, "<strong>$1</strong>");
  s = s.replace(/(^|[\s(])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  s = s.replace(/(^|[\s(])_([^_\n]+)_(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");
  s = s.replace(/~~([^~]+)~~/g, "<del>$1</del>");
  return s;
}

function mdImageHtml(alt, src, ctx) {
  const url = mdResolve(src, ctx.rawBase, ctx.pageUrl);
  if (!/^(https?:|data:image\/)/i.test(url)) {
    return `<span class="md-img-alt">🖼 ${mdEscape(alt || src)}</span>`;
  }
  return `<img class="md-img" src="${mdEscape(url)}" alt="${mdEscape(alt || "")}" loading="lazy" referrerpolicy="no-referrer">`;
}

function mdInline(source, ctx) {
  const stash = [];
  const keep = (html) => { stash.push(html); return `\u0000${stash.length - 1}\u0000`; };
  const tagMap = { strong: "strong", b: "strong", em: "em", i: "em", code: "code", del: "del", s: "del", strike: "del", sub: "sub", sup: "sup", u: "u", mark: "mark", kbd: "kbd" };
  let s = String(source == null ? "" : source).replace(/\u0000/g, "");
  // code inline
  s = s.replace(/`([^`\n]+)`/g, (_m, code) => keep(`<code>${mdEscape(code)}</code>`));
  // images Markdown puis HTML
  s = s.replace(/!\[([^\]]*)\]\(\s*([^\s)]+)(?:\s+"[^"]*")?\s*\)/g, (_m, alt, url) => keep(mdImageHtml(alt, url, ctx)));
  s = s.replace(/<img\b[^>]*>/gi, (tag) => {
    const srcm = tag.match(/\bsrc\s*=\s*["']([^"']*)["']/i) || tag.match(/\bsrc\s*=\s*([^\s>]+)/i);
    if (!srcm) return "";
    const altm = tag.match(/\balt\s*=\s*["']([^"']*)["']/i);
    return keep(mdImageHtml(altm ? altm[1] : "", srcm[1], ctx));
  });
  // balises HTML inline simples
  s = s.replace(/<(\/?)(strong|b|em|i|code|del|s|strike|sub|sup|u|mark|kbd)\b[^>]*>/gi, (_m, close, tag) => keep(`<${close}${tagMap[tag.toLowerCase()]}>`));
  s = s.replace(/<br\s*\/?>/gi, () => keep("<br>"));
  // <summary> et balises de bloc : on garde le texte
  s = s.replace(/<summary\b[^>]*>/gi, () => keep("<strong>"));
  s = s.replace(/<\/summary\s*>/gi, () => keep("</strong>"));
  s = s.replace(/<\/?(?:p|div|center|details|picture|source|figure|figcaption|span|h[1-6])\b[^>]*>/gi, "");
  // liens HTML puis Markdown
  s = s.replace(/<a\b[^>]*\bhref\s*=\s*["']([^"']*)["'][^>]*>/gi, (_m, url) => keep(`<a href="${mdEscape(mdResolve(url, ctx.webBase, ctx.pageUrl))}" target="_blank" rel="noopener noreferrer">`));
  s = s.replace(/<\/a\s*>/gi, () => keep("</a>"));
  s = s.replace(/\[([^\]]+)\]\(\s*([^\s)]+)(?:\s+"[^"]*")?\s*\)/g, (_m, label, url) =>
    keep(`<a href="${mdEscape(mdResolve(url, ctx.webBase, ctx.pageUrl))}" target="_blank" rel="noopener noreferrer">${mdEmph(mdEscape(label))}</a>`));
  s = s.replace(/<(https?:\/\/[^>\s]+)>/gi, (_m, url) => keep(`<a href="${mdEscape(url)}" target="_blank" rel="noopener noreferrer">${mdEscape(url)}</a>`));
  // entités HTML courantes
  s = s.replace(/&nbsp;/gi, "\u00a0").replace(/&amp;/gi, "&").replace(/&lt;/gi, "<").replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"').replace(/&#39;|&apos;/gi, "'").replace(/&mdash;/gi, "—").replace(/&ndash;/gi, "–")
    .replace(/&hellip;/gi, "…").replace(/&copy;/gi, "©").replace(/&times;/gi, "×");
  // échappement puis emphase Markdown
  s = mdEmph(mdEscape(s));
  let restored = s;
  for (let round = 0; round < 12; round += 1) {
    const next = restored.replace(/\u0000(\d+)\u0000/g, (_m, idx) => stash[Number(idx)] || "");
    if (next === restored) break;
    restored = next;
  }
  return restored;
}

function mdRender(source, options) {
  const ctx = Object.assign({ rawBase: "", webBase: "", pageUrl: "" }, options || {});
  const lines = String(source == null ? "" : source).replace(/\r\n?/g, "\n").replace(/\t/g, "    ").split("\n");
  const out = [];
  let para = [];
  let paraCenter = false;
  const flushPara = () => {
    if (!para.length) return;
    const raw = para.join("\n");
    para = [];
    const centered = paraCenter || /align\s*=\s*["']?center/i.test(raw);
    paraCenter = false;
    const body = mdInline(raw, ctx).replace(/\s*\n\s*/g, " ").trim();
    if (body) out.push(`<p class="md-p${centered ? " md-center" : ""}">${body}</p>`);
  };
  const isTableSep = (line) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);
  const splitRow = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const fence = line.match(/^\s*```\s*([\w+-]*)\s*$/);
    if (fence) {
      flushPara();
      const code = [];
      i += 1;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) { code.push(lines[i]); i += 1; }
      i += 1;
      out.push(`<pre class="md-code"><code>${mdEscape(code.join("\n"))}</code></pre>`);
      continue;
    }
    if (!line.trim()) { flushPara(); i += 1; continue; }
    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/);
    if (heading) {
      flushPara();
      const level = heading[1].length;
      out.push(`<h${level} class="md-h md-h${level}">${mdInline(heading[2], ctx)}</h${level}>`);
      i += 1; continue;
    }
    if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) { flushPara(); out.push(`<hr class="md-hr">`); i += 1; continue; }
    if (para.length && /^\s{0,3}(=+|-+)\s*$/.test(line)) {
      const rawHead = para.join(" ");
      para = []; paraCenter = false;
      const lvl = line.trim().startsWith("=") ? 1 : 2;
      out.push(`<h${lvl} class="md-h md-h${lvl}">${mdInline(rawHead, ctx)}</h${lvl}>`);
      i += 1; continue;
    }
    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      flushPara();
      const headers = splitRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) { rows.push(splitRow(lines[i])); i += 1; }
      out.push(`<div class="md-table-wrap"><table class="md-table"><thead><tr>${headers.map((h) => `<th>${mdInline(h, ctx)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${headers.map((_h, idx) => `<td>${mdInline(r[idx] || "", ctx)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      continue;
    }
    if (/^\s{0,3}>\s?/.test(line)) {
      flushPara();
      const quoted = [];
      while (i < lines.length && /^\s{0,3}>\s?/.test(lines[i])) { quoted.push(lines[i].replace(/^\s{0,3}>\s?/, "")); i += 1; }
      out.push(`<blockquote class="md-quote">${mdRender(quoted.join("\n"), ctx)}</blockquote>`);
      continue;
    }
    const li = line.match(/^(\s{0,3})([-*+]|\d+[.)])\s+(.*)$/);
    if (li) {
      flushPara();
      const ordered = /\d/.test(li[2]);
      const items = [];
      while (i < lines.length) {
        const m = lines[i].match(/^(\s{0,3})([-*+]|\d+[.)])\s+(.*)$/);
        if (m) { items.push(m[3]); i += 1; continue; }
        if (lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && items.length) { items[items.length - 1] += " " + lines[i].trim(); i += 1; continue; }
        break;
      }
      const tag = ordered ? "ol" : "ul";
      out.push(`<${tag} class="md-list">${items.map((it) => `<li>${mdInline(it, ctx)}</li>`).join("")}</${tag}>`);
      continue;
    }
    if (/align\s*=\s*["']?center/i.test(line)) paraCenter = true;
    const cleaned = line.replace(/<\/?(?:p|div|center)\b[^>]*>/gi, "").replace(/<\/?summary\b[^>]*>/gi, "");
    if (cleaned.trim()) para.push(cleaned);
    i += 1;
  }
  flushPara();
  return out.join("\n");
}

function mdBindImages(root) {
  if (!root) return;
  root.querySelectorAll("img.md-img").forEach((img) => {
    img.addEventListener("error", () => {
      const span = document.createElement("span");
      span.className = "md-img-alt";
      span.textContent = `🖼 ${img.alt || "image"}`;
      const link = img.closest("a");
      if (link) span.title = link.href;
      img.replaceWith(span);
    });
  });
}

function mdContext(repo, data) {
  const readme = data || {};
  return {
    rawBase: readme.raw_base || "",
    webBase: readme.web_base || "",
    pageUrl: (repo && repo.url) || readme.url || "",
  };
}

/* ------------------------------------------------ fiche dépôt (page pleine) */

function gitOpenDetail(repoId) {
  const repo = gitRepoById(repoId);
  if (!repo) return;
  state.git.detail = String(repo.id);
  state.git.readmeOpen = false;
  renderGitPanel();
  gitEnsureReadme(repo.id);
}

async function gitEnsureReadme(repoId, force) {
  const key = String(repoId);
  const current = state.git.readme[key];
  if (!force && current && (current.loading || current.data || current.error)) return;
  state.git.readme[key] = { loading: true, data: null, error: "" };
  if (state.section === "git" && String(state.git.detail || "") === key) renderGitPanel();
  try {
    const data = await api("/api/git/readme", { method: "POST", body: { repo_id: repoId } });
    state.git.readme[key] = {
      loading: false,
      data: {
        name: data.name || "README.md",
        text: data.text || "",
        url: data.url || "",
        raw_base: data.raw_base || "",
        web_base: data.web_base || "",
      },
      error: "",
    };
  } catch (err) {
    state.git.readme[key] = { loading: false, data: null, error: err.message };
  }
  if (state.section === "git" && String(state.git.detail || "") === key) renderGitPanel();
}

function renderGitReadme(panel, repo) {
  const key = String(repo.id);
  const readme = state.git.readme[key] || {};
  const text = String((readme.data || {}).text || "");
  let body = "";
  if (readme.loading || (!readme.data && !readme.error)) {
    body = `<div class="ftp-spinner"></div><p class="sub">${esc(t("git.repo.readme.loading"))}</p>`;
  } else if (readme.error) {
    body = `<p class="git-card-error">${esc(t("git.repo.readme.fail", { error: readme.error }))}</p>` +
      `<button type="button" class="btn small" data-readme-retry>⟳ ${esc(t("ftp.refresh"))}</button>`;
  } else if (!text.trim()) {
    body = `<p class="git-muted">${esc(t("git.repo.readme.empty"))}</p>`;
  } else {
    body = `<div class="md-body">${mdRender(text, mdContext(repo, readme.data))}</div>`;
  }
  panel.innerHTML =
    `<div class="git-detail">` +
    `<div class="git-detail-top"><button type="button" class="btn small" data-readme-back>← ${esc(t("common.back"))}</button>` +
    `<span class="chip">📄 ${esc(t("git.repo.readme"))}</span></div>` +
    `<div class="card git-detail-head">${gitRepoIconHtml(repo, "small")}` +
    `<div class="ftp-card-title"><strong>README · ${esc(repo.name)}</strong><small>${esc(repo.path)}</small></div>` +
    `${gitProviderBadge(repo.provider)}</div>` +
    `<div class="card git-detail-card">${body}</div>` +
    `</div>`;
  panel.querySelector("[data-readme-back]").addEventListener("click", () => {
    state.git.readmeOpen = false;
    renderGitPanel();
  });
  mdBindImages(panel);
  const retry = panel.querySelector("[data-readme-retry]");
  if (retry) retry.addEventListener("click", () => gitEnsureReadme(repo.id, true));
}

function renderGitDetail() {
  const panel = document.getElementById("panel");
  if (!panel) return;
  ftpCloseMenu();
  gitCloseSubmenus();
  const repo = gitRepoById(state.git.detail);
  if (!repo) { state.git.detail = null; renderGitMain(); return; }
  if (state.git.readmeOpen) { renderGitReadme(panel, repo); return; }
  const key = String(repo.id);
  const readme = state.git.readme[key] || {};
  const releases = repo.releases || [];
  const latest = releases[0];
  const dateText = repo.latest_published ? gitDate(repo.latest_published) : "";
  const metaParts = [];
  if (dateText) metaParts.push(t("git.release.published", { date: dateText }));
  if (repo.release_count) metaParts.push(t("git.repo.release_count", { count: Number(repo.release_count) }));
  const assetCount = latest ? (latest.assets || []).length : 0;
  if (latest) metaParts.push(t("git.repo.assets", { count: assetCount }));

  let latestHtml = "";
  if (repo.fetch_error) latestHtml += `<p class="git-card-error">⚠️ ${esc(repo.fetch_error)}</p>`;
  if (latest) {
    const tag = latest.tag || repo.latest_tag || "";
    latestHtml += (tag ? `<span class="git-tag-pill">🏷️ ${esc(tag)}</span> ` : "") +
      `<strong>${esc(latest.name || tag)}</strong>` +
      (metaParts.length ? `<div class="git-muted git-detail-meta">${esc(metaParts.join(" · "))}</div>` : "") +
      (latest.body ? `<div class="git-detail-notes md-body">${mdRender(latest.body, { pageUrl: latest.html_url || repo.url || "" })}</div>` : `<p class="git-muted">—</p>`) +
      `<div class="inline">` +
      `<button type="button" class="btn small primary" data-detail-all-releases>🚀 ${esc(t("git.repo.releases"))}</button>` +
      (latest.html_url ? `<a class="btn small" href="${esc(latest.html_url)}" target="_blank" rel="noopener">🌐 ${esc(t("git.release.open"))} ↗</a>` : "") +
      `</div>`;
  } else if (!repo.fetch_error) {
    latestHtml += `<p class="git-muted">${esc(repo.fetched_at ? t("git.repo.no_release") : t("git.repo.not_fetched"))}</p>`;
  }

  let readmeHtml = "";
  if (readme.loading || (!readme.data && !readme.error)) {
    readmeHtml = `<p class="sub">${esc(t("git.repo.readme.loading"))}</p>`;
  } else if (readme.error) {
    readmeHtml = `<p class="git-card-error">${esc(t("git.repo.readme.fail", { error: readme.error }))}</p>` +
      `<button type="button" class="btn small" data-detail-readme-retry>⟳ ${esc(t("ftp.refresh"))}</button>`;
  } else {
    const text = String((readme.data || {}).text || "");
    if (!text.trim()) {
      readmeHtml = `<p class="git-muted">${esc(t("git.repo.readme.empty"))}</p>`;
    } else {
      readmeHtml = `<div class="md-body md-preview">${mdRender(text.slice(0, 5000), mdContext(repo, readme.data))}</div>` +
        `<div class="inline"><button type="button" class="btn small primary" data-detail-readme>📄 ${esc(t("git.repo.readme.open"))}</button></div>`;
    }
  }

  panel.innerHTML =
    `<div class="git-detail">` +
    `<div class="git-detail-top"><button type="button" class="btn small" data-git-back>← ${esc(t("common.back"))}</button></div>` +
    `<div class="card git-detail-head">${gitRepoIconHtml(repo)}` +
    `<div class="ftp-card-title"><strong>${esc(repo.name)}</strong><small>${esc(repo.path)}</small></div>` +
    `<div class="ftp-card-tags">${gitProviderBadge(repo.provider)}${gitCategoryChip(repo)}` +
    (repo.pinned ? `<span class="chip ftp-tag">⭐</span>` : "") +
    (repo.has_token ? `<span class="chip ftp-tag tls">🔑 ${esc(t("git.token.badge"))}</span>` : "") +
    (repo.language ? `<span class="chip ftp-tag">${esc(repo.language)}</span>` : "") +
    (repo.stars ? `<span class="chip ftp-tag">⭐ ${esc(repo.stars)}</span>` : "") +
    `</div>` +
    (repo.url ? `<a class="btn small" href="${esc(repo.url)}" target="_blank" rel="noopener">🌐 ${esc(t("git.repo.open"))} ↗</a>` : "") +
    `</div>` +
    `<div class="git-detail-actions">` +
    `<button type="button" class="btn primary" data-detail-releases>🚀 ${esc(t("git.repo.releases"))}</button>` +
    `<button type="button" class="btn" data-detail-refresh>⟳ ${esc(t("ftp.refresh"))}</button>` +
    `<button type="button" class="btn" data-detail-edit>✏️ ${esc(t("git.repo.edit"))}</button>` +
    `<button type="button" class="btn danger" data-detail-delete>🗑️ ${esc(t("git.repo.delete"))}</button>` +
    `</div>` +
    `<div class="card git-detail-card"><h2>${esc(t("git.repo.description"))}</h2>` +
    (String(repo.description || "").trim() ? `<p class="git-detail-desc">${esc(repo.description)}</p>` : `<p class="git-muted">—</p>`) +
    `</div>` +
    `<div class="card git-detail-card"><h2>${esc(t("git.repo.clone"))}</h2>` +
    `<div class="git-clone-line"><code>git clone ${esc(repo.clone_url || repo.url || "")}</code>` +
    `<button type="button" class="ftp-icon-btn" data-detail-clone title="${esc(t("git.repo.copy_clone"))}">📋</button></div>` +
    `</div>` +
    `<div class="card git-detail-card"><h2>${esc(t("git.repo.latest_release"))}</h2>${latestHtml}</div>` +
    `<div class="card git-detail-card"><h2>${esc(t("git.repo.readme"))}</h2>${readmeHtml}</div>` +
    `</div>`;

  mdBindImages(panel);
  const on = (sel, handler) => {
    const el = panel.querySelector(sel);
    if (el) el.addEventListener("click", handler);
  };
  on("[data-git-back]", () => { state.git.detail = null; state.git.readmeOpen = false; renderGitMain(); });
  on("[data-detail-releases]", () => gitOpenReleases(repo.id));
  on("[data-detail-all-releases]", () => gitOpenReleases(repo.id));
  on("[data-detail-refresh]", (event) => gitRefreshRepo(repo, event.currentTarget));
  on("[data-detail-edit]", () => gitRepoDialog(repo));
  on("[data-detail-delete]", () => gitDeleteRepo(repo));
  on("[data-detail-clone]", () => gitCopy(`git clone ${repo.clone_url || repo.url || ""}`));
  on("[data-detail-readme]", () => { state.git.readmeOpen = true; renderGitPanel(); });
  on("[data-detail-readme-retry]", () => gitEnsureReadme(repo.id, true));
}

function gitOpenReleases(repoId) {
  const repo = gitRepoById(repoId);
  if (!repo) return;
  const modal = gitModal(
    t("git.repo.releases.title", { name: repo.name }),
    "🚀",
    `<div class="git-release-top">` +
    `<div class="git-release-repo">${gitRepoIconHtml(repo)}` +
    `<div class="ftp-card-title"><strong>${esc(repo.name)}</strong><small>${esc(repo.path)}</small></div>` +
    `${gitProviderBadge(repo.provider)}${gitCategoryChip(repo)}` +
    (repo.stars ? `<span class="chip ftp-tag">⭐ ${esc(repo.stars)}</span>` : "") +
    `</div>` +
    `<div class="inline">` +
    (repo.url ? `<a class="btn small" href="${esc(repo.url)}" target="_blank" rel="noopener">🌐 ${esc(t("git.repo.open"))} ↗</a>` : "") +
    `<button type="button" class="btn small" data-copy-clone title="${esc(t("git.repo.copy_clone"))}">📋 git clone</button>` +
    `</div></div>` +
    `<div class="git-release-list" data-release-list>${gitReleasesHtml(repo, !repo.fetched_at, repo.fetch_error && !(repo.releases || []).length ? repo.fetch_error : "")}</div>`,
    `<button type="button" class="btn" data-git-close>${esc(t("common.close"))}</button>` +
    `<button type="button" class="btn primary" data-rel-refresh>⟳ ${esc(t("ftp.refresh"))}</button>`,
    true
  );
  modal.overlay.classList.add("git-releases-modal");
  modal.overlay.querySelectorAll("[data-git-close]").forEach((button) => button.addEventListener("click", () => modal.close()));
  const list = modal.body.querySelector("[data-release-list]");
  const copyClone = modal.body.querySelector("[data-copy-clone]");
  if (copyClone) copyClone.addEventListener("click", () => gitCopy(`git clone ${repo.clone_url}`));

  let current = repo;
  gitBindReleases(list, current);

  async function reload(showSpinner) {
    if (showSpinner) list.innerHTML = gitReleasesHtml(current, true, "");
    let error = "";
    try {
      current = await gitFetchReleases(repoId, true);
    } catch (err) {
      error = err.message;
    }
    if (document.body.contains(list)) {
      list.innerHTML = gitReleasesHtml(current, false, error);
      gitBindReleases(list, current);
    }
    if (state.section === "git") renderGitMain();
  }

  if (!repo.fetched_at) {
    reload(false);
  }
  modal.foot.querySelector("[data-rel-refresh]").addEventListener("click", (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    reload(true).finally(() => { button.disabled = false; });
  });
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
