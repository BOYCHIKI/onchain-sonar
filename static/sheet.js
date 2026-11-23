/* Lembar gaya iOS (master -> detail): pencet panel -> daftar semua item muncul di atas halaman; pilih satu -> rincian bergeser masuk, ada tombol kembali.
   Dipakai Home: narasi, Command Center, konfluensi, token berisiko. Dialog bawaan: Esc menutup (di rincian: kembali dulu). */
Object.assign(I18N.id, { "sh.back": "Kembali", "sh.open": "Buka", "sh.all": "Lihat semua {0}", "sh.pick": "Pilih satu untuk melihat rinciannya." });
Object.assign(I18N.en, { "sh.back": "Back", "sh.open": "Open", "sh.all": "See all {0}", "sh.pick": "Pick one to see the details." });

/** cfg: { title, sub, note, rows:[{id,title,sub,right,cls,icon}], detail(row) -> { title, kpis:[[label,value]], rows:[{title,sub,right,cls,icon,href}], html, note, action:{label,href} } } */
function openSheet(cfg) {
  document.querySelector("dialog.sheet")?.remove();
  const d = document.createElement("dialog"); d.className = "sheet";
  const rowHtml = (r, attr) => `<button type="button" class="sh-r" ${attr}><span class="sh-n"><b class="sh-coin">${r.icon || ""}${r.title}</b>${r.sub ? `<small>${r.sub}</small>` : ""}</span>${r.right ? `<span class="sh-p mono ${r.cls || ""}">${r.right}</span>` : ""}${attr.includes("data-i") || attr.includes("data-l=") && r.href ? `<i class="sh-ch">›</i>` : ""}</button>`;
  d.innerHTML = `<div class="sh-bar"><button type="button" class="sh-back" aria-label="${T("sh.back")}">‹ ${esc(cfg.backLabel || cfg.title)}</button><button type="button" class="sh-x" aria-label="Close">&times;</button></div>
    <div class="sh-stack"><section class="sh-v sh-list"><h1 class="sh-t">${cfg.title}</h1><p class="sh-s">${cfg.sub || T("sh.pick")}</p><div class="sh-g">${cfg.rows.map(r => rowHtml(r, `data-i="${esc(String(r.id))}"`)).join("")}</div>${cfg.note ? `<p class="sh-f">${cfg.note}</p>` : ""}</section>
    <section class="sh-v sh-det" aria-hidden="true"></section></div>`;
  if (cfg.single) d.classList.add("single", "in-detail");
  document.body.appendChild(d); d.showModal(); d.querySelector(".sh-x").focus({ preventScroll: true });
  const det = d.querySelector(".sh-det"); let links = [], btns = [];
  const stagger = root => root.querySelectorAll(".sh-r").forEach((r, i) => r.style.setProperty("--i", i));   // muncul satu per satu
  stagger(d.querySelector(".sh-list"));
  const show = id => {
    const row = cfg.rows.find(r => String(r.id) === String(id)); if (!row) return;
    const x = cfg.detail(row) || {}; links = []; btns = x.buttons || []; det.dataset.tone = x.tone || "";
    det.innerHTML = `<h1 class="sh-t">${x.title || row.title}</h1>${x.kpis ? `<div class="sh-k">${x.kpis.map(k => `<div class="${k[2] ? "tone-" + k[2] : ""}"><small>${k[0]}</small><b>${k[1]}</b></div>`).join("")}</div>` : ""}
      ${x.html || ""}${x.rows && x.rows.length ? `<div class="sh-g">${x.rows.map((r, i) => { links[i] = r.href; return rowHtml(r, `data-l="${i}"`); }).join("")}</div>` : ""}
      ${(x.buttons || []).map((b, i) => `<button type="button" class="sh-act" data-b="${i}">${b.label}</button>`).join("")}
      ${x.action ? `<a class="sh-act" href="${esc(x.action.href)}" data-close>${x.action.label} ›</a>` : ""}
      ${(x.links || []).map(l => `<a class="sh-link" href="${esc(l.href)}" target="_blank" rel="noopener noreferrer">${esc(l.label)} ↗</a>`).join("")}${x.note ? `<p class="sh-f">${x.note}</p>` : ""}`;
    stagger(det);     det.scrollTop = 0; det.setAttribute("aria-hidden", "false"); d.classList.add("in-detail");
  };
  const back = () => { d.classList.remove("in-detail"); det.setAttribute("aria-hidden", "true"); };
  d.addEventListener("click", e => {
    if (e.target === d || e.target.closest(".sh-x")) { d.close(); return; }
    if (e.target.closest(".sh-back")) { back(); return; }
    const bt = e.target.closest(".sh-act[data-b]"); if (bt) { const f = btns[+bt.dataset.b]; d.close(); if (f && f.fn) f.fn(); return; }
    const a = e.target.closest("a[data-close]"); if (a) { d.close(); return; }          // tautan biasa: hash berubah sendiri
    const r = e.target.closest(".sh-r[data-i]"); if (r) { show(r.dataset.i); return; }
    const l = e.target.closest(".sh-r[data-l]"); if (l && links[+l.dataset.l]) { const h = links[+l.dataset.l]; d.close(); location.hash = h; }
  });
  d.addEventListener("keydown", e => { if (e.key === "Escape" && d.classList.contains("in-detail")) { e.preventDefault(); back(); } });
  d.addEventListener("close", () => d.remove());
  if (cfg.single) show(cfg.rows[0].id); else if (cfg.start != null) show(cfg.start);
  return d;
}

const shSgn = v => (v > 0 ? "+" : "") + v;
const shCol = v => (v >= 0 ? "pos" : "neg");

/* ---- narasi pasar ---- */
function sheetNarr(list) {
  if (!list || !list.length) return;
  openSheet({
    title: T("nr.title"), sub: T("nr.sub"), note: T("nr.note"),
    rows: list.map(r => ({ id: r.name, title: esc(r.name), sub: T("nr.cb", r.coins, Math.round(r.breadth * 100)), right: pct(r.chg24), cls: shCol(r.chg24) })),
    detail: row => {
      const r = list.find(x => x.name === row.id);
      return {
        title: `${esc(r.name)} <span class="mono ${shCol(r.chg24)}">${pct(r.chg24)}</span>`,
        kpis: [[T("nr.up"), Math.round(r.breadth * 100) + "%"], [T("nr.vol"), usd(r.vol24)], [T("nr.lead"), esc(r.leader.coin)]],
        rows: r.detail.map(m => ({ icon: tkLogo("hl", m.coin, m.coin, 22), title: esc(m.coin), sub: `${m.mark == null ? "—" : m.mark} · ${T("nr.vol")} ${usd(m.vol24)}`, right: pct(m.chg24), cls: shCol(m.chg24), href: "#/terminal/" + encodeURIComponent(m.coin) })),
        note: T("nr.pop2"),
      };
    },
  });
}

/* ---- Command Center ---- */
function sheetCmd(d) {
  if (!d || !d.cards || !d.cards.length) return;
  const sevCol = { high: "neg", med: "", info: "" };
  openSheet({
    title: T("cc.title"), sub: T("sh.pick"),
    rows: d.cards.map((c, i) => { const [t, s] = ccTxt(c); return { id: i, title: esc(t), sub: esc(s), right: T("cc.sev." + c.sev), cls: sevCol[c.sev], icon: c.coin && ["move", "funding", "liq", "conf"].includes(c.t) ? tkLogo("hl", c.coin, c.coin, 22) : "" }; }),
    detail: row => { const c = d.cards[row.id]; const [t, s] = ccTxt(c); return { title: esc(t), kpis: [[T("cc.sev." + c.sev), "●"]], html: `<p class="sh-s">${esc(s)}</p>`, action: { label: T("sh.open"), href: c.href } }; },
  });
}

/* ---- Konfluensi ---- */
function sheetConf(d) {
  if (!d || !d.scores || !d.scores.length) return;
  const fv = f => f.id === "whales" || f.id === "liq" ? (f.v >= 0 ? "+" : "−") + usd(Math.abs(f.v)) : f.id === "book" ? f.v : shSgn(f.v);
  openSheet({
    title: T("cf.title"), sub: T("sh.pick"), note: T("cf.disc"),
    rows: d.scores.map(s => ({ id: s.coin, title: esc(s.coin), sub: `${T("cf." + s.label)} · ${T("cf.conv", s.conviction)}`, right: shSgn(s.bias), cls: shCol(s.bias), icon: tkLogo("hl", s.coin, s.coin, 22) })),
    detail: row => {
      const s = d.scores.find(x => x.coin === row.id);
      return {
        title: `${esc(s.coin)} <span class="mono ${shCol(s.bias)}">${shSgn(s.bias)}</span>`,
        kpis: [[T("cf." + s.label), shSgn(s.bias)], [T("cf.conv", s.conviction).split(" ")[0], s.conviction + "%"], [LANG === "id" ? "Data tersedia" : "Data coverage", s.coverage + "%"]],
        rows: s.factors.map(f => ({ title: esc(T("cf.f." + f.id, fv(f), f.n || "")), right: shSgn(Math.round(f.s * 100)), cls: shCol(f.s) })),
        action: { label: T("sh.open"), href: "#/terminal/" + encodeURIComponent(s.coin) },
      };
    },
  });
}

/* ---- token berisiko ---- */
function sheetRisky(rs) {
  if (!rs || !rs.length) return;
  openSheet({
    title: T("home.risky"), sub: T("sh.pick"),
    rows: rs.map((r, i) => ({ id: i, title: esc(r.symbol || "?"), sub: `${r.chain === "solana" ? "SOL" : esc(r.chain)} · ${esc(short(r.contract, 4))}`, right: r.risk == null ? "—" : String(Math.round(r.risk)), cls: r.level === "high" ? "neg" : "", icon: tkLogo("tok", r.chain + "/" + r.contract, r.symbol, 22) })),
    detail: row => { const r = rs[row.id]; return { title: esc(r.symbol || "?"), kpis: [[r.chain === "solana" ? "SOL" : esc(r.chain), lvBadge(r.level)], ["Risk", r.risk == null ? "—" : Math.round(r.risk) + "/100"]], html: `<p class="sh-s mono">${esc(r.contract)}</p>`, action: { label: T("sh.open"), href: `#/intel/${r.chain}/${r.contract}` } }; },
  });
}


/* ---- semua halaman: pencet baris tabel / kartu kejadian / sinyal -> lembar rincian (gaya iOS), tombol "Buka" menuju halaman penuh ---- */
const ROW_HREF = tr => tr.dataset.h || (tr.dataset.a && "#/paus/" + tr.dataset.a) || (tr.dataset.id && "#/pembeli/" + tr.dataset.id) || (tr.dataset.m && "#/solana/" + tr.dataset.m) || "";
const plain = el => (el.textContent || "").replace(/\s+/g, " ").trim();
function sheetFromRow(tr) {
  const table = tr.closest("table"), heads = table ? [...table.querySelectorAll("thead th")].map(plain) : [];
  const cells = [...tr.children], first = cells[0];
  const kp = cells.slice(1).map((c, i) => [esc(heads[i + 1] || ""), c.innerHTML.trim() || "—"]).filter(k => plain({ textContent: k[1].replace(/<[^>]+>/g, " ") }) !== "");
  const href = ROW_HREF(tr);
  openSheet({ single: true, title: "", rows: [{ id: 0, title: "" }], detail: () => ({ title: first ? first.innerHTML : "", kpis: kp.slice(0, 8), action: href ? { label: T("sh.open"), href } : null }) });
}
function sheetFromSig(el) {
  const tk = plain(el.querySelector(".tk") || el), nm = plain(el.querySelector(".muted") || { textContent: "" }), bd = el.querySelector(".badge"), ttl = plain(el.querySelector(".ttl") || { textContent: "" });
  const ct = el.querySelector(".ct"), parts = ct ? ct.innerHTML.split("<br>") : [""], meta = plain({ textContent: parts[0].replace(/<[^>]+>/g, "") }).split(" · "), contract = parts[1] ? plain({ textContent: parts[1].replace(/<[^>]+>/g, "") }) : "";
  const ext = el.querySelector('a[target="_blank"]'), hue = tkHash(tk) % 360;
  const tone = /b-tinggi/.test(bd?.className || "") ? "good" : /b-sedang/.test(bd?.className || "") ? "warn" : "info";
  const orig = [...el.querySelectorAll("button[data-sol], button[data-add]")];
  openSheet({
    single: true, title: "", rows: [{ id: 0, title: "" }],
    detail: () => ({
      tone, title: `<span class="sh-av" style="--h:${hue}">${esc(tk.replace(/[^A-Za-z0-9]/g, "").slice(0, 2).toUpperCase() || "?")}</span><span>${esc(tk)}<small class="sh-nm">${esc(nm)}</small></span>`,
      kpis: [[T("sig.conf"), bd ? bd.innerHTML.replace(T("sig.conf"), "").trim() : "—", tone], ...meta.map((m, i) => [["Source", "Time", "Chain"][i] || "", esc(m), ""])],
      html: `<p class="sh-msg">${esc(ttl)}</p>${contract ? `<code class="sh-ca">${esc(contract)}</code>` : ""}`,
      buttons: orig.map(b => ({ label: esc(plain(b)), fn: () => b.click() })), links: ext ? [{ label: plain(ext).replace(/\s*↗\s*$/, ""), href: ext.href }] : [],
    }),
  });
}
function sheetFromEl(el) {
  if (el.classList.contains("sig")) return sheetFromSig(el);
  const a = [...el.querySelectorAll('a[href^="#/"]')][0], href = a ? a.getAttribute("href") : "";
  const t = el.querySelector(".sigtitle, .tk, .main b, .main");
  openSheet({ single: true, title: "", rows: [{ id: 0, title: "" }], detail: () => ({ title: esc(plain(t || el).slice(0, 80)), html: `<div class="sh-clone">${el.innerHTML}</div>`, action: href ? { label: T("sh.open"), href } : null }) });
}
function sheetFromPanel(el) {
  const h = el.querySelector(".ws-h h2"), b = el.querySelector(".ws-b");
  openSheet({ single: true, title: "", rows: [{ id: 0, title: "" }], detail: () => ({ title: h ? h.innerHTML : "", html: `<div class="sh-clone">${b ? b.innerHTML : ""}</div>` }) });
}
document.addEventListener("click", e => {
  if (e.target.closest("dialog, a, button, input, select, textarea, summary, label, [data-del], .ws-h") || document.body.classList.contains("cap")) return;
  if (!e.target.closest("#view")) return;
  const tr = e.target.closest("tr.click"), ev = e.target.closest(".ev, .sig"), pn = e.target.closest('.ws-p[data-id="heat"], .ws-p[data-id="tiles"], .ws-p[data-id="cons"]');
  if (tr && !tr.closest("#ws_tm, #ws_home")) { e.preventDefault(); e.stopPropagation(); sheetFromRow(tr); }
  else if (ev) { e.preventDefault(); e.stopPropagation(); sheetFromEl(ev); }
  else if (pn) { e.preventDefault(); e.stopPropagation(); sheetFromPanel(pn); }
}, true);

/* Mode tangkapan layar harian: ?sheet=narr|cmd|conf|risky|sig|whale [&item=N] membuka lembar otomatis (dipakai tools/daily-shots.ps1) */
(() => {
  const q = new URLSearchParams(location.search), kind = q.get("sheet"); if (!kind) return;
  const target = { narr: '[data-id="narr"] .ws-b', cmd: '.ws-p[data-id="cmd"] .cc-card', conf: '.ws-p[data-id="conf"] .cf-card summary', risky: '.ws-p[data-id="risky"] tr.click', sig: "#view .sig .ttl", whale: "#view tr.click td" }[kind];
  if (!target) return;
  let tries = 0;
  const go = () => {
    const el = document.querySelector(target);
    if (!el) { if (++tries < 60) setTimeout(go, 500); return; }
    el.click();
    if (q.has("item") && ["narr", "cmd", "conf", "risky"].includes(kind)) setTimeout(() => document.querySelectorAll("dialog.sheet .sh-list .sh-r")[+q.get("item")]?.click(), 900);
  };
  setTimeout(go, 1500);
})();
