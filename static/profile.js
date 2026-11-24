/* Profil langsung whale (Hyperliquid): kartu ringkasan, grafik PnL per periode, tab posisi/order/fill/funding/deposit.
   Dimuat sebelum app.js; fungsi usd/pct/ago/tkLogo/esc/T/api dipakai saat dipanggil (didefinisikan di app.js dan logo.js). */
function pfChart(series) {
  const pts = series.pnl || [];
  if (pts.length < 2) return `<div class="empty">${T("pf.nochart")}</div>`;
  const W = 640, H = 190, P = 6, vals = pts.map(p => p[1]), lo = Math.min(0, ...vals), hi = Math.max(0, ...vals), span = hi - lo || 1;
  const x = i => P + i * (W - 2 * P) / (pts.length - 1), y = v => P + (hi - v) * (H - 2 * P) / span;
  const line = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p[1]).toFixed(1)}`).join(" ");
  const last = vals[vals.length - 1], c = last >= 0 ? "#16a34a" : "#e5484d", zero = y(0).toFixed(1);
  return `<svg viewBox="0 0 ${W} ${H}" class="pf-svg" role="img" aria-label="PnL"><defs><linearGradient id="pfg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c}" stop-opacity=".35"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient></defs>
    <line x1="${P}" x2="${W - P}" y1="${zero}" y2="${zero}" stroke="currentColor" stroke-opacity=".2" stroke-dasharray="4 4"/>
    <path d="${line} L${x(pts.length - 1).toFixed(1)} ${zero} L${x(0).toFixed(1)} ${zero} Z" fill="url(#pfg)"/><path d="${line}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/></svg>`;
}

function pfTable(tab, d) {
  const sg = v => (v >= 0 ? "pos" : "neg");
  if (tab === "pos") {
    return d.positions.length ? `<div class="tw"><table><thead><tr><th>${T("wd.coin")}</th><th>${T("wd.side")}</th><th class="r">${T("pf.value")}</th><th class="r">uPnL</th><th class="r">${T("pf.entry")}</th><th class="r">${T("pf.liq")}</th><th class="r">${T("pf.margin")}</th><th class="r">${T("pf.fund")}</th></tr></thead><tbody>${d.positions.map(p =>
      `<tr><td>${tkLogo("hl", p.coin, p.coin, 18)}<b class="mono">${esc(p.coin)}</b> <span class="muted mono">${p.leverage}x ${esc(p.lev_type)}</span></td><td><span class="badge b-${p.side}">${p.side}</span></td><td class="r mono">${usd(p.position_value)}</td><td class="r mono ${sg(p.upnl)}">${usd(p.upnl)}</td><td class="r mono">${p.entry_px}</td><td class="r mono">${p.liq_px == null ? "—" : p.liq_px}</td><td class="r mono">${usd(p.margin_used)}</td><td class="r mono ${sg(p.cum_funding || 0)}">${p.cum_funding == null ? "—" : usd(p.cum_funding)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("pf.nopos")}</div>`;
  }
  if (tab === "ord") {
    return d.orders.length ? `<div class="tw"><table><thead><tr><th>${T("wd.coin")}</th><th>${T("wd.side")}</th><th class="r">${T("pf.px")}</th><th class="r">${T("wd.size")}</th><th class="r">${T("pf.when")}</th></tr></thead><tbody>${d.orders.map(o =>
      `<tr><td><b class="mono">${esc(o.coin)}</b></td><td><span class="badge b-${o.side === "BUY" ? "LONG" : "SHORT"}">${o.side}</span></td><td class="r mono">${o.px}</td><td class="r mono">${o.sz}</td><td class="r muted">${ago(o.ts)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("pf.noord")}</div>`;
  }
  if (tab === "fil") {
    return d.fills.length ? `<div class="tw"><table><thead><tr><th>${T("wd.coin")}</th><th>${T("pf.dir")}</th><th class="r">${T("pf.px")}</th><th class="r">${T("wd.size")}</th><th class="r">PnL</th><th class="r">${T("pf.when")}</th></tr></thead><tbody>${d.fills.map(f =>
      `<tr><td><b class="mono">${esc(f.coin)}</b></td><td>${esc(f.dir || f.side)}</td><td class="r mono">${f.px}</td><td class="r mono">${f.sz}</td><td class="r mono ${sg(f.closed_pnl)}">${f.closed_pnl ? usd(f.closed_pnl) : "—"}</td><td class="r muted">${ago(f.ts)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("pf.nofill")}</div>`;
  }
  if (tab === "fun") {
    return d.funding.length ? `<p class="muted" style="margin:0 0 8px">${T("pf.fund7")} <b class="mono ${sg(d.funding_7d)}">${usd(d.funding_7d)}</b></p><div class="tw"><table><thead><tr><th>${T("wd.coin")}</th><th class="r">${T("pf.amt")}</th><th class="r">${T("pf.rate")}</th><th class="r">${T("pf.when")}</th></tr></thead><tbody>${d.funding.map(f =>
      `<tr><td><b class="mono">${esc(f.coin)}</b></td><td class="r mono ${sg(f.usdc)}">${usd(f.usdc)}</td><td class="r mono">${(f.rate * 100).toFixed(4)}%</td><td class="r muted">${ago(f.ts)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("pf.nofund")}</div>`;
  }
  return d.ledger.length ? `<div class="tw"><table><thead><tr><th>${T("pf.type")}</th><th class="r">${T("pf.amt")}</th><th class="r">${T("pf.when")}</th></tr></thead><tbody>${d.ledger.map(l =>
    `<tr><td>${esc(l.type)}</td><td class="r mono ${sg(l.usdc)}">${usd(l.usdc)}</td><td class="r muted">${ago(l.ts)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("pf.noled")}</div>`;
}

async function profileCard(box, addr, quality) {
  box.innerHTML = `<div class="card"><h2>${T("pf.title")}</h2><div class="muted">…</div></div>`;
  let d;
  try { d = await api(`/api/whales/${addr}/profile`); } catch (e) { box.innerHTML = `<div class="card"><h2>${T("pf.title")}</h2><div class="err">${esc(e.message)}</div></div>`; return; }
  const m = d.metrics, q = quality && quality.score != null ? quality : null;
  let per = "1m", tab = "pos";
  const draw = () => {
    const sr = d.pnl[per] || {}, tabs = [["pos", `${T("pf.t.pos")} (${d.positions.length})`], ["ord", `${T("pf.t.ord")} (${d.orders.length})`], ["fil", T("pf.t.fil")], ["fun", T("pf.t.fun")], ["led", T("pf.t.led")]];
    const good = v => (v >= 0 ? "pos" : "neg");
    box.innerHTML = `<div class="card pf"><h2>${T("pf.title")}</h2>
      <div class="pf-cards">
        <div class="pf-c"><small>${T("pf.equity")}</small><b class="mono">${usd(m.equity)}</b><span class="muted">${T("pf.wd")} ${usd(m.withdrawable)}</span></div>
        <div class="pf-c"><small>${T("pf.posval")}</small><b class="mono">${usd(m.position_value)}</b><span class="muted">${T("pf.lev")} ${m.leverage == null ? "—" : m.leverage + "x"}</span></div>
        <div class="pf-c"><small>${T("pf.marginused")}</small><b class="mono">${m.margin_ratio == null ? "—" : m.margin_ratio + "%"}</b><div class="pf-bar"><i style="width:${Math.min(100, m.margin_ratio || 0)}%"></i></div></div>
        <div class="pf-c"><small>${T("pf.bias")}</small><b>${T("pf.b." + m.bias)}</b><div class="pf-bar split"><i class="l" style="width:${m.long_pct}%"></i><i class="s" style="width:${m.short_pct}%"></i></div><span class="muted mono">L ${m.long_pct}% · S ${m.short_pct}%</span></div>
        <div class="pf-c"><small>ROE / uPnL</small><b class="mono ${good(m.upnl)}">${m.roe == null ? "—" : pct(m.roe)}</b><span class="mono ${good(m.upnl)}">${usd(m.upnl)}</span></div>
        <div class="pf-c"><small>${T("pf.perf")}</small><b class="mono">${q ? (q.win_rate * 100).toFixed(0) + "%" : "—"}</b><span class="muted">${q ? `${T("q.dd")} ${(q.max_dd_pct * 100).toFixed(1)}% · ${q.n_trades} ${T("q.trades")}` : T("q.few")}</span></div>
      </div>
      <div class="pf-ch"><div class="pf-top"><div><small>${T("pf.pnl")}</small><div class="mono pf-big ${good(sr.last || 0)}">${sr.last == null ? "—" : (sr.last >= 0 ? "+" : "") + usd(sr.last)}</div></div>
        <div class="ws-tabs pf-per">${[["1d", "1D"], ["1w", "1W"], ["1m", "1M"], ["all", T("pf.all")]].map(([k, l]) => `<button class="ws-tab ${k === per ? "on" : ""}" data-p="${k}" type="button">${l}</button>`).join("")}</div></div>${pfChart(sr)}</div>
      <div class="ws-tabs pf-tabs">${tabs.map(([k, l]) => `<button class="ws-tab ${k === tab ? "on" : ""}" data-t="${k}" type="button">${l}</button>`).join("")}</div>
      <div class="pf-body">${pfTable(tab, d)}</div>
      ${Object.keys(d.errors || {}).length ? `<p class="muted" style="font-size:11.5px">${T("pf.partial")} ${Object.keys(d.errors).join(", ")}</p>` : ""}
      <p class="muted" style="font-size:11.5px;margin:10px 0 0">${T("pf.note")}</p></div>`;
    box.querySelectorAll("[data-p]").forEach(b => b.onclick = () => { per = b.dataset.p; draw(); });
    box.querySelectorAll("[data-t]").forEach(b => b.onclick = () => { tab = b.dataset.t; draw(); });
  };
  draw();
}
