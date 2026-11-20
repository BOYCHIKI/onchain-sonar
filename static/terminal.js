/* Terminal (Hyperliquid): ringkasan, grafik, funding/OI, peta likuidasi paus yang dipantau, heatmap order book yang direkam sendiri, AI thesis. */
Object.assign(I18N.id, {
  "nav.terminal": "Terminal", "tm.title": "Terminal Hyperliquid", "tm.sub": "Perp Hyperliquid: grafik, funding, OI, peta likuidasi paus yang dipantau, dan heatmap order book yang direkam Sonar. Bukan saran finansial.",
  "tm.summary": "Ringkasan", "tm.markets": "Pasar (volume tertinggi)", "tm.chart": "Grafik", "tm.funding": "Funding & Open Interest", "tm.liq": "Peta likuidasi paus", "tm.heat": "Heatmap order book (direkam)",
  "tm.thesis": "AI thesis", "tm.mark": "Harga mark", "tm.chg": "Perubahan 24 jam", "tm.fund": "Funding (per jam · APR)", "tm.oi": "Open interest", "tm.vol": "Volume 24 jam", "tm.whales": "Paus (pantauan) long / short",
  "tm.coin": "Koin", "tm.px": "Harga", "tm.apr": "APR", "tm.loading": "Memuat…", "tm.fail": "Data pasar gagal dimuat.", "tm.oinote": "OI direkam tiap ~5 menit sejak Sonar menyala; baru {0} titik.",
  "tm.liqnote": "{0} posisi paus yang dipantau (bukan seluruh pasar) · long {1} · short {2} dalam ±30% dari harga.", "tm.liqlong": "Likuidasi long (di bawah harga)", "tm.liqshort": "Likuidasi short (di atas harga)", "tm.liqnone": "Belum ada posisi paus dengan harga likuidasi pada koin ini.",
  "tm.heatnote": "Direkam sejak {0} · {1} snapshot (tiap 30 dtk). Hyperliquid hanya memberi 20 level per sisi (tick kasar), jadi jangkauan ±3% dari harga. Makin terang = makin tebal likuiditas yang menunggu di order book (mode Warna bid/ask: hijau = bid, merah = ask).",
  "tm.heatwait": "Perekaman untuk {0} belum cukup (butuh beberapa menit). Koin yang direkam: {1}. Ubah di konfigurasi `terminal.heat_coins`.", "tm.heatoff": "Koin ini tidak direkam. Koin yang direkam: {0}.",
  "tm.hmheat": "Warna panas", "tm.hmside": "Warna bid/ask", "tm.hmprice": "Harga", "tm.hmgain": "Intensitas", "tm.hmdepth": "Kedalaman snapshot", "tm.hmcols": "{0} kolom", "tm.fundlbl": "Funding per jam (APR)", "tm.oilbl": "OI (USD)", "tm.mid": "harga tengah",
});
Object.assign(I18N.en, {
  "nav.terminal": "Terminal", "tm.title": "Hyperliquid Terminal", "tm.sub": "Hyperliquid perps: chart, funding, OI, a liquidation map of the whales Sonar tracks, and an order-book heatmap Sonar records itself. Not financial advice.",
  "tm.summary": "Summary", "tm.markets": "Markets (top volume)", "tm.chart": "Chart", "tm.funding": "Funding & Open Interest", "tm.liq": "Whale liquidation map", "tm.heat": "Order-book heatmap (recorded)",
  "tm.thesis": "AI thesis", "tm.mark": "Mark price", "tm.chg": "24h change", "tm.fund": "Funding (hourly · APR)", "tm.oi": "Open interest", "tm.vol": "24h volume", "tm.whales": "Tracked whales long / short",
  "tm.coin": "Coin", "tm.px": "Price", "tm.apr": "APR", "tm.loading": "Loading…", "tm.fail": "Market data failed to load.", "tm.oinote": "OI is recorded about every 5 min since Sonar started; only {0} points so far.",
  "tm.liqnote": "{0} tracked whale positions (not the whole market) · long {1} · short {2} within ±30% of price.", "tm.liqlong": "Long liquidations (below price)", "tm.liqshort": "Short liquidations (above price)", "tm.liqnone": "No tracked whale position with a liquidation price on this coin yet.",
  "tm.heatnote": "Recorded since {0} · {1} snapshots (every 30 s). Hyperliquid returns only 20 levels per side (coarse ticks), so coverage is about ±3% around price. Brighter = more resting liquidity in the order book (Bid/ask colours mode: green = bids, red = asks).",
  "tm.heatwait": "Not enough recording for {0} yet (needs a few minutes). Recorded coins: {1}. Change in config `terminal.heat_coins`.", "tm.heatoff": "This coin is not recorded. Recorded coins: {0}.",
  "tm.hmheat": "Heat colours", "tm.hmside": "Bid/ask colours", "tm.hmprice": "Price", "tm.hmgain": "Intensity", "tm.hmdepth": "Snapshot depth", "tm.hmcols": "{0} columns", "tm.fundlbl": "Hourly funding (APR)", "tm.oilbl": "OI (USD)", "tm.mid": "mid price",
});

const HL_IV = { minute5: "5m", minute15: "15m", hour1: "1h", hour4: "4h", day1: "1d" };
const HEAT_COINS_DEFAULT = ["BTC", "ETH", "SOL", "HYPE"];
const sgn = v => (v >= 0 ? "+" : "") + v.toFixed(2) + "%";

function fundingSvg(fh, oi) {
  const W = 560, H = 150, rows = fh.slice(-72);
  if (!rows.length) return `<div class="empty">—</div>`;
  const apr = rows.map(r => r.rate * 24 * 365 * 100), mx = Math.max(10, ...apr.map(Math.abs)), bw = (W - 50) / rows.length, mid = H / 2;
  const bars = apr.map((a, i) => `<rect x="${(i * bw).toFixed(1)}" y="${(a >= 0 ? mid - (a / mx) * (mid - 8) : mid).toFixed(1)}" width="${Math.max(1, bw - 1).toFixed(1)}" height="${Math.max(1, Math.abs(a) / mx * (mid - 8)).toFixed(1)}" fill="${a >= 0 ? "var(--g2)" : "var(--red)"}" opacity=".8"/>`).join("");
  let oiSvg = `<div class="muted" style="font-size:12px;margin-top:8px">${T("tm.oinote", oi.length)}</div>`;
  if (oi.length >= 2) {
    const w = 560, h = 90, lo = Math.min(...oi.map(x => x.oi_usd)), hi = Math.max(...oi.map(x => x.oi_usd)), rng = hi - lo || hi || 1;
    const pts = oi.map((x, i) => `${(i / (oi.length - 1) * (w - 50)).toFixed(1)},${(h - 8 - ((x.oi_usd - lo) / rng) * (h - 16)).toFixed(1)}`).join(" ");
    oiSvg = `<div class="muted" style="font:11px var(--mono);margin:10px 0 2px">${T("tm.oilbl")} ${usd(oi[oi.length - 1].oi_usd)} <span class="${oi[oi.length - 1].oi_usd >= oi[0].oi_usd ? "pos" : "neg"}">${sgn((oi[oi.length - 1].oi_usd / oi[0].oi_usd - 1) * 100)}</span></div>
      <svg viewBox="0 0 ${w} ${h}" class="chartsvg"><polyline fill="none" stroke="var(--cyan)" stroke-width="1.6" points="${pts}"/><text x="${w - 48}" y="12" class="clab">${usd(hi)}</text><text x="${w - 48}" y="${h - 4}" class="clab">${usd(lo)}</text></svg>`;
  }
  return `<div class="muted" style="font:11px var(--mono);margin-bottom:2px">${T("tm.fundlbl")}</div><svg viewBox="0 0 ${W} ${H}" class="chartsvg"><line x1="0" x2="${W - 50}" y1="${mid}" y2="${mid}" class="cgrid"/>${bars}
    <text x="${W - 48}" y="14" class="clab">+${mx.toFixed(0)}%</text><text x="${W - 48}" y="${H - 4}" class="clab">−${mx.toFixed(0)}%</text></svg>${oiSvg}`;
}

function liqSvg(liq) {
  const all = liq.bins, idx = all.map((b, i) => (b.long_usd || b.short_usd) ? i : -1).filter(i => i >= 0);
  if (!idx.length) return `<div class="empty">${T("tm.liqnone")}</div>`;
  const markI = Math.max(0, Math.min(all.length - 1, all.findIndex(b => liq.mark >= b.lo && liq.mark < b.hi)));
  const a = Math.max(0, Math.min(idx[0], markI) - 3), z = Math.min(all.length - 1, Math.max(idx[idx.length - 1], markI) + 3);
  const bins = all.slice(a, z + 1);
  const W = 560, padL = 70, padR = 56, n = bins.length, rowH = Math.max(7, Math.min(18, 340 / n)), H = n * rowH + 20, mx = Math.max(...bins.map(b => b.long_usd + b.short_usd)) || 1;
  const rows = [...bins].reverse(), lo = bins[0].lo, hi = bins[n - 1].hi;
  const bars = rows.map((b, i) => {
    const y = 10 + i * rowH, wl = b.long_usd / mx * (W - padL - padR), ws = b.short_usd / mx * (W - padL - padR);
    return (b.long_usd ? `<rect x="${padL}" y="${y}" width="${wl.toFixed(1)}" height="${rowH - 1}" fill="#f59e0b" opacity=".85"><title>${px((b.lo + b.hi) / 2)} · long ${usd(b.long_usd)} · ${b.n}</title></rect>` : "") +
      (b.short_usd ? `<rect x="${padL + wl}" y="${y}" width="${ws.toFixed(1)}" height="${rowH - 1}" fill="#22d3ee" opacity=".85"><title>${px((b.lo + b.hi) / 2)} · short ${usd(b.short_usd)} · ${b.n}</title></rect>` : "");
  }).join("");
  const my = 10 + ((hi - liq.mark) / (hi - lo)) * (n * rowH), tk = [...new Set([0, Math.floor(n / 4), Math.floor(n / 2), Math.floor(3 * n / 4), n - 1])];
  const ticks = tk.map(k => `<text x="4" y="${10 + k * rowH + rowH / 2 + 3}" class="clab">${px((rows[k].lo + rows[k].hi) / 2)}</text>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" class="liqsvg">${ticks}${bars}<line x1="${padL}" x2="${W - padR}" y1="${my}" y2="${my}" stroke="var(--tx)" stroke-dasharray="4 3" opacity=".7"/><text x="${W - padR + 4}" y="${my + 4}" class="clab">${px(liq.mark)}</text></svg>
    <div class="bm-lg"><span class="lg"><i class="lgd" style="background:rgba(245,158,11,.5);border-color:#f59e0b"></i>${T("tm.liqlong")}</span><span class="lg"><i class="lgd" style="background:rgba(34,211,238,.5);border-color:#22d3ee"></i>${T("tm.liqshort")}</span></div>`;
}

const HM_STOPS = [[0, [6, 10, 28, 0]], [0.18, [24, 44, 150, 0.5]], [0.42, [0, 150, 175, 0.82]], [0.68, [245, 214, 40, 0.93]], [1, [255, 255, 255, 1]]];
const HM_LUT = Array.from({ length: 256 }, (_, k) => {
  const v = k / 255; for (let i = 1; i < HM_STOPS.length; i++) if (v <= HM_STOPS[i][0]) { const [a, ca] = HM_STOPS[i - 1], [b, cb] = HM_STOPS[i], f = (v - a) / (b - a || 1); const m = j => ca[j] + (cb[j] - ca[j]) * f; return `rgba(${m(0) | 0},${m(1) | 0},${m(2) | 0},${m(3).toFixed(2)})`; }
  return "rgba(255,255,255,1)";
});
const HM_IV = { 1: ["1m", 1], 6: ["5m", 5], 24: ["15m", 15], 72: ["1h", 60] };

function heatPanel(b, coin) {
  const prefs = { hours: 6, mode: "heat", price: true, gain: 99 };
  try { Object.assign(prefs, JSON.parse(localStorage.getItem("heat:prefs")) || {}); } catch { }
  const save = () => { try { localStorage.setItem("heat:prefs", JSON.stringify(prefs)); } catch { } };
  const hh = +new URLSearchParams(location.search).get("hh"); if ([1, 6, 24, 72].includes(hh)) prefs.hours = hh;   // tautan/tangkapan layar: paksa rentang waktu
  b.innerHTML = `<div class="hp-bar"><div class="pc-tf">${[1, 6, 24, 72].map(h => `<button class="btn ghost sm" type="button" data-hr="${h}">${h === 72 ? "3d" : h + "h"}</button>`).join("")}</div>
    <div class="pc-opts"><select data-hp="mode"><option value="heat">${T("tm.hmheat")}</option><option value="side">${T("tm.hmside")}</option></select>
    <label class="toggle"><input type="checkbox" data-hp="price"> ${T("tm.hmprice")}</label><label class="toggle hp-gain">${T("tm.hmgain")} <input type="range" min="85" max="100" step="1" data-hp="gain"></label></div></div>
    <div class="hp-wrap"><canvas class="hp-main"></canvas><canvas class="hp-over"></canvas><div class="hp-tip"></div></div>
    <div class="hp-leg"><span data-lo></span><i class="hp-grad"></i><span data-hi></span><span class="muted" style="margin-left:auto" data-n></span></div><p class="muted hp-note" style="font-size:11.5px;margin:6px 0 0"></p>`;
  const wrap = b.querySelector(".hp-wrap"), cv = b.querySelector(".hp-main"), ov = b.querySelector(".hp-over"), tip = b.querySelector(".hp-tip"), note = b.querySelector(".hp-note");
  const grad = b.querySelector(".hp-grad"); grad.style.background = `linear-gradient(90deg,#04060a,${HM_STOPS.slice(1).map(s => `rgba(${s[1].slice(0, 3)},${s[1][3]}) ${s[0] * 100}%`).join(",")})`;
  const q = n => b.querySelector(`[data-hp="${n}"]`); q("mode").value = prefs.mode; q("price").checked = prefs.price; q("gain").value = prefs.gain;
  let heat = null, cs = [], civ = 5, L = null, dead = false;
  const dpr = window.devicePixelRatio || 1, PR = 68, PB = 22, PT = 6, H = (n => n >= 150 && n <= 600 ? n : 400)(+new URLSearchParams(location.search).get("hc"));   // hc: tinggi kanvas saat tangkapan layar
  const tf = t => new Date(t * 1000).toLocaleString(LANG === "en" ? "en-GB" : "id-ID", { hour: "2-digit", minute: "2-digit", ...(prefs.hours > 24 ? { day: "2-digit", month: "short" } : {}) });

  function layout() {
    const snaps = heat.snaps, t1 = snaps[snaps.length - 1].t, t0 = Math.max(t1 - prefs.hours * 3600, snaps[0].t);
    let pmin = 1e18, pmax = 0; const vals = [];
    for (const s of snaps) for (const [p, z] of [...s.bids, ...s.asks]) { pmin = Math.min(pmin, p); pmax = Math.max(pmax, p); vals.push(Math.log1p(p * z)); }
    const pad = (pmax - pmin) * 0.02; pmin -= pad; pmax += pad; vals.sort((a, c) => a - c);
    const lo = vals[Math.floor(vals.length * 0.1)] || 0, hi = vals[Math.min(vals.length - 1, Math.floor(vals.length * prefs.gain / 100))] || 1;
    const gaps = snaps.slice(1).map((s, i) => s.t - snaps[i].t).sort((a, c) => a - c), gap = gaps.length ? gaps[Math.floor(gaps.length / 2)] : 60;
    L = { t0, t1, pmin, pmax, lo, hi, gap, Wp: 0, Hp: H - PB - PT };
  }
  const X = t => (t - L.t0) / Math.max(1, L.t1 - L.t0) * L.Wp, Y = p => PT + (L.pmax - p) / (L.pmax - L.pmin) * L.Hp;

  function paint() {
    if (!heat || heat.snaps.length < 2) { cv.style.height = "0"; ov.style.height = "0"; return; }
    const W = wrap.clientWidth || 800; cv.width = ov.width = Math.round(W * dpr); cv.height = ov.height = Math.round(H * dpr); cv.style.height = ov.style.height = H + "px";
    layout(); L.Wp = W - PR;
    const ctx = cv.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    const mut = getComputedStyle(document.documentElement).getPropertyValue("--mut").trim() || "#8793a0";
    ctx.strokeStyle = "rgba(255,255,255,.05)"; ctx.fillStyle = mut; ctx.font = "10px ui-monospace,Menlo,monospace"; ctx.textAlign = "left"; ctx.lineWidth = 1;
    for (let k = 0; k <= 5; k++) { const p = L.pmin + (L.pmax - L.pmin) * k / 5, y = Math.round(Y(p)) + .5; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(L.Wp, y); ctx.stroke(); ctx.fillText(px(p), L.Wp + 6, y + 3); }
    for (let k = 0; k <= 5; k++) { const t = L.t0 + (L.t1 - L.t0) * k / 5, x = Math.round(X(t)) + .5; ctx.beginPath(); ctx.moveTo(x, PT); ctx.lineTo(x, H - PB); ctx.stroke(); ctx.textAlign = k === 0 ? "left" : k === 5 ? "right" : "center"; ctx.fillText(tf(t), x, H - 6); }
    const norm = n => { const v = (Math.log1p(n) - L.lo) / (L.hi - L.lo || 1); return Math.max(0, Math.min(1, v)); };
    const side = prefs.mode === "side";
    heat.snaps.forEach((s, i) => {
      const x0 = X(Math.max(s.t, L.t0)), x1 = X(Math.min(i + 1 < heat.snaps.length ? heat.snaps[i + 1].t : s.t + L.gap, L.t1 + L.gap)), w = Math.max(1, x1 - x0 + 0.6);
      for (const [lv, rgb] of [[s.bids, "34,197,94"], [s.asks, "239,68,68"]]) {
        const a = [...lv].sort((u, v) => u[0] - v[0]);
        a.forEach(([p, z], k) => {
          const tick = k + 1 < a.length ? a[k + 1][0] - p : p - (a[k - 1] ? a[k - 1][0] : p - 1), v = norm(p * z), y0 = Y(p + tick / 2), y1 = Y(p - tick / 2);
          ctx.fillStyle = side ? `rgba(${rgb},${(0.08 + v * 0.9).toFixed(2)})` : HM_LUT[Math.round(Math.pow(v, 1.7) * 255)];
          ctx.fillRect(x0, y0, w, Math.max(1, y1 - y0 + 0.6));
        });
      }
    });
    if (prefs.price && cs.length) {                                                // overlay candle harga
      const cw = Math.max(1.5, (X(L.t0 + civ * 60) - X(L.t0)) * 0.62);
      for (const c of cs) {
        if (c.t + civ * 60 < L.t0 || c.t > L.t1) continue;
        const x = X(c.t + civ * 30), up = c.c >= c.o, col = up ? "rgba(214,255,232,.95)" : "rgba(255,176,176,.95)";
        ctx.strokeStyle = col; ctx.beginPath(); ctx.moveTo(x, Y(c.h)); ctx.lineTo(x, Y(c.l)); ctx.stroke();
        ctx.fillStyle = col; const y0 = Y(Math.max(c.o, c.c)), y1 = Y(Math.min(c.o, c.c)); ctx.fillRect(x - cw / 2, y0, cw, Math.max(1, y1 - y0));
      }
    } else {
      ctx.strokeStyle = "rgba(255,255,255,.8)"; ctx.lineWidth = 1.2; ctx.beginPath(); heat.snaps.forEach((s, i) => { const x = X(s.t), y = Y(s.mid); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.stroke(); ctx.lineWidth = 1;
    }
    const last = heat.snaps[heat.snaps.length - 1].mid, yl = Y(last);                  // label harga terakhir di sumbu kanan
    ctx.strokeStyle = "rgba(255,255,255,.35)"; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(0, yl); ctx.lineTo(L.Wp, yl); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = "#22c55e"; ctx.fillRect(L.Wp + 1, yl - 8, PR - 3, 16); ctx.fillStyle = "#04130a"; ctx.font = "600 10px ui-monospace,monospace"; ctx.textAlign = "left"; ctx.fillText(px(last), L.Wp + 5, yl + 3);
    b.querySelector("[data-lo]").textContent = usd(Math.expm1(L.lo)); b.querySelector("[data-hi]").textContent = usd(Math.expm1(L.hi)); b.querySelector("[data-n]").textContent = T("tm.hmcols", heat.snaps.length);
  }

  ov.addEventListener("mousemove", e => {
    if (!L || !heat || heat.snaps.length < 2) return;
    const r = ov.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    if (x > L.Wp || y < PT || y > H - PB) { clear(); return; }
    const ctx = ov.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, ov.width, ov.height);
    ctx.strokeStyle = "rgba(255,255,255,.55)"; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(x, PT); ctx.lineTo(x, H - PB); ctx.moveTo(0, y); ctx.lineTo(L.Wp, y); ctx.stroke(); ctx.setLineDash([]);
    const t = L.t0 + x / L.Wp * (L.t1 - L.t0), p = L.pmax - (y - PT) / L.Hp * (L.pmax - L.pmin), sn = heat.snaps; let lo = 0, hi = sn.length - 1;
    while (lo < hi) { const m = (lo + hi + 1) >> 1; if (sn[m].t <= t) lo = m; else hi = m - 1; }
    const s = sn[lo], all = [...s.bids.map(v => [v, "bid"]), ...s.asks.map(v => [v, "ask"])]; let best = null;
    for (const [v, side] of all) if (!best || Math.abs(v[0] - p) < Math.abs(best[0][0] - p)) best = [v, side];
    const bid = s.bids.reduce((a, v) => a + v[0] * v[1], 0), ask = s.asks.reduce((a, v) => a + v[0] * v[1], 0);
    tip.style.display = "block"; tip.style.left = Math.min(x + 14, L.Wp - 190) + "px"; tip.style.top = Math.max(4, y - 70) + "px";
    tip.innerHTML = `<div class="muted">${tf(s.t)} · ${px(p)}</div>${best ? `<div><b class="${best[1] === "bid" ? "pos" : "neg"}">${best[1].toUpperCase()}</b> ${px(best[0][0])} · ${usd(best[0][0] * best[0][1])}</div>` : ""}<div class="muted">${T("tm.hmdepth")}: <span class="pos">${usd(bid)}</span> / <span class="neg">${usd(ask)}</span></div>`;
  });
  const clear = () => { tip.style.display = "none"; const c = ov.getContext("2d"); c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, ov.width, ov.height); };
  ov.addEventListener("mouseleave", clear);

  async function load() {
    b.querySelectorAll("[data-hr]").forEach(x => x.classList.toggle("on", +x.dataset.hr === prefs.hours));
    const [ivName, ivMin] = HM_IV[prefs.hours] || HM_IV[6]; civ = ivMin; note.textContent = "…";
    try {
      const cols = Math.min(600, Math.max(120, Math.floor((wrap.clientWidth || 800) / 2.5)));
      const [h, c] = await Promise.all([api(`/api/terminal/heat?coin=${encodeURIComponent(coin)}&hours=${prefs.hours}&cols=${cols}`),
        prefs.price ? api(`/api/terminal/candles?coin=${encodeURIComponent(coin)}&interval=${ivName}&limit=${Math.min(1000, Math.ceil(prefs.hours * 60 / ivMin) + 5)}`).catch(() => ({ candles: [] })) : { candles: [] }]);
      if (dead) return; heat = h; cs = c.candles || [];
      if (h.snaps.length < 2) { note.textContent = h.recording_since == null ? T("tm.heatoff", HEAT_COINS_DEFAULT.join(", ")) : T("tm.heatwait", coin, HEAT_COINS_DEFAULT.join(", ")); paint(); return; }
      note.textContent = T("tm.heatnote", ago(h.recording_since).replace(/ ?(lalu|ago)$/, "") + " " + (LANG === "en" ? "ago" : "lalu"), h.count); paint();
    } catch (e) { note.textContent = e.message; }
  }
  b.querySelectorAll("[data-hr]").forEach(x => x.onclick = () => { prefs.hours = +x.dataset.hr; save(); load(); });
  q("mode").onchange = e => { prefs.mode = e.target.value; save(); paint(); };
  q("price").onchange = e => { prefs.price = e.target.checked; save(); load(); };
  q("gain").oninput = e => { prefs.gain = +e.target.value; save(); paint(); };
  if (window.ResizeObserver) new ResizeObserver(() => { if (heat) paint(); }).observe(wrap);
  load();
  const rt = setInterval(() => { if (!document.body.contains(wrap)) { dead = true; clearInterval(rt); return; } load(); }, 60000);
}

async function pgTerminal(coin) {
  coin = (coin || "BTC").toUpperCase();
  if (window._pc) { try { window._pc.destroy(); } catch { } window._pc = null; }
  const [mk, mt] = await Promise.all([api("/api/terminal/markets"), api(`/api/terminal/market?coin=${encodeURIComponent(coin)}`).catch(e => ({ error: e.message }))]);
  view.innerHTML = `<div class="head"><div><h1 style="display:flex;align-items:center;gap:2px">${tkLogo("hl", coin, coin, 32)}${T("tm.title")} · ${esc(coin)}</h1><p class="sub">${T("tm.sub")}</p></div></div><div id="ws_tm"></div>`;
  if (mt.error) { $("#ws_tm").innerHTML = `<div class="card"><div class="empty neg">${esc(mt.error)}</div></div>`; return; }
  const tiles = m => [[T("tm.mark"), px(m.mark), `<span class="${m.chg24 >= 0 ? "pos" : "neg"}">${sgn(m.chg24)}</span>`],
    [T("tm.fund"), (m.funding * 100).toFixed(4) + "%", `APR ${m.apr}%`], [T("tm.oi"), usd(m.oi_usd), ""], [T("tm.vol"), usd(m.vol24), ""],
    [T("tm.whales"), `${usd(m.whales.long_usd)} / ${usd(m.whales.short_usd)}`, `${m.whales.n_long}L / ${m.whales.n_short}S`]];
  const marketsHtml = (rows) => `<div class="tw tw-scroll"><table><thead><tr><th>${T("tm.coin")}</th><th class="r">${T("tm.px")}</th><th class="r">24h</th><th class="r">${T("tm.apr")}</th></tr></thead><tbody>
    ${rows.map(r => `<tr class="click${r.coin === coin ? " sel" : ""}" data-h="#/terminal/${esc(r.coin)}"><td>${tkLogo("hl", r.coin, r.coin, 18)}<b class="mono">${esc(r.coin)}</b></td><td class="r mono">${px(r.mark)}</td><td class="r mono ${r.chg24 >= 0 ? "pos" : "neg"}">${sgn(r.chg24)}</td><td class="r mono ${r.apr >= 0 ? "" : "neg"}" title="OI ${usd(r.oi_usd)}">${r.apr}%</td></tr>`).join("")}</tbody></table></div>`;
  const ws = workspace($("#ws_tm"), "terminal", [
    { id: "summary", size: 12, title: () => `${T("tm.summary")} <span class="mono">${esc(coin)}</span>`, render: b => { b.innerHTML = `<div class="tiles">${tiles(mt).map(t => `<div class="tile"><div class="k">${t[0]}</div><div class="v">${t[1]}</div><div class="s">${t[2]}</div></div>`).join("")}</div>`; } },
    {
      id: "chart", size: 9, title: () => T("tm.chart"), render: b => {
        if (window._pc) { try { window._pc.destroy(); } catch { } }
        window._pc = proChart(b, { symbol: coin, refreshMs: 15000, fetch: (tf, agg, limit) => api(`/api/terminal/candles?coin=${encodeURIComponent(coin)}&interval=${HL_IV[tf + agg] || "15m"}&limit=${limit}`) });
      },
    },
    { id: "markets", size: 3, title: () => T("tm.markets"), render: b => { b.innerHTML = marketsHtml(mk.markets); } },
    { id: "funding", size: 6, title: () => T("tm.funding"), render: b => { b.innerHTML = fundingSvg(mt.funding_history, mt.oi_history); } },
    {
      id: "liq", size: 6, title: () => T("tm.liq"), render: b => {
        const l = mt.liq; b.innerHTML = liqSvg(l) + `<p class="muted" style="font-size:11.5px;margin:6px 0 0">${T("tm.liqnote", l.positions_with_liq, usd(l.long_usd), usd(l.short_usd))}</p>`;
      },
    },
    { id: "heat", size: 12, title: () => T("tm.heat"), render: b => heatPanel(b, coin) },
    { id: "thesis", size: 12, title: () => T("tm.thesis"), render: b => thesisPanel(b, () => ({ scope: "market", coin })) },
  ]);
  $("#ws_tm").addEventListener("click", e => { const tr = e.target.closest("tr.click[data-h]"); if (tr) location.hash = tr.dataset.h; });
  clearInterval(timer);
  timer = setInterval(async () => {
    try {
      const [m2, mk2] = await Promise.all([api(`/api/terminal/market?coin=${encodeURIComponent(coin)}`), api("/api/terminal/markets")]);
      Object.assign(mt, m2); mk.markets = mk2.markets;
      ws.set("summary", `<div class="tiles">${tiles(mt).map(t => `<div class="tile"><div class="k">${t[0]}</div><div class="v">${t[1]}</div><div class="s">${t[2]}</div></div>`).join("")}</div>`);
      ws.set("markets", marketsHtml(mk.markets));
    } catch { }
  }, 15000);
}
