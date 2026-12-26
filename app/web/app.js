/* Page web de contrôle de PS5 Fedora - Download Manager.
 * Tout passe par l'API JSON du serveur local (app/ps5dl/webserver.py).
 * Chaque section reprend les paramètres et actions de l'application :
 * un changement ici s'applique tout de suite dans la fenêtre GTK.
 */

"use strict";

const state = {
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
  ["actions", "web.nav.actions", "▶"],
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
  } else if (section === "actions") {
    panel.innerHTML = `<h1>${esc(t("web.nav.actions"))}</h1><p class="sub">${esc(t("web.actions.sub"))}</p><div id="actions-body" class="card"></div>`;
    renderActions();
  } else if (section === "downloads") {
    const kindOptions = KIND_CHOICES.map((item) => `<option value="${esc(item[0])}">${esc(t(item[1]))}</option>`).join("");
    panel.innerHTML = `<h1>${esc(t("downloads.title"))}</h1>` +
      `<div class="cards stats-cards">` +
      `<div class="card card-tile"><span class="label">${esc(t("downloads.stats.speed"))}</span><span class="value" id="stat-speed">—</span></div>` +
      `<div class="card card-tile"><span class="label">${esc(t("downloads.stats.active"))}</span><span class="value" id="stat-active">0</span></div>` +
      `<div class="card card-tile"><span class="label">${esc(t("downloads.stats.done"))}</span><span class="value" id="stat-done">0</span></div>` +
      `<div class="card card-tile"><span class="label">${esc(t("downloads.stats.received"))}</span><span class="value" id="stat-received">0 o</span></div>` +
      `<div class="card card-tile"><span class="label">${esc(t("downloads.stats.total"))}</span><span class="value" id="stat-total">0 o</span></div>` +
      `</div>` +
      `<div class="card"><h2>${esc(t("downloads.add"))}</h2><div class="inline">` +
      `<input type="url" id="download-url" placeholder="${esc(t("web.downloads.url_placeholder"))}" style="flex:1 1 320px">` +
      `<select id="download-kind" style="max-width:220px" title="${esc(t("downloads.add.kind"))}">${kindOptions}</select>` +
      `<button type="button" id="download-add" class="btn primary">${esc(t("downloads.add.button"))}</button></div>` +
      `<div class="inline" style="margin-top:10px">` +
      `<button type="button" id="downloads-pause-all" class="btn">${esc(t("dl.action.pause_all"))}</button>` +
      `<button type="button" id="downloads-resume-all" class="btn">${esc(t("dl.action.resume_all"))}</button>` +
      `<button type="button" id="downloads-clear" class="btn">${esc(t("downloads.clear"))}</button>` +
      `<button type="button" id="downloads-open" class="btn">${esc(t("downloads.open_folder"))}</button>` +
      `</div></div>` +
      `<div class="card table-card"><table class="dl-table"><thead><tr>` +
      `<th>${esc(t("downloads.col.name"))}</th><th>${esc(t("downloads.col.progress"))}</th>` +
      `<th>${esc(t("downloads.col.speed"))}</th><th>${esc(t("downloads.col.actions"))}</th>` +
      `</tr></thead><tbody id="downloads-body"></tbody></table></div>`;
    document.getElementById("download-add").addEventListener("click", addDownload);
    document.getElementById("download-url").addEventListener("keydown", (event) => {
      if (event.key === "Enter") addDownload();
    });
    document.getElementById("downloads-clear").addEventListener("click", () => downloadsAction("clear"));
    document.getElementById("downloads-pause-all").addEventListener("click", () => runAction("dl.pause_all", t("dl.action.pause_all"), false));
    document.getElementById("downloads-resume-all").addEventListener("click", () => runAction("dl.resume_all", t("dl.action.resume_all"), false));
    document.getElementById("downloads-open").addEventListener("click", () => runAction("dl.open_folder", t("downloads.open_folder"), false));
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
      `<div class="cards stats-cards">` +
      `<div class="card card-tile"><span class="label">${esc(t("torrents.stats.down"))}</span><span class="value" id="torrent-stat-down">—</span></div>` +
      `<div class="card card-tile"><span class="label">${esc(t("torrents.stats.up"))}</span><span class="value" id="torrent-stat-up">—</span></div>` +
      `<div class="card card-tile"><span class="label">${esc(t("torrents.stats.active"))}</span><span class="value" id="torrent-stat-active">0</span></div>` +
      `<div class="card card-tile"><span class="label">${esc(t("torrents.stats.total"))}</span><span class="value" id="torrent-stat-total">0</span></div>` +
      `</div>` +
      `<div class="card"><h2>${esc(t("torrents.add"))}</h2>` +
      `<p id="torrent-unavailable" class="sub hidden">${esc(t("torrents.unavailable.sub"))}</p>` +
      `<div class="inline"><input type="text" id="torrent-magnet" placeholder="magnet:?xt=urn:btih:…" style="flex:1 1 320px">` +
      `<button type="button" id="torrent-add-magnet" class="btn primary">${esc(t("torrents.add.button"))}</button></div>` +
      `<div class="inline" style="margin-top:10px"><input type="text" id="torrent-path" placeholder="${esc(t("torrents.file.placeholder"))}" style="flex:1 1 280px">` +
      `<input type="file" id="torrent-file" accept=".torrent" style="max-width:240px">` +
      `<button type="button" id="torrent-add-file" class="btn">${esc(t("torrents.add.button"))}</button></div></div>` +
      `<div class="card table-card"><table class="dl-table"><thead><tr>` +
      `<th>${esc(t("torrents.col.name"))}</th><th>${esc(t("torrents.col.progress"))}</th>` +
      `<th>${esc(t("torrents.col.speed"))}</th><th>${esc(t("torrents.col.actions"))}</th>` +
      `</tr></thead><tbody id="torrents-body"></tbody></table></div>`;
    document.getElementById("torrent-add-magnet").addEventListener("click", addTorrentMagnet);
    document.getElementById("torrent-magnet").addEventListener("keydown", (event) => {
      if (event.key === "Enter") addTorrentMagnet();
    });
    document.getElementById("torrent-add-file").addEventListener("click", addTorrentFile);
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

function dashboardHtml() {
  const data = state.data;
  if (!data) return `<div class="card">${esc(t("common.loading"))}</div>`;
  const app = data.app || {};
  const update = data.update || {};
  const task = data.task || {};
  const web = data.web || {};
  const languageName = state.languages.find((item) => item[0] === data.language);
  const updateText = (update.status && update.status !== "idle" && update.message)
    ? update.message
    : t("updates.status.idle");
  const cards = [
    [t("web.nav.app"), app.name || "", "v" + (app.version || "") + " · " + t("info.mode." + (app.install_mode || "dev")), ""],
    [t("web.dashboard.task"), task.running ? t("web.dashboard.task.running") : t("web.dashboard.task.idle"), "", ""],
    [t("settings.api_enabled"), web.running ? (window.location.origin + "/") : t("info.web.off"), "", ""],
    [t("home.tab.updates"), updateText, "", ""],
    [t("info.language"), languageName ? languageName[1] : (data.language || ""), data.account && data.account.protected ? t("account.protected", { user: data.account.user }) : t("account.open"), ""],
  ];
  let html = `<h1>${esc(t("web.nav.dashboard"))}</h1><div class="cards">`;
  for (const card of cards) {
    html += `<div class="card card-tile"><span class="label">${esc(card[0])}</span><span class="value">${esc(card[1])}</span>` +
      (card[2] ? `<span class="detail">${esc(card[2])}</span>` : "") +
      (card[3] ? `<span class="detail">${esc(card[3])}</span>` : "") + `</div>`;
  }
  html += `</div>`;
  const appState = data.app_state || {};
  const keys = Object.keys(appState);
  if (keys.length) {
    html += `<div class="card"><h2>${esc(t("web.dashboard.state"))}</h2><div class="state-list">` +
      keys.map((key) => {
        const label = key.replace(/_/g, " ").replace(/^./, (ch) => ch.toUpperCase());
        const raw = appState[key];
        if (raw !== null && typeof raw === "object") return "";
        const value = typeof raw === "boolean" ? t(raw ? "common.yes" : "common.no") : raw;
        return `<div class="state-item"><small>${esc(label)}</small><span>${esc(value)}</span></div>`;
      }).join("") +
      `</div></div>`;
  }
  return html;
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

function renderActions() {
  const body = document.getElementById("actions-body");
  if (!body) return;
  const actions = (state.data && state.data.actions) || [];
  if (!actions.length) {
    body.innerHTML = `<p class="sub">${esc(t("web.actions.empty"))}</p>`;
    return;
  }
  body.innerHTML = `<div class="inline">` + actions.map((action) => (
    `<button type="button" class="btn ${action.danger ? "danger" : "primary"}" data-action="${esc(action.name)}">${esc(action.label || action.name)}</button>`
  )).join("") + `</div>`;
  body.querySelectorAll("button[data-action]").forEach((button) => {
    button.addEventListener("click", () => runAction(button.dataset.action, button.textContent, button.classList.contains("danger")));
  });
}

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

function kindIcon(item) {
  const kind = item.kind || "http";
  if (kind === "video") return item.quality === "audio" ? "🎵" : "🎬";
  if (kind === "ftp") return "🌐";
  if (item.site && item.site.indexOf(".") !== -1) return "🌐";
  return "📄";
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
    const body = action === "clear" ? {} : { id };
    await api("/api/downloads/" + action, { method: "POST", body });
    await refreshState(false);
  } catch (err) {
    toast(err.message);
  }
}

function renderDownloads() {
  const body = document.getElementById("downloads-body");
  if (!body) return;
  const items = (state.data && state.data.downloads) || [];
  const stats = (state.data && state.data.download_stats) || {};
  setText("stat-speed", humanSpeed(stats.speed));
  setText("stat-active", t("downloads.stats.active.value", { active: stats.active || 0, queued: stats.queued || 0 }));
  setText("stat-done", String(stats.done || 0));
  setText("stat-received", humanSize(stats.received));
  setText("stat-total", humanSize(stats.total));
  if (!items.length) {
    body.innerHTML = `<tr><td colspan="4" class="empty-cell">${esc(t("downloads.empty.sub"))}</td></tr>`;
    return;
  }
  body.innerHTML = items.map((item) => {
    const status = item.status || "queued";
    const received = Number(item.received || 0);
    const total = Number(item.total || 0);
    const percent = total ? Math.min(100, Math.round((received / total) * 100)) : 0;
    const icon = kindIcon(item);
    const statusText = t(STATUS_KEYS[status] || "downloads.status.queued");
    const meta = [statusText, item.site, item.error].filter(Boolean).join(" · ");
    const size = total ? `${humanSize(received)} / ${humanSize(total)}` : (received ? humanSize(received) : "—");
    const speed = status === "running" || status === "queued" ? humanSpeed(item.speed) : "—";
    let buttons = "";
    if (status === "running" || status === "queued") {
      buttons = `<button type="button" class="btn small" title="${esc(t("downloads.pause"))}" data-dl="pause" data-id="${item.id}">⏸</button>` +
        `<button type="button" class="btn small danger" title="${esc(t("downloads.cancel"))}" data-dl="cancel" data-id="${item.id}">⏹</button>`;
    } else if (status === "paused" || status === "error" || status === "cancelled") {
      buttons = `<button type="button" class="btn small primary" title="${esc(t("downloads.resume"))}" data-dl="resume" data-id="${item.id}">▶</button>` +
        `<button type="button" class="btn small" title="${esc(t("downloads.remove"))}" data-dl="remove" data-id="${item.id}">🗑</button>`;
    } else if (status === "done") {
      buttons = `<button type="button" class="btn small" title="${esc(t("downloads.remove"))}" data-dl="remove" data-id="${item.id}">🗑</button>`;
    }
    return `<tr>` +
      `<td class="dl-name"><span class="dl-icon">${icon}</span><div><strong>${esc(item.name)}</strong><small>${esc(meta)}</small></div></td>` +
      `<td class="dl-progress"><div class="progress"><span style="width:${percent}%"></span></div><small>${esc(size)}</small></td>` +
      `<td class="dl-speed">${esc(speed)}</td>` +
      `<td class="dl-actions"><div class="inline">${buttons}</div></td>` +
      `</tr>`;
  }).join("");
  body.querySelectorAll("button[data-dl]").forEach((button) => {
    button.addEventListener("click", () => downloadsAction(button.dataset.dl, parseInt(button.dataset.id, 10)));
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
  ["torrent-magnet", "torrent-path", "torrent-file", "torrent-add-magnet", "torrent-add-file"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.disabled = !available;
  });
  const items = (state.data && state.data.torrents) || [];
  const stats = (state.data && state.data.torrent_stats) || {};
  setText("torrent-stat-down", humanSpeed(stats.down_speed));
  setText("torrent-stat-up", humanSpeed(stats.up_speed));
  setText("torrent-stat-active", String(stats.active || 0));
  setText("torrent-stat-total", String(stats.total || 0));
  if (!items.length) {
    body.innerHTML = `<tr><td colspan="4" class="empty-cell">${esc(t("torrents.empty"))}</td></tr>`;
    return;
  }
  body.innerHTML = items.map((item) => {
    const status = item.status || "downloading";
    const progress = Math.round(Number(item.progress || 0) * 100);
    const statusText = t(TORRENT_STATUS_KEYS[status] || "torrents.status.downloading");
    const meta = [statusText, item.peers ? t("torrents.peers", { count: item.peers }) : "", item.error].filter(Boolean).join(" · ");
    const speed = status === "seeding" ? humanSpeed(item.up_speed) : (status === "downloading" ? humanSpeed(item.down_speed) : "—");
    const toggle = status === "paused"
      ? `<button type="button" class="btn small primary" data-tr="resume" data-id="${esc(item.id)}">▶</button>`
      : `<button type="button" class="btn small" data-tr="pause" data-id="${esc(item.id)}">⏸</button>`;
    return `<tr>` +
      `<td class="dl-name"><span class="dl-icon">⚡</span><div><strong>${esc(item.name)}</strong><small>${esc(meta)}</small></div></td>` +
      `<td class="dl-progress"><div class="progress"><span style="width:${progress}%"></span></div><small>${esc(humanSize(item.received))} / ${esc(humanSize(item.total))}</small></td>` +
      `<td class="dl-speed">${esc(speed)}</td>` +
      `<td class="dl-actions"><div class="inline">${toggle}` +
      `<button type="button" class="btn small" data-tr="remove" data-id="${esc(item.id)}">🗑</button></div></td>` +
      `</tr>`;
  }).join("");
  body.querySelectorAll("button[data-tr]").forEach((button) => {
    button.addEventListener("click", () => torrentAction(button.dataset.tr, button.dataset.id));
  });
}

async function torrentAction(action, id) {
  try {
    await api("/api/torrents/" + action, { method: "POST", body: { id } });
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
  } else if (section === "actions") {
    renderActions();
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
  startApp().catch(() => showLogin());
});
