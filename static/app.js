/* Onchain Sonar - SPA vanilla (tanpa dependensi, tanpa build). Routing berbasis hash. Kamus bahasa: i18n.js */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const view = $("#view");
let IDR = 18254, timer = null, lastTopId = 0;

/* ---------- util ---------- */
function sigTitle(e) {
  const t = String(e.title).replace(/&amp;/g, "&"), d = e.detail || {};
  if (LANG === "en" && d.source === "meme_new" && d.liquidity != null && d.ticker) {
    const fl = (d.flags || []).length ? " — flags: " + d.flags.join(", ") : "";
    return `New meme ${d.ticker}: liquidity $${Math.round(d.liquidity).toLocaleString("en-US")}, ${d.buys ?? "?"} buys / ${d.sells ?? "?"} sells in 1h${fl}`;
  }
  if (LANG === "en" && d.source === "gmgn_cluster") return `Smart money cluster ${d.ticker}: ${d.wallets} wallets bought $${Number(d.total_usd).toLocaleString("en-US")} in ${d.minutes} min`;
  if (LANG === "en" && e.kind === "DEV" && d.pct != null) {
    const verb = { SNIPER_EXIT: "sniper/bundle wallets EXITED", DEV_SELL: "SOLD", DEV_SPLIT: "SPLIT across wallets", DEV_MOVE: "MOVED" }[e.type] || String(e.type || "MOVED").replace(/^DEV_/, "");
    const left = d.left != null ? ` (remaining ${Number(d.left).toFixed(2)}%)` : "";
    return e.type === "SNIPER_EXIT" ? `Snipers/bundle ${e.coin || ""}: ${Number(d.pct).toFixed(2)}% of supply released${left}` : `Dev ${verb} ${Number(d.pct).toFixed(2)}% of supply${left}${e.coin ? " · " + e.coin : ""}`;
  }
  return t;
}
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const short = (a, n = 4) => !a ? "—" : a.length > 12 ? a.slice(0, n + 2) + "…" + a.slice(-n) : a;
function compact(v) { const a = Math.abs(v); for (const [l, s] of [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]]) if (a >= l) return (v / l).toFixed(2) + s; return a >= 100 ? v.toFixed(0) : v.toFixed(2); }
const usd = v => v == null ? "—" : (v < 0 ? "-$" : "$") + compact(Math.abs(v));
function idr(v) {
  if (v == null) return "—"; const x = Math.abs(v) * IDR, sg = v < 0 ? "-" : "";
  const en = LANG === "en";
  for (const [l, s] of (en ? [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]] : [[1e12, " T"], [1e9, " M"], [1e6, " jt"], [1e3, " rb"]]))
    if (x >= l) { const n = (x / l).toFixed(1); return sg + "Rp " + (en ? n : n.replace(".", ",")) + s; }
  return sg + "Rp " + Math.round(x).toLocaleString(en ? "en-US" : "id-ID");
}
const money = (v, cls = "") => `<span class="usd ${cls}">${usd(v)}</span><span class="idr">≈ ${idr(v)}</span>`;
const pnlc = v => v > 0 ? "pos" : v < 0 ? "neg" : "";
function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  const U = k => " " + T(k);
  if (s < 60) return Math.floor(s) + U("u.s"); if (s < 3600) return Math.floor(s / 60) + U("u.m");
  if (s < 86400) return Math.floor(s / 3600) + U("u.h"); return Math.floor(s / 86400) + U("u.d");
}
const dur = s => { s = Math.round(s); const U = k => " " + T(k); if (s < 60) return s + U("u.s"); if (s < 3600) return Math.floor(s / 60) + U("u.m") + (s % 60 ? " " + s % 60 + U("u.s") : ""); if (s < 86400) return Math.floor(s / 3600) + U("u.h") + (Math.floor(s % 3600 / 60) ? " " + Math.floor(s % 3600 / 60) + U("u.m") : ""); return Math.floor(s / 86400) + U("u.d"); };
const utc = ts => new Date(ts * 1000).toISOString().replace("T", " ").slice(0, 19) + " UTC";
const num = (v, d = 4) => { if (v == null) return "—"; const a = Math.abs(v); if (a >= 1e9) return (v / 1e9).toFixed(2) + "B"; if (a >= 1e6) return (v / 1e6).toFixed(2) + "M"; if (a >= 1e3) return v.toLocaleString("en-US", { maximumFractionDigits: 2 }); return Number(v.toPrecision(d)).toString(); };
const px = v => v == null ? "—" : Number(v.toPrecision(6)).toLocaleString("en-US", { maximumFractionDigits: 6 });
const gradeBadge = q => (!q || q.score == null)
  ? `<span class="badge b-g0" title="${esc(T("q.few"))}">—</span>`
  : `<span class="badge b-g${esc(q.grade)}" title="${esc(T("wh.scoretip"))}">${Math.round(q.score)} · ${esc(q.grade)}</span>`;
const fmtSpan = d => d == null ? "—" : d < 1 / 24 ? Math.max(1, Math.round(d * 1440)) + " " + T("u.m") : d < 1 ? (d * 24).toFixed(1) + " " + T("u.h") : T("q.d", d.toFixed(1));
const pct = (v, d = 2) => v == null ? "—" : (v >= 0 ? "+" : "") + v.toFixed(d) + "%";
const nameOf = w => w.label || w.display_name || w.owner || short(w.address, 4);
const CHAINS = { 101: "Solana", 1: "Ethereum", 8453: "Base", 10: "Optimism", 42161: "Arbitrum", 56: "BNB Chain", 137: "Polygon", 43114: "Avalanche" };
const typeLbl = x => I18N[LANG]["type." + x] || x;
function toast(msg, bad) { const t = $("#toast"); t.textContent = msg; t.className = "toast show" + (bad ? " bad" : ""); clearTimeout(t._h); t._h = setTimeout(() => t.className = "toast", 3200); }
async function api(path, opt = {}) {
  const o = { method: opt.method || "GET", headers: {} };
  if (opt.body !== undefined) { o.body = JSON.stringify(opt.body); o.headers["Content-Type"] = "application/json"; }
  else if (o.method !== "GET") o.headers["Content-Type"] = "application/json";
  const r = await fetch(path, o); const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || "HTTP " + r.status);
  return j;
}
const ICON = {
  terminal: '<path d="M6 4v3M6 17v3M4 7h4v10H4zM12 2v4M12 14v6M10 6h4v8h-4zM18 6v3M18 19v1M16 9h4v10h-4z"/>',
  intel: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  home: '<path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  whale: '<path d="M2 14c0-4 4-8 10-8 3 0 5 1 6 3l4-2-1 5c0 4-4 7-9 7-6 0-10-2-10-5z"/><circle cx="9" cy="12" r=".8" fill="currentColor"/>',
  signal: '<path d="M4 12a8 8 0 0 1 16 0M7.5 12a4.5 4.5 0 0 1 9 0"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/><path d="M12 14v7"/>',
  buyers: '<path d="M4 20V10m6 10V4m6 16v-7m5 7H2"/>',
  scan: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5M8 11h6M11 8v6"/>',
  chart: '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
  sol: '<path d="M5 7h13l2 3H7zM5 14h13l2 3H7zM8 3h13l-2 3H6z"/>',
  meme: '<path d="M12 3c3 4 5 6 5 10a5 5 0 0 1-10 0c0-2 1-3 2-5 1 1 2 1 2 0 0-2 0-3 1-5z"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
};
const ico = n => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICON[n]}</svg>`;
/* Pop-up di atas halaman (dialog bawaan: Esc/klik latar menutup) */
function popup(titleHtml, bodyHtml) {
  document.querySelector("dialog.pop")?.remove();
  const d = document.createElement("dialog"); d.className = "pop";
  d.innerHTML = `<div class="pop-h"><h2>${titleHtml}</h2><button type="button" class="pop-x" aria-label="Close">&times;</button></div><div class="pop-b">${bodyHtml}</div>`;
  d.addEventListener("click", e => { if (e.target === d || e.target.closest(".pop-x")) d.close(); });
  d.addEventListener("close", () => d.remove());
  document.body.appendChild(d); d.showModal();
  return d;
}
const HOME_DATA = {};
/* Pelacak narasi: panel ringkas di Home; pencet panel -> lembar gaya iOS berisi semua narasi, pilih satu -> rincian koinnya (bisa kembali) */
async function narrFill(b) {
  if (!b.firstChild) b.innerHTML = `<div class="empty">…</div>`;
  try {
    const d = await api("/api/narratives");
    b._nr = d.narratives;
    if (!b._nrClick) { b._nrClick = true; b.addEventListener("click", () => sheetNarr(b._nr)); b.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sheetNarr(b._nr); } }); b.tabIndex = 0; b.setAttribute("role", "button"); b.classList.add("nr-open"); }
    const top = d.narratives.slice(0, 3);
    b.innerHTML = `<div class="nr-sum">${top.map(r => `<div class="nr-c"><span>${esc(r.name)}</span><b class="mono ${r.chg24 >= 0 ? "pos" : "neg"}">${pct(r.chg24)}</b></div>`).join("")}<div class="nr-all">${T("nr.all", d.narratives.length)} <i>›</i></div></div>`;
  } catch (e) { b.innerHTML = `<div class="err">${esc(e.message)}</div>`; }
}

const NAV = [["beranda", "home"], ["paus", "whale"], ["dompet", "buyers"], ["sinyal", "signal"], ["intel", "intel"], ["terminal", "terminal"]];
const NAV_MORE = [["pembeli", "buyers"], ["bedah", "scan"], ["meme", "meme"], ["solana", "sol"], ["backtest", "chart"]];   // menu ringkas: lima utama + "Lainnya"
const NAV_END = [["pengaturan", "gear"]];
const navLink = ([k, i]) => `<a href="#/${k}" data-k="${k}">${ico(i)}<span>${T("nav." + k)}</span></a>`;
function applyStatic() {
  document.documentElement.lang = LANG;
  const hh = (location.hash || "#/beranda").split("?")[0], moreOpen = NAV_MORE.some(([k]) => hh.startsWith("#/" + k));
  $("#nav").innerHTML = NAV.map(navLink).join("") + `<details class="nav-more"${moreOpen ? " open" : ""}><summary>${T("nav.more")}</summary>${NAV_MORE.map(navLink).join("")}</details>` + NAV_END.map(navLink).join("") +
    `<div class="switches"><div class="lang" role="group" aria-label="Language"><button data-l="id" class="${LANG === "id" ? "on" : ""}">ID</button><button data-l="en" class="${LANG === "en" ? "on" : ""}">EN</button></div>
    <div class="lang" role="group" aria-label="${T("theme.label")}"><button data-th="dark" title="${T("theme.dark")}" class="${THEME === "dark" ? "on" : ""}">☾</button><button data-th="light" title="${T("theme.light")}" class="${THEME === "light" ? "on" : ""}">☀</button></div></div>`;
  $("#nav").querySelectorAll("[data-l]").forEach(b => b.onclick = () => setLang(b.dataset.l));
  $("#nav").querySelectorAll("[data-th]").forEach(b => b.onclick = () => setTheme(b.dataset.th));
  $("#tag").textContent = T("side.tag"); $("#disc").textContent = T("side.disc");
  const h = (location.hash || "#/beranda").split("?")[0];
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("on", h.startsWith("#/" + a.dataset.k)));
}
let THEME = document.documentElement.dataset.theme === "light" ? "light" : "dark";
function setTheme(t) {
  if (t === THEME) return; THEME = t; document.documentElement.dataset.theme = t; try { localStorage.theme = t; } catch { }
  const m = document.querySelector('meta[name="theme-color"]'); if (m) m.content = t === "light" ? "#f3f6f4" : "#07090a";
  applyStatic();
}
function setLang(l) {
  if (l === LANG) return; LANG = l; try { localStorage.lang = l; } catch { }
  applyStatic(); statusChip(); route();
}
applyStatic();

function sparkline(series, key = "account_value") {
  if (!series || series.length < 2) return '<div class="empty">${T("chart.none")}</div>';
  const W = 700, H = 150, P = 10, v = series.map(p => p[key]), lo = Math.min(...v), hi = Math.max(...v), span = (hi - lo) || 1;
  const pts = v.map((y, i) => [P + i * (W - 2 * P) / (v.length - 1), H - P - (y - lo) / span * (H - 2 * P)]);
  const d = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  const up = v[v.length - 1] >= v[0], c = up ? "#22c55e" : "#ef4444", last = pts[pts.length - 1];
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${T("chart.aria")}">
  <defs><linearGradient id="sg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c}" stop-opacity=".35"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient>
  <filter id="gl"><feGaussianBlur stdDeviation="2.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
  <path d="${d} L${W - P} ${H} L${P} ${H} Z" fill="url(#sg)"/><path d="${d}" fill="none" stroke="${c}" stroke-width="2" filter="url(#gl)" vector-effect="non-scaling-stroke"/>
  <circle cx="${last[0]}" cy="${last[1]}" r="4" fill="${c}" filter="url(#gl)"/></svg>`;
}

/* ---------- router ---------- */
const routes = [
  [/^#\/beranda$/, pgBeranda], [/^#\/paus$/, pgPaus], [/^#\/paus\/(0x[0-9a-fA-F]{40})$/, pgPausDetail],
  [/^#\/dompet$/, pgDompet], [/^#\/sinyal$/, pgSinyal], [/^#\/pembeli$/, pgPembeli], [/^#\/pembeli\/(\d+)$/, pgToken],
  [/^#\/bedah(?:\/(0x[0-9a-fA-F]{40})(?:\/(\d+))?)?$/, pgBedah], [/^#\/backtest$/, pgBacktest], [/^#\/terminal(?:\/([A-Za-z0-9:_-]+))?$/, pgTerminal], [/^#\/intel(?:\/([a-z0-9]+)\/([A-Za-z0-9]+))?$/, pgIntel], [/^#\/meme$/, pgMeme], [/^#\/solana(?:\/([1-9A-HJ-NP-Za-km-z]{32,44}))?$/, pgSolana], [/^#\/pengaturan$/, pgSettings],
];
async function route() {
  clearInterval(timer); timer = null;
  const h = (location.hash || "#/beranda").split("?")[0];
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("on", h.startsWith("#/" + a.dataset.k)));
  for (const [rx, fn] of routes) { const m = h.match(rx); if (m) { try { await fn(...m.slice(1)); } catch (e) { view.innerHTML = `<div class="err">${T("err.load")}${esc(e.message)}</div>`; } window.scrollTo(0, 0); return; } }
  location.hash = "#/beranda";
}
addEventListener("hashchange", route);
async function statusChip() {
  try {
    const s = await api("/api/status"); IDR = s.idr_rate || IDR;
    const bad = s.workers.filter(w => w.last_error).length;
    const el = $("#stat-chip");
    if (s.demo) el.innerHTML = `<i class="dot warn"></i>${T("st.demo")}`;
    else el.innerHTML = `<i class="dot ${bad ? "warn" : ""}"></i>${s.workers.length} worker${bad ? " · " + bad + " " + T("st.error") : T("st.active")}`;
  } catch { $("#stat-chip").innerHTML = `<i class="dot off"></i>${T("st.down")}`; }
}
setInterval(statusChip, 15000); statusChip();

/* ---------- Beranda ---------- */
function evRow(e, isNew) {
  const w = e.label || e.display_name || short(e.address, 4);
  if (e.kind === "SIGNAL") return `<div class="ev ${isNew ? "new" : ""}"><span class="t">${ago(e.ts)}</span><span class="badge b-SIG">${T("ev.signal")}</span><div class="main">${evLogo(e)}<span class="sigtitle">${esc(sigTitle(e))}</span></div><span class="amt"><a href="#/sinyal">${T("ev.view")}</a></span></div>`;
  if (e.kind === "SOLW") return solTradeRow(e);
  if (e.kind === "EVMW") return `<div class="ev ${isNew ? "new" : ""}"><span class="t">${ago(e.ts)}</span><span class="badge b-${e.type === "IN" ? "LONG" : "SHORT"}">${e.type}</span><div class="main">${evLogo({ kind: "EVMW", coin: e.coin, detail: e.detail })}<b>${esc(e.coin)}</b> <span class="muted">${esc(e.title)}</span></div><div class="amt muted mono">${num(e.size)}</div></div>`;
  if (e.kind === "DEV") return `<div class="ev ${isNew ? "new" : ""}"><span class="t">${ago(e.ts)}</span><span class="badge b-gD">${T("ev.dev")}</span><div class="main">${evLogo(e)}<span class="sigtitle">${esc(sigTitle(e))}</span></div><span class="amt"><a href="${e.detail.mint ? "#/solana/" + e.detail.mint : "#/pembeli/" + e.detail.token_id}">${T("ev.view")}</a></span></div>`;
  return `<div class="ev ${isNew ? "new" : ""}"><span class="t">${ago(e.ts)}</span><span class="badge b-${e.type}">${typeLbl(e.type)}</span>
  <div class="main">${evLogo(e)}<b>${esc(e.coin)}</b> <span class="badge b-${e.side}">${e.side}</span> <span class="w">· <a href="#/paus/${e.address}">${esc(w)}</a></span><div class="muted mono" style="font-size:11px">entry ${px(e.entry_px)} · ${num(e.leverage, 2)}x · liq ${px(e.liq_px)} · uPnL <span class="${pnlc(e.upnl)}">${usd(e.upnl)}</span></div></div>
  <div class="amt">${money(e.notional)}</div></div>`;
}
function consBars(rows) {
  if (!rows.length) return `<div class="empty">${T("cons.empty")}</div>`;
  return '<div class="cons">' + rows.map(r => {
    const net = r.net_usd, side = net >= 0 ? "LONG" : "SHORT";
    return `<div class="r"><span class="coin">${tkLogo("hl", r.coin, r.coin, 18)}${esc(r.coin)}</span><div><div class="bar" title="long ${usd(r.long_usd)} / short ${usd(r.short_usd)} · ${T("cons.w", r.w_long_pct)}"><i style="width:${r.w_long_pct}%"></i></div>
    <div class="meta"><span class="${net >= 0 ? "pos" : "neg"}">NET ${side} ${usd(Math.abs(net))} <span class="muted">(≈ ${idr(Math.abs(net))})</span></span><span>${r.n_long}L / ${r.n_short}S · ${T("cons.w", r.w_long_pct)}</span></div></div></div>`;
  }).join("") + "</div>";
}
async function pgBeranda() {
  let ws = null; const cache = {};
  const draw = async (first) => {
    const [d, heat, risky, cmd, conf] = await Promise.all([api("/api/overview"), api("/api/heat").catch(() => null), api("/api/intel/search?q=").catch(() => ({ results: [] })), api("/api/command").catch(() => null), api("/api/confluence").catch(() => null)]); IDR = d.idr_rate || IDR; const s = d.stats;
    const topId = d.events.length ? Math.max(...d.events.map(e => e.id)) : 0;
    const tiles = [[T("home.watched"), s.watched, T("home.bots", s.bots)], [T("home.value"), usd(s.account_value), "≈ " + idr(s.account_value)],
      [T("home.openpos"), s.open_positions, T("home.notional", usd(s.open_notional))], [T("home.ev24"), s.events_24h, T("home.ev24s")], [T("home.sig24"), s.signals_24h, T("home.sig24s")]];
    cache.tiles = `<div class="tiles">${tiles.map(t => `<div class="tile"><div class="k">${t[0]}</div><div class="v">${t[1]}</div><div class="s">${t[2]}</div></div>`).join("")}</div>`;
    HOME_DATA.cmd = cmd; HOME_DATA.conf = conf; HOME_DATA.risky = risky.results.slice(0, 8);
    cache.cmd = cmd ? commandBody(cmd) : `<div class="empty">—</div>`;
    cache.conf = conf ? confluenceBody(conf) : `<div class="empty">—</div>`;
    cache.heat = heat ? heatBody(heat) : `<div class="empty">—</div>`;
    cache.risky = riskyBody(risky.results.slice(0, 8));
    cache.feed = d.events.length ? `<div class="feed">${d.events.map(e => evRow(e, !first && e.id > lastTopId)).join("")}</div>` : `<div class="empty">${T("home.nofeed")}</div>`;
    cache.cons = consBars(d.consensus) + `<p class="muted" style="font-size:11.5px;margin:14px 0 0">${T("cons.note")}</p>`;
    if (first) {
      view.innerHTML = `<div class="head"><div><h1>${T("home.title")}</h1><p class="sub">${T("home.sub")}</p></div><span class="chip"><i class="dot"></i>${T("home.live")}</span></div><div id="ws_home"></div>`;
      const mk = (id, title, size, hidden) => ({ id, title, size, hidden, render: b => { b.innerHTML = cache[id] || ""; } });
      ws = workspace($("#ws_home"), "home", [mk("cmd", () => T("cc.title"), 12), mk("conf", () => T("cf.title"), 12), { id: "narr", size: 12, title: () => T("nr.title"), render: b => narrFill(b) }, mk("tiles", () => T("home.stats"), 12), mk("heat", () => T("heat.title"), 6, true), mk("risky", () => T("home.risky"), 6, true),
        mk("feed", () => T("home.feed"), 8, true), mk("cons", () => `${T("home.cons")} <span class="mono">${T("home.nobot")}</span>`, 4, true)]);
      $("#ws_home").addEventListener("click", e => {                 // pencet panel -> lembar daftar dulu, lalu rincian per item (gaya iOS)
        if (e.target.closest(".ws-h")) return;
        const id = e.target.closest(".ws-p")?.dataset.id, f = { cmd: () => sheetCmd(HOME_DATA.cmd), conf: () => sheetConf(HOME_DATA.conf), risky: () => sheetRisky(HOME_DATA.risky) }[id];
        if (f && !document.body.classList.contains("cap")) { e.preventDefault(); e.stopPropagation(); f(); }
      }, true);
      $("#ws_home").addEventListener("click", e => { const tr = e.target.closest("tr.click[data-h]"); if (tr) location.hash = tr.dataset.h; });
    } else { for (const id of Object.keys(cache)) ws.set(id, cache[id]); const nb = ws.body("narr"); if (nb) narrFill(nb); }
    lastTopId = topId;
  };
  await draw(true);
  timer = setInterval(() => draw(false).catch(() => { }), 5000);
}

/* ---------- Paus ---------- */
async function pgPaus() {
  const lbq = window._lbq || "";
  const [{ whales }, { focus }, lbl, ntl] = await Promise.all([api("/api/whales"), api("/api/focus"), api("/api/labels?q=" + encodeURIComponent(lbq)), api("/api/notes?kind=wallet").catch(() => ({ notes: [] }))]);
  const nmap = new Map(ntl.notes.map(n => [n.subject.toLowerCase(), n])), alltags = [...new Set(ntl.notes.flatMap(n => n.tags))].sort(), wtag = window._wtag || "";
  const fset = new Set(focus.map(f => f.address.toLowerCase()));
  const hide = localStorage.hideBots === "1";
  const rows = whales.filter(w => !(hide && w.is_bot) && (!wtag || (nmap.get(w.address.toLowerCase()) || { tags: [] }).tags.includes(wtag)));
  view.innerHTML = `<div class="head"><div><h1>${T("wh.title")}</h1><p class="sub">${T("wh.sub", whales.length)}</p></div>
    <div class="row" style="align-items:center"><select id="wt" style="max-width:170px"><option value="">${T("nt.alltags")}</option>${alltags.map(t => `<option value="${esc(t)}" ${t === wtag ? "selected" : ""}>#${esc(t)}</option>`).join("")}</select>
      <a class="btn ghost sm" href="/api/export/wallets?fmt=csv" download>${T("nt.csv")}</a><a class="btn ghost sm" href="/api/export/wallets?fmt=md" download>${T("nt.md")}</a>
      <label class="toggle"><input type="checkbox" id="hb" ${hide ? "checked" : ""}> ${T("wh.hide")}</label></div></div>
    <div class="card" style="margin-bottom:16px"><h2>${T("lb.title")} <span class="mono">${lbl.total}</span></h2><p class="muted" style="margin:4px 0 10px;font-size:12.5px">${T("lb.sub")}</p>
    <textarea id="lb_t" class="mono" rows="3" placeholder="0xabc…, Wintermute, mm&#10;So1ana…, Some Fund, fund"></textarea>
    <div class="row" style="margin-top:8px"><button class="btn" id="lb_imp">${T("lb.import")}</button><input id="lb_q" placeholder="${T("lb.search")}" value="${esc(lbq)}"></div>
    <div class="chips" style="margin-top:10px">${lbl.labels.slice(0, 14).map(l => `<span class="badge ${l.source === "derived" ? "b-rendah" : "b-done"}" title="${esc(l.address)} · ${esc(l.source)}">${esc(l.name)} <span class="muted">${esc(l.kind)}</span> <a href="#" data-lr="${l.address}">✕</a></span>`).join("") || `<span class="muted">${T("lb.empty")}</span>`}</div></div>
    <div class="card" style="margin-bottom:16px"><h2>${T("fc.title")} <span class="mono">${focus.length}</span></h2><p class="muted" style="margin:4px 0 10px;font-size:12.5px">${T("fc.sub")}</p>
    <form id="fcf" class="row"><div style="flex:3 1 320px"><input class="mono" id="fc_a" placeholder="0x… / Solana address" required></div><div><input id="fc_l" placeholder="${T("fc.label")}"></div><button class="btn" type="submit">${T("fc.add")}</button></form>
    <div class="chips" style="margin-top:10px">${focus.map(f => `<span class="badge b-done">⭐ ${esc(f.label || short(f.address, 5))} <span class="muted">${f.kind === "s" ? "SOL" : "HL"}</span> <a href="#" data-fr="${f.address}" title="${T("fc.rm")}">✕</a></span>`).join("") || `<span class="muted">${T("fc.empty")}</span>`}</div></div>
    <div class="card"><div class="tw"><table><thead><tr><th>${T("wh.wallet")}</th><th class="r">${T("wh.value")}</th><th class="r">${T("wh.wk")}</th><th class="r">${T("wh.mo")}</th><th class="r">${T("wh.pos")}</th><th>${T("wh.top")}</th><th title="${esc(T("wh.scoretip"))}">${T("wh.score")}</th><th>${T("wh.status")}</th><th>${T("nt.col")}</th></tr></thead><tbody>
    ${rows.map(w => `<tr class="click" data-a="${w.address}"><td><b>${fset.has(w.address.toLowerCase()) ? "⭐ " : ""}${esc(nameOf(w))}</b><div class="addr">${short(w.address, 5)}</div></td><td class="r">${money(w.account_value)}</td>
    <td class="r ${pnlc(w.week_pnl)}">${money(w.week_pnl)}</td><td class="r ${pnlc(w.month_pnl)}">${money(w.month_pnl)}</td>
    <td class="r mono">${w.n_positions}<div class="muted" style="font-size:11px">${usd(w.notional)}</div></td>
    <td><div class="chips">${w.top_positions.map(p => `<span class="badge b-${p.side}">${esc(p.coin)}</span>`).join("")}</div></td>
    <td>${gradeBadge(w.quality)}</td><td>${w.is_bot ? `<span class="badge b-bot" title="${esc(w.bot_reason)}">bot/MM</span>` : `<span class="badge b-done">${T("wh.human")}</span>`}${w.source === "manual" ? ` <span class="badge b-rendah">${T("wh.manual")}</span>` : ""}</td><td>${noteBadge(nmap.get(w.address.toLowerCase()))}</td></tr>`).join("") || `<tr><td colspan="9"><div class="empty">${T("wh.empty")}</div></td></tr>`}
    </tbody></table></div></div>`;
  $("#hb").onchange = e => { localStorage.hideBots = e.target.checked ? "1" : "0"; pgPaus(); };
  $("#wt").onchange = e => { window._wtag = e.target.value; pgPaus(); };
  $("#lb_imp").onclick = async () => { try { const r = await api("/api/labels/import", { method: "POST", body: { text: $("#lb_t").value } }); toast(T("lb.done", r.added, r.skipped), r.added === 0); pgPaus(); } catch (x) { toast(x.message, true); } };
  $("#lb_q").onchange = e => { window._lbq = e.target.value.trim(); pgPaus(); };
  view.querySelectorAll("[data-lr]").forEach(a => a.onclick = async e => { e.preventDefault(); await api("/api/labels/" + a.dataset.lr, { method: "DELETE" }); pgPaus(); });
  $("#fcf").onsubmit = async e => { e.preventDefault(); try { await api("/api/focus", { method: "POST", body: { address: $("#fc_a").value.trim(), label: $("#fc_l").value } }); toast(T("fc.added")); pgPaus(); } catch (x) { toast(x.message, true); } };
  view.querySelectorAll("[data-fr]").forEach(a => a.onclick = async e => { e.preventDefault(); await api("/api/focus/" + a.dataset.fr, { method: "DELETE" }); pgPaus(); });
  view.querySelectorAll("tr.click").forEach(tr => tr.onclick = () => location.hash = "#/paus/" + tr.dataset.a);
}
async function pgPausDetail(addr) {
  const d = await api("/api/whales/" + addr), w = d.wallet, s = d.series;
  const delta = s.length > 1 ? s[s.length - 1].account_value - s[0].account_value : 0;
  view.innerHTML = `<div class="head"><div><a href="#/paus" class="muted">${T("wd.back")}</a><h1 style="margin-top:6px">${esc(nameOf(w))} ${w.is_bot ? '<span class="badge b-bot">bot/MM</span>' : ""}</h1><div class="hero-addr">${w.address} <button class="btn ghost sm" id="cp">${T("wd.copy")}</button></div>${w.is_bot ? `<p class="sub">${T("wd.reason")}${esc(w.bot_reason)}</p>` : ""}</div>
    <a class="btn ghost" href="#/bedah/${w.address}/1">${T("wd.story")}</a></div>
    <div class="grid g5"><div class="card tile"><div class="k">${T("wh.value")}</div><div class="v">${usd(w.account_value)}</div><div class="s">≈ ${idr(w.account_value)}</div></div>
    <div class="card tile"><div class="k">${T("wh.wk")}</div><div class="v ${pnlc(w.week_pnl)}">${usd(w.week_pnl)}</div><div class="s">≈ ${idr(w.week_pnl)}</div></div>
    <div class="card tile"><div class="k">${T("wh.mo")}</div><div class="v ${pnlc(w.month_pnl)}">${usd(w.month_pnl)}</div><div class="s">≈ ${idr(w.month_pnl)}</div></div>
    <div class="card tile"><div class="k">${T("wd.all")}</div><div class="v ${pnlc(w.alltime_pnl)}">${usd(w.alltime_pnl)}</div><div class="s">≈ ${idr(w.alltime_pnl)}</div></div>
    <div class="card tile"><div class="k">${T("wd.vlm")}</div><div class="v">${usd(w.month_vlm)}</div><div class="s">≈ ${idr(w.month_vlm)}</div></div></div>
    ${qualityCard(d.quality)}
    <div id="pf_box" style="margin-top:16px"></div>
    <div id="nt_box" style="margin-top:16px"></div>
    <div class="card glow" style="margin-top:16px"><h2>${T("wd.hist")} <span class="mono ${pnlc(delta)}">${delta >= 0 ? "+" : ""}${usd(delta)}</span></h2>${sparkline(s)}</div>
    <div class="card" style="margin-top:16px"><h2>${T("wd.open")} <span class="mono">${d.positions.length}</span></h2><div class="tw"><table><thead><tr><th>${T("wd.coin")}</th><th>${T("wd.side")}</th><th class="r">${T("wd.size")}</th><th class="r">Notional</th><th class="r">Entry</th><th class="r">Lev</th><th class="r">${T("wd.liq")}</th><th class="r">uPnL</th></tr></thead><tbody>
    ${d.positions.map(p => `<tr><td>${tkLogo("hl", p.coin, p.coin, 18)}<b class="mono">${esc(p.coin)}</b></td><td><span class="badge b-${p.side}">${p.side}</span></td><td class="r num">${num(Math.abs(p.szi))}</td><td class="r">${money(p.position_value)}</td><td class="r num">${px(p.entry_px)}</td><td class="r num">${num(p.leverage, 2)}x <span class="muted">${esc(p.lev_type)}</span></td><td class="r num">${px(p.liq_px)}</td><td class="r ${pnlc(p.upnl)}">${money(p.upnl)}</td></tr>`).join("") || `<tr><td colspan="8"><div class="empty">${T("wd.nopos")}</div></td></tr>`}</tbody></table></div></div>
    <div class="card" style="margin-top:16px"><h2>${T("wd.events")}</h2><div class="feed">${d.events.length ? d.events.map(e => evRow(e)).join("") : `<div class="empty">${T("wd.noev")}</div>`}</div></div>`;
  $("#cp").onclick = () => navigator.clipboard?.writeText(w.address).then(() => toast(T("wd.copied")));
  profileCard($("#pf_box"), w.address, d.quality);
  notesCard($("#nt_box"), "wallet", w.address);
}

function qualityCard(q) {
  if (!q) return `<div class="card" style="margin-top:16px"><h2>${T("q.title")}</h2><p class="muted">${T("q.wait")}</p></div>`;
  if (q.score == null) return `<div class="card" style="margin-top:16px"><h2>${T("q.title")} ${gradeBadge(q)}</h2><p class="muted">${T("q.few")} · ${T("q.trades")}: ${q.n_trades}</p></div>`;
  const cell = (k, v) => `<div><div class="k">${T(k)}</div><div class="v">${v}</div></div>`, dt = q.detail || {};
  return `<div class="card" style="margin-top:16px"><h2>${T("q.title")} ${gradeBadge(q)}</h2><div class="qgrid">
    ${cell("q.score", q.score.toFixed(0) + " / 100")}${cell("q.trades", q.n_trades)}${cell("q.wr", (q.win_rate * 100).toFixed(0) + "%")}
    ${cell("q.pf", q.detail && q.detail.pf_robust != null ? q.detail.pf_robust.toFixed(2) : "—")}${cell("q.days", (q.pos_day_share * 100).toFixed(0) + "%")}
    ${cell("q.luck", (q.top_win_share * 100).toFixed(0) + "%")}
    ${cell("q.dd", `${(q.max_dd_pct * 100).toFixed(1)}%${dt.dd_vs_gain != null ? ` <span class="muted" style="font-size:11px">· ${T("q.ddgain", dt.dd_vs_gain.toFixed(2))}</span>` : ""}`)}
    ${cell("q.pnl", `<span class="${pnlc(q.total_pnl)}">${usd(q.total_pnl)}</span>`)}
    <div title="${esc(T("q.spantip"))}"><div class="k">${T("q.span")}</div><div class="v">${fmtSpan(q.span_days)}</div></div>
    ${cell("q.hist", dt.hist_days != null ? T("q.d", dt.hist_days) : "—")}${cell("q.freq", dt.trades_per_day != null ? Math.round(dt.trades_per_day).toLocaleString("en-US") : "—")}
    ${cell("q.confidence", Math.round((dt.confidence || 0) * 100) + "%")}</div>
    ${dt.hft ? `<p class="neg" style="font-size:12px;margin:10px 0 0">${T("q.hft")}</p>` : ""}${dt.arb_like ? `<p class="neg" style="font-size:12px;margin:10px 0 0">${T("q.arb")}</p>` : ""}
    ${q.span_days < 1 && dt.dd_source === "portfolio" ? `<p class="muted" style="font-size:11.5px;margin:10px 0 0">${T("q.short")}</p>` : ""}
    <p class="muted" style="font-size:11.5px;margin:10px 0 0">${dt.dd_source ? T("q.src." + dt.dd_source) + ". " : ""}${T("q.note")}</p></div>`;
}

/* Hasil sinyal meme: harga diukur ulang +1j/+6j/+24j; sel baru bermakna bila sampel cukup */
function outcomesBody(d) {
  if (!d.tracked) return `<div class="empty">${T("oc.none")}</div>`;
  const G = [["all", T("oc.all")], ["clean", T("oc.clean")], ["flagged", T("oc.flagged")], ["spike", T("oc.spike")], ["sedang", T("oc.med")], ["rendah", T("oc.low")]];
  const cell = st => !st || !st.n ? `<td class="muted">—</td>` : st.n < d.min_sample ? `<td class="muted" title="${T("oc.few", st.n)}">n=${st.n}</td>`
    : `<td><b class="mono ${st.up_pct >= 50 ? "pos" : "neg"}">${st.up_pct}%</b> <span class="muted mono">${T("oc.up")}</span><div class="muted mono" style="font-size:11.5px">${T("oc.med2")} ${pct(st.median, 1)} · ${T("oc.rug")} ${st.rug_pct}%</div></td>`;
  return `<p class="muted" style="margin:0 0 10px">${T("oc.tracked", d.tracked)}</p><div class="tw"><table><thead><tr><th></th><th>+1h</th><th>+6h</th><th>+24h</th></tr></thead><tbody>${G.map(([k, l]) => `<tr><td><b>${l}</b></td>${["1", "6", "24"].map(h => cell(d.groups[k][h])).join("")}</tr>`).join("")}</tbody></table></div>
    <p class="muted" style="font-size:11.5px;margin:10px 0 0">${T("oc.note", d.min_sample)}</p>`;
}

/* ---------- Dompet: Dev / Bot / Smart money / Whale dipisah dan diberi alasan ---------- */
let WL_CAT = null, WL_PLAT = "all", WL_WIN = "30d";
async function pgDompet() {
  const d = await api("/api/wallet-groups?limit=100");
  const order = ["rank", "smart", "whale", "dev", "bot"];
  if (!WL_CAT || !order.includes(WL_CAT)) WL_CAT = "rank";
  const icon = { rank: "🏆", dev: "👨‍💻", bot: "🤖", smart: "🧠", whale: "🐋" };
  let rk = null;
  const rankCount = () => rk ? Object.values(rk.counts).reduce((a, b) => a + b, 0) : "…";
  const loadRank = async () => { rk = await api(`/api/rank?platform=${WL_PLAT}&window=${WL_WIN}&limit=100`); };
  const rankTable = () => {
    if (!rk) return `<div class="empty">…</div>`;
    const plats = [["all", T("rk.all")], ...Object.entries(rk.platforms).map(([k, v]) => [k, v])], wins = [["7d", "7D"], ["30d", "30D"], ["all", T("pf.all")]];
    const bar = `<div class="wl-filters"><div class="ws-tabs">${plats.map(([k, l]) => `<button class="ws-tab ${k === WL_PLAT ? "on" : ""}" data-pl="${k}" type="button">${esc(l)}${k !== "all" ? ` <span class="mono">${rk.counts[k] ?? 0}</span>` : ""}</button>`).join("")}</div>
      <div class="ws-tabs">${wins.map(([k, l]) => `<button class="ws-tab ${k === WL_WIN ? "on" : ""}" data-wn="${k}" type="button">${l}</button>`).join("")}</div></div>`;
    const rows = rk.rows.length ? `<div class="tw"><table><thead><tr><th>#</th><th>${T("wl.wallet")}</th><th>${T("rk.platform")}</th><th class="r">${T("rk.profit")} ${WL_WIN === "all" ? T("pf.all") : WL_WIN.toUpperCase()}</th><th class="r">${T("pf.equity")}</th><th>${T("rk.where")}</th><th></th></tr></thead><tbody>${rk.rows.map(r =>
      `<tr class="click" ${r.href ? `data-h="${esc(r.href)}"` : ""}><td class="mono">${r.rank}</td><td>${r.name ? `<b>${esc(r.name)}</b><div class="addr">${esc(short(r.address, 5))}</div>` : `<b class="mono">${esc(short(r.address, 5))}</b>`}</td><td><span class="badge b-tinggi">${esc(r.platform_name)}</span></td><td class="r mono ${r.pnl >= 0 ? "pos" : "neg"}">${usd(r.pnl)}</td><td class="r mono">${r.equity == null ? "—" : usd(r.equity)}</td><td>${r.coins.length ? r.coins.map(c => `<span class="chip">${esc(c)}</span>`).join(" ") : `<span class="muted">${esc(r.platform_name)}</span>`}</td><td class="r">${r.tracked ? `<span class="muted">✓ ${T("rk.tracked")}</span>` : `<button class="btn ghost sm" data-track="${esc(r.address)}" data-pl="${r.platform}" type="button">+ ${T("rk.track")}</button>`}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("rk.empty")}</div>`;
    return `${bar}${rows}<p class="muted" style="font-size:11.5px;margin:12px 0 0">${T("rk.note")}</p>`;
  };
  const draw = () => {
    const isRank = WL_CAT === "rank", rows = isRank ? [] : d.groups[WL_CAT];
    view.innerHTML = `<div class="head"><div><h1>${T("wl.title")}</h1><p class="sub">${T("wl.sub")}</p></div></div>
    <div class="wl-cats wl-5">${order.map(c => `<button type="button" class="wl-cat wl-${c} ${c === WL_CAT ? "on" : ""}" data-c="${c}"><span class="wl-i">${icon[c]}</span><b>${T("wl." + c)}</b><span class="wl-n mono">${c === "rank" ? rankCount() : d.counts[c]}</span><small>${T("wl.d_" + c)}</small></button>`).join("")}</div>
    <div class="card wl-list"><h2>${icon[WL_CAT]} ${T("wl." + WL_CAT)}</h2>${isRank ? rankTable() : rows.length ? `<div class="tw"><table><thead><tr><th>${T("wl.wallet")}</th><th>${T("wl.chain")}</th><th>${T("wl.why")}</th><th>${T("wl.addr")}</th></tr></thead><tbody>${rows.map(r =>
      `<tr class="click" ${r.href ? `data-h="${esc(r.href)}"` : ""}><td>${r.name ? `<b>${esc(r.name)}</b><div class="addr">${esc(short(r.address, 5))}</div>` : `<b class="mono">${esc(short(r.address, 5))}</b>`}</td><td>${esc(r.chain)}</td><td>${esc(r.reason)}</td><td class="mono wl-addr">${esc(r.address)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("wl.empty")}</div>`}
      ${isRank ? "" : `<p class="muted" style="font-size:11.5px;margin:12px 0 0">${T("wl.note")}</p>`}</div>`;
    view.querySelectorAll(".wl-cat").forEach(b => b.onclick = async () => { WL_CAT = b.dataset.c; if (WL_CAT === "rank" && !rk) await loadRank(); draw(); });
    view.querySelectorAll("[data-pl]:not([data-track])").forEach(b => b.onclick = async () => { WL_PLAT = b.dataset.pl; await loadRank(); draw(); });
    view.querySelectorAll("[data-wn]").forEach(b => b.onclick = async () => { WL_WIN = b.dataset.wn; await loadRank(); draw(); });
    view.querySelectorAll("[data-track]").forEach(b => b.onclick = async e => {
      e.stopPropagation();
      try { await api(b.dataset.pl.startsWith("solana") ? "/api/sol/wallets" : "/api/wallets", { method: "POST", body: JSON.stringify({ address: b.dataset.track }) }); toast(T("rk.added")); await loadRank(); draw(); } catch (err) { toast(err.message); }
    });
    evmCard();
  };
  const evmCard = async () => {
    const host = document.createElement("div"); host.id = "evm_box"; host.style.marginTop = "16px"; view.appendChild(host);
    const load = async () => {
      let r; try { r = await api("/api/evm/wallets"); } catch (e) { host.innerHTML = `<div class="card"><h2>${T("evm.title")}</h2><div class="err">${esc(e.message)}</div></div>`; return; }
      host.innerHTML = `<div class="card"><h2>${T("evm.title")} <span class="mono">${r.wallets.length}</span></h2><p class="muted" style="margin:0 0 10px">${T("evm.sub")}</p>
        <form id="evm_form" class="evm-form"><input id="evm_in" placeholder="${T("evm.ph")}" autocomplete="off" required><select id="evm_ch"><option value="1">Ethereum</option><option value="8453">Base</option></select><input id="evm_lb" placeholder="${T("evm.label")}" maxlength="60"><button class="btn" type="submit">${T("evm.add")}</button></form><div id="evm_msg" class="muted" style="font-size:12px;margin:6px 0"></div>
        ${r.wallets.length ? `<div class="tw"><table><thead><tr><th>${T("wl.wallet")}</th><th>${T("wl.chain")}</th><th>${T("wl.addr")}</th><th></th></tr></thead><tbody>${r.wallets.map(w => `<tr><td><b>${esc(w.name || short(w.address, 5))}</b></td><td>${w.chain === 8453 ? "Base" : "Ethereum"}</td><td class="mono wl-addr">${esc(w.address)}</td><td class="r"><button class="btn ghost sm" data-del="${esc(w.address)}" type="button">×</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("evm.none")}</div>`}
        ${r.transfers.length ? `<h3 style="margin:16px 0 8px">${T("evm.recent")}</h3><div class="feed">${r.transfers.map(e => evRow(e)).join("")}</div>` : ""}</div>`;
      $("#evm_form").onsubmit = async ev => {
        ev.preventDefault(); const msg = $("#evm_msg"); msg.textContent = "…";
        try { const out = await api("/api/evm/wallets", { method: "POST", body: JSON.stringify({ address: $("#evm_in").value, chain: +$("#evm_ch").value, label: $("#evm_lb").value }) }); msg.textContent = ""; toast(`${T("evm.added")} ${out.name || short(out.address, 5)}`); load(); }
        catch (e) { msg.textContent = e.message; }
      };
      host.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => { await api("/api/evm/wallets/" + b.dataset.del, { method: "DELETE" }); load(); });
    };
    load();
  };
  await loadRank();
  draw();
}

/* ---------- Sinyal ---------- */
const srcLbl = x => I18N[LANG]["src." + x] || x, confLbl = x => I18N[LANG]["conf." + x] || x;
async function pgSinyal() {
  const { signals } = await api("/api/signals");
  view.innerHTML = `<div class="head"><div><h1>${T("sig.title")}</h1><p class="sub">${T("sig.sub")}</p></div></div>
  <div class="card" id="oc_card"><h2>${T("oc.title")}</h2><div id="oc_body" class="muted">…</div></div>
  <div class="card glow">${signals.length ? signals.map(s => {
    const evm = s.contract && /^0x[0-9a-f]{40}$/i.test(s.contract) && /^\d+$/.test(s.chain || "");
    return `<div class="sig"><div><span class="tk">${esc(s.ticker || "?")}</span> <span class="muted">${esc(s.name || "")}</span> <span class="badge b-${esc(s.confidence)}">${T("sig.conf")} ${esc(confLbl(s.confidence))}</span>
    <div class="ttl">${esc(s.title)}</div><div class="ct">${esc(srcLbl(s.source))} · ${T("sig.ago", ago(s.ts))}${s.chain ? " · " + T("sig.chain") + " " + esc(CHAINS[s.chain] || s.chain) : ""}${s.contract ? "<br>" + esc(s.contract) : ""}</div>${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer" style="font-size:12px">${T("sig.open")}</a>` : ""}</div>
    <div>${evm ? `<button class="btn sm" data-add="${esc(s.contract)}" data-chain="${esc(s.chain)}">${T("sig.find")}</button>` : s.chain === "101" && s.contract ? `<button class="btn sm" data-sol="${esc(s.contract)}">${T("sol.scan")}</button>` : ""}</div></div>`;
  }).join("") : `<div class="empty">${T("sig.empty")}</div>`}</div>`;
  api("/api/meme/outcomes").then(d => { const b = $("#oc_body"); if (b) b.innerHTML = outcomesBody(d); }).catch(() => { const b = $("#oc_body"); if (b) b.textContent = "—"; });
  view.querySelectorAll("[data-sol]").forEach(b => b.onclick = async () => {
    try { await api("/api/sol/tokens", { method: "POST", body: { mint: b.dataset.sol } }); location.hash = "#/solana/" + b.dataset.sol; } catch (e) { toast(e.message, true); }
  });
  view.querySelectorAll("[data-add]").forEach(b => b.onclick = async () => {
    try { const r = await api("/api/tokens", { method: "POST", body: { chain_id: +b.dataset.chain, contract: b.dataset.add } }); location.hash = "#/pembeli/" + r.token.id; }
    catch (e) { toast(e.message, true); }
  });
}

/* ---------- Pembeli Awal ---------- */
async function pgPembeli() {
  const { tokens } = await api("/api/tokens"), { devs } = await api("/api/devs");
  view.innerHTML = `<div class="head"><div><h1>${T("pb.title")}</h1><p class="sub">${T("pb.sub")}</p></div></div>
  <div class="card glow"><h2>${T("pb.add")}</h2><form id="tf" class="row"><div><label>${T("pb.chain")}</label><select id="ch">${Object.entries(CHAINS).map(([k, v]) => `<option value="${k}">${v} (${k})</option>`).join("")}</select></div>
  <div style="flex:3 1 320px"><label>${T("pb.contract")}</label><input class="mono" id="ct" placeholder="0x…" required pattern="0x[0-9a-fA-F]{40}"></div><button class="btn">${T("pb.scan")}</button></form></div>
  <div class="card" style="margin-top:16px"><h2>${T("devw.title")}</h2><p class="muted" style="margin:4px 0 10px">${T("devw.sub")}</p><form id="dvf" class="row"><div style="flex:3 1 320px"><input class="mono" id="dv_a" placeholder="0x…" required pattern="0x[0-9a-fA-F]{40}"></div><div><input id="dv_l" placeholder="${T("devw.label")}"></div><button class="btn sm">${T("devw.add")}</button></form>
  ${devs.length ? `<div class="tw" style="margin-top:10px"><table><tbody>${devs.map(x => `<tr><td class="addr">${esc(x.address)}</td><td>${esc(x.label)}</td><td class="r"><button class="btn danger sm" data-dd="${x.address}">${T("devw.rm")}</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("devw.empty")}</div>`}</div>
  <div class="card" style="margin-top:16px"><h2>${T("pb.watched")}</h2>${tokens.length ? `<div class="tw"><table><thead><tr><th>${T("pb.token")}</th><th>${T("pb.chain")}</th><th>${T("pb.contractc")}</th><th>Status</th><th>${T("dev.risk")}</th><th class="r">${T("pb.buyers")}</th><th></th></tr></thead><tbody>${tokens.map(t => `<tr class="click" data-id="${t.id}"><td><b class="mono">${esc(t.symbol || "?")}</b> <span class="muted">${esc(t.name)}</span></td><td>${esc(CHAINS[t.chain_id] || t.chain_id)}</td><td class="addr">${short(t.contract, 6)}</td><td><span class="badge b-${t.status}">${t.status}</span>${t.error ? `<div class="neg" style="font-size:11px">${esc(t.error)}</div>` : ""}</td><td>${t.dev_level ? `<span class="badge b-${t.dev_level === "high" ? "gD" : t.dev_level === "medium" ? "gC" : "gA"}">${T("dev.lvl." + t.dev_level)} · ${Math.round(t.dev_risk)}</span>` : '<span class="muted">—</span>'}</td><td class="r mono">${t.n_buyers}</td><td class="r"><button class="btn danger sm" data-del="${t.id}">${T("pb.del")}</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("pb.empty")}</div>`}</div>`;
  $("#dvf").onsubmit = async e => { e.preventDefault(); try { await api("/api/devs", { method: "POST", body: { address: $("#dv_a").value.trim(), label: $("#dv_l").value } }); toast(T("devw.added")); pgPembeli(); } catch (x) { toast(x.message, true); } };
  view.querySelectorAll("[data-dd]").forEach(b => b.onclick = async () => { if (confirm(T("devw.rmq"))) { await api("/api/devs/" + b.dataset.dd, { method: "DELETE" }); pgPembeli(); } });
  $("#tf").onsubmit = async e => { e.preventDefault(); try { const r = await api("/api/tokens", { method: "POST", body: { chain_id: +$("#ch").value, contract: $("#ct").value.trim() } }); location.hash = "#/pembeli/" + r.token.id; } catch (x) { toast(x.message, true); } };
  view.querySelectorAll("tr.click").forEach(tr => tr.onclick = e => { if (!e.target.closest("[data-del]")) location.hash = "#/pembeli/" + tr.dataset.id; });
  view.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => { if (confirm(T("pb.confirm"))) { await api("/api/tokens/" + b.dataset.del, { method: "DELETE" }); pgPembeli(); } });
}
function devCard(dv, t) {
  if (!dv) return `<div class="card" style="margin-bottom:16px"><h2>${T("dev.title")}</h2><p class="muted">${T("dev.none")}</p></div>`;
  const s = dv.summary, lv = esc(dv.level), badge = `<span class="badge b-${lv === "high" ? "gD" : lv === "medium" ? "gC" : "gA"}">${T("dev.lvl." + lv)} · ${s.risk}</span>`;
  const cell = (k, v) => `<div><div class="k">${T(k)}</div><div class="v">${v}</div></div>`, p = v => (v || 0).toFixed(2) + "%";
  const kind = k => I18N[LANG]["dev.k." + k] || k, rel = r => I18N[LANG]["dev.rel." + r] || r;
  return `<div class="card glow" style="margin-bottom:16px"><h2>${T("dev.title")} ${badge}</h2>
    <p class="muted" style="margin:6px 0 0">${T("dev.deployer")}: <span class="mono">${esc(dv.deployer)}</span></p>
    <div class="qgrid">${cell("dev.score", s.risk + " / 100")}${cell("dev.linked", s.n_linked)}${cell("dev.held", p(s.held_pct))}${cell("dev.sold", `<span class="${s.sold_pct > 0 ? "neg" : ""}">${p(s.sold_pct)}</span>`)}
      ${cell("dev.moved", p(s.moved_pct))}${cell("dev.lp", p(s.lp_pct))}${cell("dev.pulled", p(s.pulled_pct))}${cell("dev.insiders", s.insiders)}</div>
    ${s.approx ? `<p class="muted" style="font-size:11.5px">${T("dev.approx")}</p>` : ""}${s.gap ? `<p class="neg" style="font-size:11.5px">${T("dev.gap")}</p>` : ""}
    <div class="grid g2" style="margin-top:14px"><div><h2>${T("dev.walletstitle")}</h2><div class="tw"><table><thead><tr><th>${T("wh.wallet")}</th><th></th><th class="r">${T("dev.hop")}</th><th class="r">${T("dev.held")}</th><th class="r">${T("dev.out")}</th></tr></thead><tbody>
      ${dv.wallets.map(w => `<tr><td><a class="addr" href="#/bedah/${w.address}/${t.chain_id}?c=${t.contract}">${short(w.address, 5)}</a></td><td><span class="badge b-rendah">${esc(rel(w.rel))}</span></td><td class="r mono">${w.hop}</td><td class="r mono">${p(w.held_pct)}</td><td class="r mono ${w.out_pct > 0 ? "neg" : ""}">${p(w.out_pct)}</td></tr>`).join("")}</tbody></table></div></div>
      <div><h2>${T("dev.exits")}</h2><div class="tw"><table><thead><tr><th>${T("bt.when")}</th><th></th><th class="r">%</th><th>→</th></tr></thead><tbody>
      ${dv.exits.map(e => `<tr><td class="muted">${ago(e.ts)}</td><td><span class="badge b-${e.kind === "sell_dex" || e.kind === "moved_out" ? "gD" : e.kind === "split" || e.kind === "pool_in" ? "gC" : "g0"}">${esc(kind(e.kind))}</span></td><td class="r mono">${p(e.pct)}</td><td class="addr">${short(e.to, 4)}</td></tr>`).join("") || `<tr><td colspan="4" class="muted">—</td></tr>`}</tbody></table></div></div></div>
    <p class="muted" style="font-size:11.5px;margin:12px 0 0">${T("dev.note")}</p></div>`;
}
async function pgToken(id) {
  const draw = async () => {
    const d = await api("/api/tokens/" + id), t = d.token, sym = t.symbol || "TOKEN";
    const busy = t.status === "pending" || t.status === "scanning";
    view.innerHTML = `<div class="head"><div><a href="#/pembeli" class="muted">${T("tk.back")}</a><h1 style="margin-top:6px">${esc(sym)} <span class="badge b-${t.status}">${t.status}</span></h1>
      <div class="hero-addr">${esc(t.contract)} · ${esc(CHAINS[t.chain_id] || t.chain_id)}</div><p class="sub">${t.launch_ts ? T("tk.launch") + utc(t.launch_ts) + " · " + T("tk.supply") + " " + num(+t.total_supply) : T("tk.wait")}</p></div><button class="btn ghost" id="rs">${T("tk.rescan")}</button></div>
      ${t.error ? `<div class="err">${esc(t.error)}</div>` : ""}${busy ? `<div class="empty">${T("tk.busy")}</div>` : ""}
      ${devCard(d.dev, t)}
      ${d.clusters.length ? `<div class="card glow" style="margin-bottom:16px"><h2>${T("tk.clusters")} <span class="mono">${d.clusters.length}</span></h2>${d.clusters.map(c => `<div class="cluster"><span class="cpill">${T("tk.cluster")} ${c.id}</span> <span class="muted">${T("tk.fundedby")}</span> <span class="mono pos">${short(c.funder, 6)}</span> <span class="muted">${T("tk.wallets", c.wallets.length)}</span> <b class="mono">${c.total_pct.toFixed(2)}%</b> <span class="muted">${T("tk.supplyw")}</span>${c.hub ? ` <span class="badge b-sedang">${T("tk.hub")}</span>` : ""}<div class="cw">${c.wallets.map(w => `<a class="addr" href="#/bedah/${w}/${t.chain_id}?c=${t.contract}">${short(w, 5)}</a>`).join("")}</div></div>`).join("")}</div>` : ""}
      ${d.buyers.length ? `<div class="card"><h2>${T("tk.rank")} <span class="mono">${T("tk.score")}</span></h2><div class="tw"><table><thead><tr><th>#</th><th>${T("wh.wallet")}</th><th class="r">${T("tk.pct")}</th><th class="r">${T("tk.amount")}</th><th>${T("tk.buy")}</th><th>${T("tk.fund", esc(sym))}</th><th>${T("tk.clustercol")}</th></tr></thead><tbody>
      ${d.buyers.map(b => { const f = b.funding; return `<tr><td class="mono">${b.rank}</td><td><a class="addr" href="#/bedah/${b.wallet}/${t.chain_id}?c=${t.contract}">${short(b.wallet, 6)}</a>${b.dev_rel ? ` <span class="badge b-gD" title="${esc(I18N[LANG]["dev.rel." + b.dev_rel] || b.dev_rel)}">${T("dev.linkedbadge")}</span>` : ""}</td><td class="r mono"><span class="pct" style="width:${Math.min(60, b.pct_supply * 18)}px"></span>${b.pct_supply.toFixed(2)}%</td><td class="r num">${num(b.amount)}</td><td class="mono">+${dur(b.secs_after_launch)}<div class="muted" style="font-size:11px">${utc(b.first_buy_ts)}</div></td>
      <td>${f ? `<span class="pos mono">${num(f.amount)} ${esc(f.symbol === "NATIVE" ? "ETH" : f.symbol)}</span> <span class="muted">${T("tk.fundfrom")}</span> <span class="addr">${short(f.source, 4)}</span><div class="mono" style="font-size:11.5px">${T("tk.fundline", esc(sym))} <b class="pos">${dur(f.delta_secs)}</b></div>` : `<span class="muted">${T("tk.nofund")}</span>`}</td><td>${b.cluster ? `<span class="cpill">${b.cluster}</span>` : ""}</td></tr>`; }).join("")}</tbody></table></div></div>` : ""}`;
    $("#rs").onclick = async () => { await api(`/api/tokens/${id}/scan`, { method: "POST", body: {} }); toast(T("tk.rescanned")); draw(); };
    return busy;
  };
  if (await draw()) timer = setInterval(async () => { if (!(await draw())) { clearInterval(timer); timer = null; } }, 2500);
}

/* ---------- Bedah ---------- */
const bedahOpts = () => Object.entries(CHAINS).map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
async function pgBedah(addr, chain) {
  const qs = new URLSearchParams((location.hash.split("?")[1] || "")); const contract = qs.get("c") || "";
  view.innerHTML = `<div class="head"><div><h1>${T("bd.title")}</h1><p class="sub">${T("bd.sub")}</p></div></div>
  <div class="card" style="margin-bottom:16px"><form id="bf" class="row"><div><label>${T("pb.chain")}</label><select id="bch">${bedahOpts()}</select></div><div style="flex:3 1 320px"><label>${T("bd.addr")}</label><input class="mono" id="ba" value="${esc(addr || "")}" placeholder="0x…" required pattern="0x[0-9a-fA-F]{40}"></div><button class="btn">${T("bd.go")}</button></form></div><div id="story"></div>`;
  $("#bch").value = chain || "1";
  $("#bf").onsubmit = e => { e.preventDefault(); location.hash = `#/bedah/${$("#ba").value.trim()}/${$("#bch").value}`; };
  if (!addr) { $("#story").innerHTML = `<div class="empty">${T("bd.hint")}</div>`; return; }
  $("#story").innerHTML = `<div class="empty">${T("bd.loading")}</div>`;
  let s;
  try { s = await api(`/api/bedah?address=${addr}&chain=${chain || 1}${contract ? "&contract=" + contract : ""}&lang=${LANG}`); } catch (e) { $("#story").innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
  if (s.empty) { $("#story").innerHTML = `<div class="empty">${esc(s.headline)}</div>${hlBlock(s.hl)}`; return; }
  const t = s.token, f = s.funding, buy = s.steps.find(x => x.kind === "buy"), sells = s.steps.filter(x => x.kind === "sell");
  const nat = s.native_symbol || "ETH";
  $("#story").innerHTML = `<div class="card story fadein"><div class="kicker">${T("bd.kicker")} · ${esc(CHAINS[s.chain_id] || s.chain_id)}</div>
    <div class="bigts">${esc(s.big_ts_label)}</div>
    <div class="headline">${esc(s.headline).replace(new RegExp("^(.*?)(" + T("bd.sep").replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")(.*)$"), "<em>$1</em>$2<em>$3</em>")}</div>
    <div class="flow">
      <div class="node ${f ? "" : "dim"}"><div class="nk">${T("bd.source")}</div><div class="nv">${f ? short(f.source, 6) : T("tk.nofund")}</div></div>
      <div class="arrow"><div class="lab">${f ? num(f.amount) + " " + esc(f.symbol) : "?"}</div><div class="ln"></div><div class="dl">${f ? usd(f.usd) + " · ≈ " + idr(f.usd) : ""}</div></div>
      <div class="node"><div class="nk">${T("bd.wallet")}</div><div class="nv">${short(s.address, 6)}</div></div>
      <div class="arrow"><div class="lab">${buy ? esc(buy.amount_label) : ""}</div><div class="ln"></div><div class="dl">${buy && buy.delta_secs != null ? T("bd.in") + " " + dur(buy.delta_secs) : ""}${buy && buy.usd ? "<br>" + usd(buy.usd) + " · ≈ " + idr(buy.usd) : ""}</div></div>
      <div class="node"><div class="nk">${T("bd.token")}</div><div class="nv">${esc(t.symbol)}<div class="muted" style="font-size:11px;font-weight:400">${esc(t.name)}</div></div></div></div>
    <div class="grid g5" style="margin-bottom:22px;position:relative">
      <div class="card tile"><div class="k">${T("bd.cost")}</div><div class="v">${usd(t.cost_usd)}</div><div class="s">≈ ${idr(t.cost_usd)}</div></div>
      <div class="card tile"><div class="k">${T("bd.bought")}</div><div class="v">${num(t.bought)}</div><div class="s">${t.pct_supply ? T("bd.pctsup", t.pct_supply.toFixed(2)) : esc(t.symbol)}</div></div>
      <div class="card tile"><div class="k">${T("bd.sold")}</div><div class="v">${num(t.sold)}</div><div class="s">${T("bd.txs", sells.length)}</div></div>
      <div class="card tile"><div class="k">${T("bd.held")}</div><div class="v">${num(t.held)}</div><div class="s">${T("bd.pctbuy", t.bought ? (t.held / t.bought * 100).toFixed(0) : 0)}</div></div>
      <div class="card tile"><div class="k">${T("bd.pnl")}</div><div class="v ${s.pnl ? pnlc(s.pnl.realized_usd) : ""}">${s.pnl ? usd(s.pnl.realized_usd) : "—"}</div><div class="s">${s.pnl ? "≈ " + idr(s.pnl.realized_usd) : T("bd.nopnl")}</div></div></div>
    <ul class="tl" style="position:relative">${s.steps.map(x => `<li class="${x.kind}"><div class="tt">${x.ts ? utc(x.ts) : T("bd.unknownts")}</div><div class="th">${esc(x.title)}${x.usd ? ` <span class="muted mono" style="font-weight:400">· ${usd(x.usd)} (≈ ${idr(x.usd)})</span>` : ""}</div><div class="muted">${esc(x.text)}</div></li>`).join("")}</ul>
    <p class="muted" style="font-size:11.5px;position:relative;margin:6px 0 0">${T("bd.price", nat, usd(s.native_usd))}</p></div>
    ${s.other_tokens.length ? `<div class="card" style="margin-top:16px"><h2>${T("bd.other")}</h2>${s.other_tokens.map(o => `<span class="badge b-rendah" style="margin-right:6px">${esc(o.symbol)}</span>`).join("")}</div>` : ""}${hlBlock(s.hl)}`;
}
function hlBlock(h) {
  if (!h) return "";
  return `<div class="card" style="margin-top:16px"><h2>${T("bd.hl")}</h2><p>${T("bd.hlt", `<b class="mono">${usd(h.wallet.account_value)}</b>`, h.positions.length)} <a href="#/paus/${h.wallet.address}">${T("bd.detail")}</a></p></div>`;
}

/* ---------- Solana ---------- */
const solscan = (kind, v) => `https://solscan.io/${kind}/${encodeURIComponent(v)}`;
const SFLAG_CLS = { bundled_launch: "gD", bundle_heavy: "gD", bundle_linked: "gD", sniper_heavy: "gC", bundle_partial: "g0", mint_auth: "gD", freeze_auth: "gD", concentrated: "gC", creator_holds: "gC", no_holder_data: "g0", creator_unknown: "g0" };
const lvlCls = lv => lv === "high" ? "gD" : lv === "medium" ? "gC" : lv === "unknown" ? "g0" : "gA";
const lvlBadge = (lv, risk) => `<span class="badge b-${lvlCls(lv)}">${T("dev.lvl." + lv)} · ${Math.round(risk)}</span>`;
async function pgSolana(mint) {
  if (mint) return pgSolToken(mint);
  const draw = async () => {
    const [{ tokens }, { wallets, trades }] = await Promise.all([api("/api/sol/tokens"), api("/api/sol/wallets")]);
    view.innerHTML = `<div class="head"><div><h1>${T("sol.title")}</h1><p class="sub">${T("sol.sub")}</p></div></div>
    <div class="card glow"><h2>${T("sol.addmint")}</h2><form id="smf" class="row"><div style="flex:3 1 320px"><label>${T("sol.mint")}</label><input class="mono" id="sm" required pattern="[1-9A-HJ-NP-Za-km-z]{32,44}" placeholder="…"></div><button class="btn">${T("sol.scan")}</button></form></div>
    <div class="card" style="margin-top:16px"><h2>${T("sol.tokens")}</h2>${tokens.length ? `<div class="tw"><table><thead><tr><th>${T("pb.token")}</th><th>Status</th><th>${T("sol.col.risk")}</th><th class="r">${T("sol.col.creator")}</th><th class="r">${T("sol.col.top10")}</th><th>${T("meme.flags")}</th><th></th></tr></thead><tbody>
      ${tokens.map(t => `<tr class="click" data-m="${t.mint}"><td>${tkLogo("tok", "solana/" + t.mint, t.symbol, 24)}<b class="mono">${esc(t.symbol || "?")}</b> <span class="muted">${esc(t.name)}</span><div class="addr">${short(t.mint, 6)}</div></td>
        <td><span class="badge b-${esc(t.status)}">${esc(t.status)}</span>${t.error ? `<div class="neg" style="font-size:11px">${esc(t.error)}</div>` : ""}</td>
        <td>${t.level ? lvlBadge(t.level, t.risk) : '<span class="muted">—</span>'}</td><td class="r mono">${t.creator_held_pct == null ? "—" : t.creator_held_pct.toFixed(2) + "%"}</td><td class="r mono">${t.top10_ex_pool_pct == null ? "—" : t.top10_ex_pool_pct.toFixed(1) + "%"}</td>
        <td><div class="chips">${t.flags.map(f => `<span class="badge b-${SFLAG_CLS[f] || "g0"}">${esc(T("sflag." + f))}</span>`).join("")}</div></td>
        <td class="r"><button class="btn danger sm" data-del="${t.mint}">${T("sol.rm")}</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("sol.empty")}</div>`}</div>
    <div class="card" style="margin-top:16px"><h2>${T("sol.wallets")}</h2><p class="muted" style="margin:4px 0 10px">${T("sol.wsub")}</p>
      <form id="swf" class="row"><div style="flex:3 1 320px"><label>${T("sol.waddr")}</label><input class="mono" id="sw" required pattern="[1-9A-HJ-NP-Za-km-z]{32,44}"></div><div><label>${T("sol.wlabel")}</label><input id="swl"></div><button class="btn sm">${T("sol.wadd")}</button></form>
      ${wallets.length ? `<div class="tw" style="margin-top:10px"><table><tbody>${wallets.map(w => `<tr><td class="addr"><a href="${solscan("account", w.address)}" target="_blank" rel="noopener noreferrer">${esc(w.address)}</a></td><td>${esc(w.label)}</td><td class="r"><button class="btn danger sm" data-dw="${w.address}">${T("sol.rm")}</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty" style="margin-top:10px">${T("sol.wempty")}</div>`}</div>
    <div class="card" style="margin-top:16px"><h2>${T("sol.trades")}</h2><div class="feed">${trades.length ? trades.map(e => solTradeRow(e)).join("") : `<div class="empty">${T("sol.tradesempty")}</div>`}</div></div>`;
    $("#smf").onsubmit = async e => { e.preventDefault(); try { await api("/api/sol/tokens", { method: "POST", body: { mint: $("#sm").value.trim() } }); toast(T("sol.queued")); draw(); } catch (x) { toast(x.message, true); } };
    $("#swf").onsubmit = async e => { e.preventDefault(); try { await api("/api/sol/wallets", { method: "POST", body: { address: $("#sw").value.trim(), label: $("#swl").value } }); toast(T("sol.wadded")); draw(); } catch (x) { toast(x.message, true); } };
    view.querySelectorAll("tr.click").forEach(tr => tr.onclick = e => { if (!e.target.closest("[data-del]")) location.hash = "#/solana/" + tr.dataset.m; });
    view.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => { if (confirm(T("sol.tokq"))) { await api("/api/sol/tokens/" + b.dataset.del, { method: "DELETE" }); draw(); } });
    view.querySelectorAll("[data-dw]").forEach(b => b.onclick = async () => { if (confirm(T("sol.wrmq"))) { await api("/api/sol/wallets/" + b.dataset.dw, { method: "DELETE" }); draw(); } });
  };
  await draw();
  timer = setInterval(() => { if (!document.activeElement || !["INPUT"].includes(document.activeElement.tagName)) draw().catch(() => { }); }, 15000);
}
function solTradeRow(e) {
  const d = e.detail || {};
  return `<div class="ev"><span class="t">${ago(e.ts)}</span><span class="badge b-${esc(e.type)}">${esc(typeLbl(e.type))}</span>
    <div class="main"><b>${esc(e.coin)}</b> <span class="w">· ${esc(d.label || short(e.address, 4))}</span><div class="muted mono" style="font-size:11px">${d.sig ? `<a href="${solscan("tx", d.sig)}" target="_blank" rel="noopener noreferrer">tx ↗</a> · ` : ""}${d.mint ? `<a href="#/solana/${d.mint}">${short(d.mint, 5)}</a>` : ""}</div></div>
    <div class="amt">${e.notional == null ? '<span class="muted">—</span>' : money(e.notional)}</div></div>`;
}
function bundleCard(t) {
  const b = t.bundle || {};
  if (!b.slot0) return `<div class="card" style="margin-top:16px"><h2>${T("sol.bundle")}</h2><p class="muted">${T("sol.b.none")}</p></div>`;
  const cell = (k, v) => `<div><div class="k">${T(k)}</div><div class="v">${v}</div></div>`, p = v => (v || 0).toFixed(2) + "%";
  const fund = {}; Object.entries((t.links || {}).funders || {}).forEach(([f, ws]) => ws.forEach(w => { fund[w] = f; }));
  const role = r => I18N[LANG]["sol.role." + r] || r;
  return `<div class="card" style="margin-top:16px"><h2>${T("sol.bundle")} ${b.n_bundle >= 3 && b.bundle_pct >= 5 ? `<span class="badge b-gD">${T("sflag.bundled_launch")}</span>` : ""}</h2>
    <div class="qgrid">${cell("sol.b.n", b.n_bundle)}${cell("sol.b.pct", `<span class="${b.bundle_pct >= 10 ? "neg" : ""}">${p(b.bundle_pct)}</span>`)}${cell("sol.b.same", b.same_slot_n)}${cell("sol.b.snipers", b.n_snipers)}
      ${cell("sol.b.sniperpct", p(b.sniper_pct))}${cell("sol.b.devbuy", p(b.dev_buy_pct))}${cell("sol.b.linked", (t.links || {}).linked_groups || 0)}${cell("sol.clusterheld", p(t.cluster_held_pct))}</div>
    <div class="grid g2" style="margin-top:14px"><div><h2>${T("sol.bundle")}</h2><div class="tw"><table><thead><tr><th>${T("sol.owner")}</th><th></th><th class="r">%</th><th class="r">${T("sol.slot")}</th><th>${T("sol.funder")}</th></tr></thead><tbody>
      ${b.wallets.map(w => `<tr><td><a class="addr" href="${solscan("account", w.owner)}" target="_blank" rel="noopener noreferrer">${short(w.owner, 5)}</a></td><td><span class="badge b-${w.kind === "bundle" ? "gD" : "gC"}">${esc(I18N[LANG]["sol.kind." + w.kind] || w.kind)}</span></td><td class="r mono">${w.pct.toFixed(2)}%</td><td class="r mono">${w.gap}</td><td class="addr">${fund[w.owner] ? (fund[w.owner] === t.creator ? `<span class="badge b-gD">${T("sol.role.creator")}</span>` : short(fund[w.owner], 4)) : "—"}</td></tr>`).join("")}</tbody></table></div></div>
      <div><h2>${T("sol.cluster")}</h2><div class="tw"><table><thead><tr><th>${T("sol.owner")}</th><th></th><th class="r">${T("sol.held")}</th></tr></thead><tbody>
      ${t.cluster.map(w => `<tr><td><a class="addr" href="${solscan("account", w.owner)}" target="_blank" rel="noopener noreferrer">${short(w.owner, 5)}</a></td><td><span class="badge b-${w.role === "creator" ? "gD" : w.role === "bundle_linked" ? "gC" : "g0"}">${esc(role(w.role))}</span></td><td class="r mono">${w.held_pct == null ? "—" : w.held_pct.toFixed(2) + "%"}</td></tr>`).join("")}</tbody></table></div></div></div>
    <p class="muted" style="font-size:11.5px;margin:12px 0 0">${T("sol.bnote")}</p></div>`;
}
async function pgSolToken(mint) {
  const draw = async () => {
    const t = await api("/api/sol/tokens/" + mint), pl = t.pool;
    const cell = (k, v) => `<div><div class="k">${T(k)}</div><div class="v">${v}</div></div>`, p = v => v == null ? "—" : v.toFixed(2) + "%";
    const auth = a => a ? `<span class="neg">${T("sol.active")}</span> <span class="addr">${short(a, 4)}</span>` : `<span class="pos">${T("sol.renounced")}</span>`;
    const busy = t.status === "pending" || t.status === "scanning";
    view.innerHTML = `<div class="head"><div><a href="#/solana" class="muted">${T("sol.back")}</a><h1 style="margin-top:6px">${esc(t.symbol || "?")} <span class="badge b-${esc(t.status)}">${esc(t.status)}</span> ${t.level ? lvlBadge(t.level, t.risk) : ""}</h1>
      <div class="hero-addr"><a href="${solscan("token", t.mint)}" target="_blank" rel="noopener noreferrer">${esc(t.mint)}</a></div><p class="sub">${esc(t.name || "")}${pl ? ` · ${esc(pl.dex)} · ${usd(pl.liquidity)} · FDV ${usd(pl.fdv)}` : ""}</p></div><button class="btn ghost" id="rs">${T("sol.rescan")}</button></div>
      ${t.error ? `<div class="err">${esc(t.error)}</div>` : ""}${busy ? `<div class="empty">${T("tk.busy")}</div>` : ""}
      ${t.status === "done" ? `<div class="card glow"><h2>${T("sol.safety")}</h2><div class="qgrid">
        ${cell("sol.mintauth", auth(t.mint_auth))}${cell("sol.freezeauth", auth(t.freeze_auth))}${cell("sol.supply", num(t.supply))}
        ${cell("sol.creator", t.creator ? `<a class="addr" href="${solscan("account", t.creator)}" target="_blank" rel="noopener noreferrer">${short(t.creator, 5)}</a>` : `<span class="muted">${T("sol.unknown")}</span>`)}
        ${cell("sol.creatorheld", p(t.creator_held_pct))}${cell("sol.peak", p(t.creator_peak_pct))}${cell("sol.top1", p(t.top1_pct))}${cell("sol.top5", p(t.top5_pct))}${cell("sol.top10", p(t.top10_pct))}${cell("sol.top10x", p(t.top10_ex_pool_pct))}</div>
        <div class="chips" style="margin-top:12px">${t.flags.map(f => `<span class="badge b-${SFLAG_CLS[f] || "g0"}">${esc(T("sflag." + f))}</span>`).join("")}</div>
        ${t.flags.includes("no_holder_data") ? `<p class="muted" style="font-size:12px">${T("sol.nodata")}</p>` : ""}</div>
      ${bundleCard(t)}
      <div class="card" style="margin-top:16px"><h2>${T("sol.holders")}</h2><div class="tw"><table><thead><tr><th>#</th><th>${T("sol.owner")}</th><th class="r">%</th></tr></thead><tbody>
        ${t.holders.map((h, i) => `<tr><td class="mono">${i + 1}</td><td><a class="addr" href="${solscan("account", h.owner)}" target="_blank" rel="noopener noreferrer">${short(h.owner, 6)}</a>${i === 0 && h.pct >= 30 ? ` <span class="badge b-g0">${T("sol.pooltag")}</span>` : ""}${h.owner === t.creator ? ` <span class="badge b-gD">${T("sol.creator")}</span>` : ""}</td><td class="r mono">${h.pct.toFixed(2)}%</td></tr>`).join("") || `<tr><td colspan="3" class="muted">—</td></tr>`}</tbody></table></div>
        <p class="muted" style="font-size:11.5px;margin:12px 0 0">${T("sol.note")}</p></div>` : ""}`;
    $("#rs").onclick = async () => { await api("/api/sol/tokens", { method: "POST", body: { mint } }); toast(T("sol.queued")); draw(); };
    return busy;
  };
  if (await draw()) timer = setInterval(async () => { if (!(await draw())) { clearInterval(timer); timer = null; } }, 3000);
}

/* ---------- Radar meme ---------- */
const NETCHAIN = { solana: 101, eth: 1, bsc: 56, base: 8453, arbitrum: 42161, optimism: 10, polygon_pos: 137, avax: 43114 };
const FLAG_CLS = { no_sells: "gD", fake_liq: "gD", dev_high: "gD", thin_liq: "gC", fdv_high: "gC", very_new: "g0" };
async function pgMeme() {
  let chain = ""; try { chain = localStorage.memeChain || ""; } catch { }
  const draw = async () => {
    const d = await api("/api/memes" + (chain ? "?chain=" + chain : ""));
    const opts = `<option value="">${T("meme.all")}</option>` + (d.networks || []).filter(n => NETCHAIN[n]).map(n => `<option value="${NETCHAIN[n]}" ${String(NETCHAIN[n]) === chain ? "selected" : ""}>${esc(CHAINS[NETCHAIN[n]] || n)}</option>`).join("");
    view.innerHTML = `<div class="head"><div><h1>${T("meme.title")}</h1><p class="sub">${T("meme.sub")}</p></div><div style="min-width:170px"><select id="mc">${opts}</select></div></div>
    <div class="card glow"><h2>${T("meme.count", d.pools.length)}</h2>${d.pools.length ? `<div class="tw"><table><thead><tr><th>${T("meme.token")}</th><th>${T("pb.chain")}</th><th class="r">${T("meme.age")}</th><th class="r">${T("meme.liq")}</th><th class="r">${T("meme.fdv")}</th><th class="r">${T("meme.vol")}</th><th class="r">${T("meme.tx")}</th><th class="r">${T("meme.chg")}</th><th>${T("meme.flags")}</th><th>${T("meme.dev")}</th><th></th></tr></thead><tbody>
      ${d.pools.map(p => `<tr><td>${tkLogo("tok", chainKey(p.chain_id) + "/" + p.token, p.symbol, 24)}<b class="mono">${esc(p.symbol)}</b> <span class="muted">${esc(p.name)}</span><div class="addr">${esc(p.dex)} · ${short(p.token, 5)}</div></td><td>${esc(CHAINS[p.chain_id] || p.chain_id)}</td>
        <td class="r muted">${p.created_ts ? ago(p.created_ts) : "—"}</td><td class="r mono">${usd(p.liquidity)}</td><td class="r mono">${usd(p.fdv)}</td><td class="r mono">${usd(p.vol24)}</td>
        <td class="r mono"><span class="pos">${p.buys_h1}</span>/<span class="neg">${p.sells_h1}</span></td><td class="r mono ${pnlc(p.chg_h1)}">${pct(p.chg_h1, 1)}</td>
        <td><div class="chips">${p.flags.map(f => `<span class="badge b-${FLAG_CLS[f] || "g0"}">${esc(T("flag." + f))}</span>`).join("") || '<span class="muted">—</span>'}</div></td>
        <td>${(() => { const sol = p.chain_id === 101, href = sol ? "#/solana/" + p.token : "#/pembeli/" + p.token_id, scanned = sol ? !!p.token_status : !!p.token_id;
          return p.dev_level ? `<a href="${href}"><span class="badge b-${lvlCls(p.dev_level)}">${T("dev.lvl." + p.dev_level)} · ${Math.round(p.dev_risk)}</span></a>` : scanned ? `<a href="${href}"><span class="badge b-${esc(p.token_status || "pending")}">${esc(p.token_status || "pending")}</span></a>` : '<span class="muted">—</span>'; })()}</td>
        <td class="r">${(p.chain_id === 101 ? p.token_status : p.token_id) ? "" : `<button class="btn sm" data-scan="${p.chain_id}:${p.token}">${T("meme.scan")}</button> `}<a href="${esc(p.dex_url)}" target="_blank" rel="noopener noreferrer" title="${esc(T("meme.open"))}">↗</a></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("meme.empty")}</div>`}</div>`;
    $("#mc").onchange = e => { chain = e.target.value; try { localStorage.memeChain = chain; } catch { } draw(); };
    view.querySelectorAll("[data-scan]").forEach(b => b.onclick = async () => {
      const [c, t] = b.dataset.scan.split(":");
      try { await (+c === 101 ? api("/api/sol/tokens", { method: "POST", body: { mint: t } }) : api("/api/tokens", { method: "POST", body: { chain_id: +c, contract: t } })); toast(T("meme.queued")); draw(); } catch (x) { toast(x.message, true); }
    });
  };
  await draw();
  timer = setInterval(() => draw().catch(() => { }), 30000);
}

/* ---------- Uji balik ---------- */
const btCell = x => x && x.n ? `<span class="${pnlc(x.avg)}">${pct(x.avg)}</span> <span class="muted">· ${(x.hit_rate * 100).toFixed(0)}% <small>(n=${x.n})</small></span>` : '<span class="muted">—</span>';
async function pgBacktest() {
  const bots = localStorage.btBots === "1";
  const d = await api("/api/backtest?bots=" + (bots ? 1 : 0)), hz = d.horizons;
  const head = `<th>${T("bt.hz")} →</th>`;
  const hzHead = hz.map(h => `<th class="r">${h}</th>`).join("");
  const rowsOf = (m, label) => Object.entries(m).map(([k, v]) => `<tr><td>${label(k)}</td><td class="r mono">${v.n_events}</td>${hz.map(h => `<td class="r">${btCell(v.h[h])}</td>`).join("")}</tr>`).join("");
  const small = d.overall[hz[1]].n < 30 && d.n_events ? `<p class="muted" style="font-size:12px">${T("bt.small")}</p>` : "";
  view.innerHTML = `<div class="head"><div><h1>${T("bt.title")}</h1><p class="sub">${T("bt.sub")}</p></div>
    <label class="toggle"><input type="checkbox" id="bb" ${bots ? "checked" : ""}> ${T("bt.bots")}</label></div>
  ${d.n_events ? `<div class="grid g5">${hz.map(h => { const o = d.overall[h]; return `<div class="card tile"><div class="k">${T("bt.overall")} · ${h}</div><div class="v ${pnlc(o.avg)}">${pct(o.avg)}</div><div class="s">${T("bt.hit")} ${o.hit_rate == null ? "—" : (o.hit_rate * 100).toFixed(0) + "%"} · n=${o.n} · ${T("bt.pending", d.pending[h])}</div></div>`; }).join("")}
    <div class="card tile"><div class="k">${T("bt.events", d.n_events)}</div><div class="v">${d.n_events}</div><div class="s">OPEN / INCREASE / FLIP</div></div></div>${small}
  <div class="card glow" style="margin-top:16px"><h2>${T("bt.grade")}</h2><div class="tw"><table><thead><tr><th>${T("q.grade")}</th><th class="r">${T("bt.events_col")}</th>${hzHead}</tr></thead><tbody>${rowsOf(d.by_grade, g => g === "?" ? "—" : `<span class="badge b-g${esc(g)}">${esc(g)}</span>`)}</tbody></table></div></div>
  <div class="card" style="margin-top:16px"><h2>${T("bt.type")}</h2><div class="tw"><table><thead><tr><th></th><th class="r">${T("bt.events_col")}</th>${hzHead}</tr></thead><tbody>${rowsOf(d.by_type, t => `<span class="badge b-${esc(t)}">${esc(typeLbl(t))}</span>`)}</tbody></table></div></div>
  <div class="card" style="margin-top:16px"><h2>${T("bt.whale")}</h2><div class="tw"><table><thead><tr><th>${T("wh.wallet")}</th><th>${T("wh.score")}</th><th class="r">${T("bt.events_col")}</th>${hzHead}</tr></thead><tbody>
    ${d.by_whale.map(w => `<tr><td><a href="#/paus/${w.address}">${esc(w.name || short(w.address, 5))}</a></td><td>${gradeBadge({ score: w.score, grade: w.grade })}</td><td class="r mono">${w.n_events}</td>${hz.map(h => `<td class="r">${btCell(w.h[h])}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div>
  <div class="card" style="margin-top:16px"><h2>${T("bt.recent")}</h2><div class="tw"><table><thead><tr><th>${T("bt.when")}</th><th>${T("wd.coin")}</th><th>${T("wd.side")}</th><th></th><th class="r">${T("bt.base")}</th>${hzHead}</tr></thead><tbody>
    ${d.recent.map(r => `<tr><td class="muted">${ago(r.ts)}</td><td><b class="mono">${esc(r.coin)}</b></td><td><span class="badge b-${esc(r.side)}">${esc(r.side)}</span></td><td><span class="badge b-${esc(r.type)}">${esc(typeLbl(r.type))}</span></td><td class="r num">${px(r.base_px)}</td>${["r_1h", "r_24h", "r_7d"].map(k => `<td class="r ${pnlc(r[k])}">${pct(r[k])}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div>`
  : `<div class="card"><div class="empty">${T("bt.empty")}</div></div>`}
  <p class="muted" style="font-size:11.5px;margin-top:14px">${T("bt.note")}</p>`;
  $("#bb").onchange = e => { try { localStorage.btBots = e.target.checked ? "1" : "0"; } catch { } pgBacktest(); };
}

/* ---------- Pengaturan ---------- */
function mosStatus(s) {
  if (!s || !s.key_set) return T("set.mosnokey");
  if (!s.enabled) return T("set.mosoff");
  if (!s.ts) return T("set.moswait");
  const n = s.counts ? Object.values(s.counts).reduce((a, b) => a + b, 0) : 0;
  return `${T("set.mosrows", n)}${s.error ? " · " + s.error : ""}${n === 0 && s.sample_keys ? " · " + T("set.moskeys", s.sample_keys.join(", ")) : ""}`;
}
async function pgSettings() {
  const c = await api("/api/config"), { whales } = await api("/api/whales"); IDR = c.idr_rate;
  const bd = await api("/api/birdeye").catch(() => ({ top: [], used: 0, budget: 0, last: 0 }));
  const mos = await api("/api/madeonsol/status").catch(() => ({}));
  const H = c.hyperliquid, f = (id, label, val, type = "text", extra = "") => `<div><label for="${id}">${label}</label><input id="${id}" type="${type}" value="${esc(val)}" ${extra}></div>`;
  view.innerHTML = `<div class="head"><div><h1>${T("set.title")}</h1><p class="sub">${T("set.sub")}</p></div><button class="btn" id="save">${T("set.save")}</button></div>
  <div class="grid g2"><div class="card"><h2>${T("set.hl")}</h2><div class="fields">
    ${f("h_wk", T("set.wk"), H.week_pnl_min, "number")}${f("h_mo", T("set.mo"), H.month_pnl_min, "number")}${f("h_av", T("set.av"), H.account_value_min, "number")}
    ${f("h_mx", T("set.mx"), H.max_watched, "number")}${f("h_poll", T("set.poll"), H.poll_seconds, "number")}${f("h_ev", T("set.ev"), H.min_event_notional_usd, "number")}
    ${f("h_tr", T("set.tr"), H.mm_turnover_ratio, "number")}${f("h_np", T("set.np"), H.mm_min_positions, "number")}${f("idr", T("set.idr"), c.idr_rate, "number")}</div></div>
  <div class="card"><h2>${T("set.tg")}</h2><div class="fields">${f("t_tok", T("set.tok"), c.telegram.bot_token, "password", 'autocomplete="off"')}${f("t_chat", T("set.chat"), c.telegram.chat_id)}${f("t_min", T("set.tmin"), c.telegram.min_notional_usd, "number")}${f("t_rate", T("set.trate"), c.telegram.max_per_minute, "number")}${f("t_minq", T("set.minq"), c.telegram.min_quality, "number")}</div>
    <label class="toggle" style="margin-top:12px"><input type="checkbox" id="t_sig" ${c.telegram.kirim_sinyal ? "checked" : ""}> ${T("set.tsig")}</label><div style="margin-top:12px;max-width:420px"><label>${T("set.tgthread")}</label><select id="t_thread"><option value="reply" ${c.telegram.thread_mode === "reply" ? "selected" : ""}>${T("set.tgthread.reply")}</option><option value="edit" ${c.telegram.thread_mode === "edit" ? "selected" : ""}>${T("set.tgthread.edit")}</option></select></div>
    <div class="fields" style="margin-top:12px">${f("t_ss", T("set.tgsilent"), c.telegram.silent_below_score, "number")}${f("t_su", T("set.tgsilentusd"), c.telegram.silent_below_usd, "number")}</div>
    <div style="margin-top:12px;max-width:260px"><label>${T("set.tglang")}</label><select id="t_lang"><option value="id" ${c.telegram.lang === "id" ? "selected" : ""}>Bahasa Indonesia</option><option value="en" ${c.telegram.lang === "en" ? "selected" : ""}>English</option></select></div>
    <label class="toggle" style="margin-top:8px"><input type="checkbox" id="t_dev" ${c.telegram.kirim_dev ? "checked" : ""}> ${T("set.kdev")}</label><div style="margin-top:10px">${f("d_exit", T("set.devexit"), c.dev.min_exit_pct, "number", 'step="0.1"')}</div><div style="margin-top:12px"><button class="btn ghost" id="tt">${T("set.ttest")}</button> <span class="muted" style="font-size:12px">${T("set.tfirst")}</span></div></div></div>
  <div class="card" style="margin-top:16px"><h2>${T("set.sol")}</h2><div class="fields">${f("s_min", T("set.smin"), c.solana.min_trade_usd, "number")}${f("s_alert", T("set.salert"), c.solana.min_alert_usd, "number")}</div>
    <label style="margin-top:12px">${T("set.srpcs")}</label><textarea id="s_rpcs" rows="4" spellcheck="false" autocomplete="off" placeholder="https://mainnet.helius-rpc.com/?api-key=…&#10;https://….solana-mainnet.quiknode.pro/…&#10;https://solana-mainnet.g.alchemy.com/v2/…">${esc(c.solana.rpc_urls.join("\n"))}</textarea>
    <div style="margin-top:10px;max-width:320px"><label>${T("set.sstrat")}</label><select id="s_strat"><option value="failover" ${c.solana.rpc_strategy === "failover" ? "selected" : ""}>${T("set.strat.failover")}</option><option value="round_robin" ${c.solana.rpc_strategy === "round_robin" ? "selected" : ""}>${T("set.strat.round_robin")}</option></select></div>
    <div id="rpc-health" style="margin-top:12px"></div>
    <label class="toggle" style="margin-top:12px"><input type="checkbox" id="s_auto" ${c.solana.auto_scan ? "checked" : ""}> ${T("set.sauto")}</label><label class="toggle" style="margin-top:8px"><input type="checkbox" id="s_ksol" ${c.telegram.kirim_sol ? "checked" : ""}> ${T("set.ksol")}</label></div>
  <div class="card" style="margin-top:16px"><h2>${T("set.memes")}</h2><div class="fields">${f("m_net", T("set.mnet"), c.memes.networks.join(","))}${f("m_liq", T("set.mliq"), c.memes.min_liquidity_usd, "number")}${f("m_sig", T("set.msig"), c.memes.signal_min_liquidity_usd, "number")}</div>
    <label class="toggle" style="margin-top:12px"><input type="checkbox" id="m_auto" ${c.memes.auto_scan ? "checked" : ""}> ${T("set.mauto")}</label></div>
  <div class="card" style="margin-top:16px"><h2>${T("set.ai")}</h2><p class="muted" style="margin:4px 0 10px;font-size:12.5px">${T("set.aisub")}</p>
    <label class="toggle"><input type="checkbox" id="ai_on" ${c.ai.enabled ? "checked" : ""}> ${T("set.aion")}</label>
    <div style="margin-top:10px;max-width:320px"><label>${T("set.aiprov")}</label><select id="ai_prov"><option value="openai" ${c.ai.provider !== "anthropic" ? "selected" : ""}>OpenAI (GPT)</option><option value="anthropic" ${c.ai.provider === "anthropic" ? "selected" : ""}>Anthropic (Claude)</option></select></div>
    <div class="fields" style="margin-top:10px">${f("ai_key", T("set.aikey"), c.ai.api_key, "password", 'autocomplete="off"')}${f("ai_model", T("set.aimodel"), c.ai.model)}${f("ai_ckey", T("set.claudekey"), c.ai.claude_key, "password", 'autocomplete="off"')}${f("ai_cmodel", T("set.claudemodel"), c.ai.claude_model)}${f("ai_lim", T("set.ailim"), c.ai.daily_limit, "number")}</div>
    <p style="margin:10px 0 0"><button class="btn ghost sm" type="button" id="ai_test">${T("set.aitest")}</button> <span id="ai_st" class="muted" style="font-size:12.5px"></span></p></div>
  <div class="card" style="margin-top:16px"><h2>${T("set.bd")}</h2><p class="muted" style="margin:4px 0 10px;font-size:12.5px">${T("set.bdsub")}</p>
    <label class="toggle"><input type="checkbox" id="bd_on" ${c.birdeye.enabled ? "checked" : ""}> ${T("set.bdon")}</label>
    <div class="fields" style="margin-top:10px">${f("bd_key", T("set.bdkey"), c.birdeye.api_key, "password", 'autocomplete="off"')}${f("bd_int", T("set.bdint"), c.birdeye.interval)}${f("bd_mt", T("set.bdmt"), c.birdeye.min_trade, "number")}${f("bd_bud", T("set.bdbud"), c.birdeye.monthly_cu_budget, "number")}</div>
    <p class="muted" style="margin:10px 0 6px;font-size:12.5px">${T("set.bdused", bd.used || 0, bd.budget || 0)} <button class="btn ghost sm" id="bd_run" type="button">${T("set.bdrun")}</button></p>
    ${(bd.top || []).length ? `<div class="tw"><table><tbody>${bd.top.slice(0, 10).map(t => `<tr><td class="mono">#${t.rank}</td><td class="mono">${short(t.owner, 5)}</td><td class="r ${pnlc(t.realized_pnl)}">${money(t.realized_pnl)}</td><td class="r mono">${t.trade_count}</td><td class="r"><button class="btn ghost sm" type="button" data-bf="${t.owner}" data-br="${t.rank}">⭐</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("set.bdempty")}</div>`}</div>
  <div class="card" style="margin-top:16px"><h2>${T("set.mos")}</h2><p class="muted" style="margin:4px 0 10px;font-size:12.5px">${T("set.mossub")}</p>
    <label class="toggle"><input type="checkbox" id="mos_on" ${c.madeonsol.enabled ? "checked" : ""}> ${T("set.moson")}</label>
    <div class="fields" style="margin-top:10px">${f("mos_key", T("set.moskey"), c.madeonsol.api_key, "password", 'autocomplete="off" placeholder="msk_..."')}${f("mos_lim", T("set.moslim"), c.madeonsol.limit, "number")}</div>
    <p class="muted" style="margin:10px 0 6px;font-size:12.5px"><span id="mos_st">${mosStatus(mos)}</span> <button class="btn ghost sm" id="mos_run" type="button">${T("set.mosrun")}</button></p></div>
  <div class="card" style="margin-top:16px"><h2>${T("set.gmgn")}</h2><p class="muted" style="margin:4px 0 10px;font-size:12.5px">${T("set.gmgnsub")}</p>
    <label class="toggle"><input type="checkbox" id="gm_on" ${c.gmgn.enabled ? "checked" : ""}> ${T("set.gmon")}</label>
    <div class="fields" style="margin-top:10px">${f("gm_key", T("set.gmkey"), c.gmgn.api_key, "password", 'autocomplete="off"')}${f("gm_ch", T("set.gmch"), c.gmgn.chains.join(","))}${f("gm_n", T("set.gmn"), c.gmgn.cluster_min_wallets, "number")}${f("gm_usd", T("set.gmusd"), c.gmgn.min_trade_usd, "number")}</div>
    <label class="toggle" style="margin-top:8px"><input type="checkbox" id="gm_aw" ${c.gmgn.auto_watch ? "checked" : ""}> ${T("set.gmaw")}</label></div>
  <div class="grid g2" style="margin-top:16px"><div class="card"><h2>${T("set.gh")}</h2><div class="fields">${f("g_tok", T("set.gtok"), c.github.token, "password", 'autocomplete="off"')}${f("g_poll", T("set.gpoll"), c.github.poll_seconds, "number")}${f("e_key", T("set.ekey"), c.etherscan.api_key, "password", 'autocomplete="off"')}${f("e_ch", T("set.ech"), c.etherscan.chain_ids.join(","))}</div>
    <label style="margin-top:12px">${T("set.ekeys")}</label><textarea id="e_keys" rows="3" spellcheck="false" autocomplete="off">${esc(c.etherscan.api_keys.join("\n"))}</textarea><div id="es-health" style="margin-top:8px"></div>
    <label style="margin-top:12px">${T("set.repos")} <span class="mono">owner/repo path1,path2</span>)</label><textarea id="g_repos">${esc(c.github.repos.map(r => r.repo + " " + (r.paths || []).join(",")).join("\n"))}</textarea>
    <label style="margin-top:12px">${T("set.mm")} <span class="mono">0x… label</span>)</label><textarea id="mm">${esc(c.mm_wallets.map(m => m.address + " " + (m.label || "")).join("\n"))}</textarea></div>
  <div class="card"><h2>${T("set.hlw")}</h2><form id="aw" class="row" style="margin-bottom:12px"><div style="flex:3 1 220px"><input class="mono" id="aw_a" placeholder="${T("set.addr")}" required pattern="0x[0-9a-fA-F]{40}"></div><div><input id="aw_l" placeholder="${T("set.nick")}"></div><button class="btn sm">${T("set.add")}</button></form>
    <div class="tw" style="max-height:340px;overflow:auto"><table><tbody>${whales.map(w => `<tr><td class="addr">${short(w.address, 5)}</td><td><input data-lbl="${w.address}" value="${esc(w.label || "")}" placeholder="${esc(w.display_name || T("set.nick"))}" style="padding:5px 8px"></td><td class="r"><button class="btn ghost sm" data-sv="${w.address}">${T("set.savew")}</button> <button class="btn danger sm" data-rm="${w.address}">${T("set.rm")}</button></td></tr>`).join("")}</tbody></table></div></div></div>`;
  api("/api/status").then(st => {
    const chip = (ok, label, extra) => `<span class="badge b-${ok ? "gA" : "gC"}" style="margin:0 6px 6px 0">${esc(label)} · ${extra}</span>`;
    $("#rpc-health").innerHTML = `<div class="k muted" style="font-size:11px;letter-spacing:.1em;text-transform:uppercase;margin-bottom:6px">${T("set.rpchealth")}</div>` +
      st.rpc.map(r => r.hint ? chip(false, r.host, "⚠ " + r.hint) : chip(r.ok, r.host, r.ok ? `${T("rpc.ok")} · ${r.calls} ${T("rpc.calls")}` : `${T("rpc.cool", r.cooldown_s)}${r.last_error ? " · " + r.last_error : ""}`)).join("");
    $("#es-health").innerHTML = (st.etherscan_keys || []).map(k => chip(k.ok, k.key, k.invalid ? T("rpc.bad") : k.ok ? T("rpc.ok") : T("rpc.cool", k.cooldown_s))).join("");
  }).catch(() => { });
  const n = id => +$(id).value;
  $("#save").onclick = async () => {
    const repos = $("#g_repos").value.split("\n").map(l => l.trim()).filter(Boolean).map(l => { const [repo, p] = l.split(/\s+/); return { repo, paths: p ? p.split(",") : [] }; });
    const mm = $("#mm").value.split("\n").map(l => l.trim()).filter(Boolean).map(l => { const [a, ...r] = l.split(/\s+/); return { address: a, label: r.join(" ") }; });
    try {
      await api("/api/config", { method: "POST", body: { idr_rate: n("#idr"), hyperliquid: { week_pnl_min: n("#h_wk"), month_pnl_min: n("#h_mo"), account_value_min: n("#h_av"), max_watched: n("#h_mx"), poll_seconds: n("#h_poll"), min_event_notional_usd: n("#h_ev"), mm_turnover_ratio: n("#h_tr"), mm_min_positions: n("#h_np") },
        telegram: { bot_token: $("#t_tok").value, chat_id: $("#t_chat").value.trim(), min_notional_usd: n("#t_min"), max_per_minute: n("#t_rate"), min_quality: n("#t_minq"), kirim_sinyal: $("#t_sig").checked, kirim_dev: $("#t_dev").checked, lang: $("#t_lang").value, thread_mode: $("#t_thread").value, silent_below_score: n("#t_ss"), silent_below_usd: n("#t_su"), kirim_sol: $("#s_ksol").checked }, solana: { rpc_urls: $("#s_rpcs").value.split("\n").map(x => x.trim()).filter(Boolean), rpc_strategy: $("#s_strat").value, min_trade_usd: n("#s_min"), min_alert_usd: n("#s_alert"), auto_scan: $("#s_auto").checked }, dev: { min_exit_pct: n("#d_exit") }, memes: { networks: $("#m_net").value.split(",").map(x => x.trim()).filter(Boolean), min_liquidity_usd: n("#m_liq"), signal_min_liquidity_usd: n("#m_sig"), auto_scan: $("#m_auto").checked },
        ai: { enabled: $("#ai_on").checked, provider: $("#ai_prov").value, api_key: $("#ai_key").value, model: $("#ai_model").value.trim(), claude_key: $("#ai_ckey").value, claude_model: $("#ai_cmodel").value.trim(), daily_limit: n("#ai_lim") },
        madeonsol: { enabled: $("#mos_on").checked, api_key: $("#mos_key").value, limit: n("#mos_lim") },
        birdeye: { enabled: $("#bd_on").checked, api_key: $("#bd_key").value, interval: $("#bd_int").value.trim(), min_trade: n("#bd_mt"), monthly_cu_budget: n("#bd_bud") },
        gmgn: { enabled: $("#gm_on").checked, api_key: $("#gm_key").value, chains: $("#gm_ch").value.split(",").map(x => x.trim()).filter(Boolean), cluster_min_wallets: n("#gm_n"), min_trade_usd: n("#gm_usd"), auto_watch: $("#gm_aw").checked },
        github: { token: $("#g_tok").value, poll_seconds: n("#g_poll"), repos }, etherscan: { api_key: $("#e_key").value, api_keys: $("#e_keys").value.split("\n").map(x => x.trim()).filter(Boolean), chain_ids: $("#e_ch").value.split(",").map(x => +x.trim()).filter(Boolean) }, mm_wallets: mm } });
      toast(T("set.saved")); statusChip();
    } catch (e) { toast(e.message, true); }
  };
  $("#ai_test").onclick = async () => {
    const st = $("#ai_st"); st.className = "muted"; st.textContent = "…";
    try {
      const prov = $("#ai_prov").value, r = await api("/api/ai/test", { method: "POST", body: { provider: prov } });
      st.className = r.model_ok ? "pos" : "neg"; st.textContent = r.model_ok ? T("set.aiok", r.models) : T("set.aimodelbad", prov === "anthropic" ? $("#ai_cmodel").value : $("#ai_model").value, r.suggest.slice(0, 6).join(", "));
    } catch (e) { st.className = "neg"; st.textContent = /belum diisi/.test(e.message) ? T("set.aisave") : e.message; }
  };
  $("#mos_run").onclick = async () => {
    const st = $("#mos_st"); st.textContent = "…";
    try { const r = await api("/api/madeonsol/run", { method: "POST", body: {} }); st.textContent = r.skipped ? T("set.mosskip", r.skipped) : T("set.mosdone", r.rows, r.error || ""); }
    catch (x) { st.textContent = x.message; toast(x.message, true); return; }
    api("/api/madeonsol/status").then(s => { st.textContent += " · " + mosStatus(s); }).catch(() => { });
  };
  $("#bd_run").onclick = async () => { try { const r = await api("/api/birdeye/run", { method: "POST", body: {} }); toast(r.skipped ? T("set.bdskip", r.skipped) : T("set.bddone", r.rows, r.labelled)); pgSettings(); } catch (x) { toast(x.message, true); } };
  view.querySelectorAll("[data-bf]").forEach(b => b.onclick = async () => { try { await api("/api/focus", { method: "POST", body: { address: b.dataset.bf, label: "Birdeye #" + b.dataset.br } }); toast(T("fc.added")); } catch (x) { toast(x.message, true); } });
  $("#tt").onclick = async () => { try { await api("/api/telegram/test", { method: "POST", body: {} }); toast(T("set.tsent")); } catch (e) { toast(e.message, true); } };
  $("#aw").onsubmit = async e => { e.preventDefault(); try { await api("/api/wallets", { method: "POST", body: { address: $("#aw_a").value.trim(), label: $("#aw_l").value } }); toast(T("set.added")); pgSettings(); } catch (x) { toast(x.message, true); } };
  view.querySelectorAll("[data-sv]").forEach(b => b.onclick = async () => { await api("/api/wallets/" + b.dataset.sv, { method: "PATCH", body: { label: view.querySelector(`[data-lbl="${b.dataset.sv}"]`).value } }); toast(T("set.saveds")); });
  view.querySelectorAll("[data-rm]").forEach(b => b.onclick = async () => { if (confirm(T("set.rmq"))) { await api("/api/wallets/" + b.dataset.rm, { method: "DELETE" }); pgSettings(); } });
}
route();
