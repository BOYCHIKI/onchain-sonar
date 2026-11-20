/* Grafik harga memakai TradingView Lightweight Charts (open source, Apache-2.0; vendor/lightweight-charts) dengan data OHLCV pool dari GeckoTerminal.
   Catatan: widget TradingView penuh hanya untuk simbol yang ada di data TradingView (bursa besar); token meme DEX umumnya tidak ada di sana. */
Object.assign(I18N.id, {
  "pc.candle": "Candle", "pc.line": "Garis", "pc.area": "Area", "pc.log": "Log", "pc.vol": "Volume", "pc.ma": "MA 20/50", "pc.fit": "Pas", "pc.full": "Layar penuh",
  "pc.credit": "Grafik oleh TradingView Lightweight Charts™", "pc.type": "Jenis grafik", "pc.change": "perubahan",
});
Object.assign(I18N.en, {
  "pc.candle": "Candles", "pc.line": "Line", "pc.area": "Area", "pc.log": "Log", "pc.vol": "Volume", "pc.ma": "MA 20/50", "pc.fit": "Fit", "pc.full": "Fullscreen",
  "pc.credit": "Chart by TradingView Lightweight Charts™", "pc.type": "Chart type", "pc.change": "change",
});
const PC_TFS = [["5m", "minute", 5], ["15m", "minute", 15], ["1h", "hour", 1], ["4h", "hour", 4], ["1d", "day", 1]];

function proChart(box, o) {
  const LW = window.LightweightCharts;
  let prefs = { tf: 1, type: "candle", log: false, vol: true, ma: false };
  try { Object.assign(prefs, JSON.parse(localStorage.getItem("chart:prefs")) || {}); } catch { }
  const savePrefs = () => { try { localStorage.setItem("chart:prefs", JSON.stringify(prefs)); } catch { } };
  box.innerHTML = `<div class="pc"><div class="pc-bar"><div class="pc-tf">${PC_TFS.map((t, i) => `<button type="button" class="btn ghost sm" data-tf="${i}">${t[0]}</button>`).join("")}</div>
    <div class="pc-opts"><select data-o="type" title="${T("pc.type")}"><option value="candle">${T("pc.candle")}</option><option value="line">${T("pc.line")}</option><option value="area">${T("pc.area")}</option></select>
      <label class="toggle"><input type="checkbox" data-o="log"> ${T("pc.log")}</label><label class="toggle"><input type="checkbox" data-o="vol"> ${T("pc.vol")}</label><label class="toggle"><input type="checkbox" data-o="ma"> ${T("pc.ma")}</label>
      <button type="button" class="btn ghost sm" data-o="fit">${T("pc.fit")}</button><button type="button" class="btn ghost sm" data-o="full" title="${T("pc.full")}">⛶</button></div></div>
    <div class="pc-wrap"><div class="pc-legend"></div><div class="pc-canvas"></div></div><div class="pc-note muted"></div>
    <div class="muted pc-credit"><a href="https://www.tradingview.com/lightweight-charts/" target="_blank" rel="noopener">${T("pc.credit")}</a></div></div>`;
  const root = box.querySelector(".pc"), cv = root.querySelector(".pc-canvas"), legend = root.querySelector(".pc-legend"), note = root.querySelector(".pc-note");
  const sel = root.querySelector('[data-o="type"]'), cb = n => root.querySelector(`[data-o="${n}"]`);
  sel.value = prefs.type; cb("log").checked = prefs.log; cb("vol").checked = prefs.vol; cb("ma").checked = prefs.ma;
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  let chart = null, main = null, vol = null, ma1 = null, ma2 = null, candles = [], dead = false;

  if (!LW) { cv.innerHTML = `<div class="empty">${T("intel.chartfail")}</div>`; return { destroy() { } }; }
  const colors = () => ({ up: css("--g2") || "#4ade80", down: css("--red") || "#ef4444", text: css("--mut") || "#8a978f", grid: css("--line2") || "rgba(255,255,255,.07)", tx: css("--tx") || "#e6ede8" });
  function build() {
    if (chart) chart.remove();
    const c = colors();
    chart = LW.createChart(cv, {
      autoSize: true, layout: { background: { type: "solid", color: "transparent" }, textColor: c.text, fontFamily: "ui-monospace,Menlo,monospace", fontSize: 11 },
      grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } }, rightPriceScale: { borderColor: c.grid, mode: prefs.log ? 1 : 0 },
      timeScale: { borderColor: c.grid, timeVisible: true, secondsVisible: false }, crosshair: { mode: LW.CrosshairMode.Normal },
      localization: { locale: LANG === "en" ? "en-GB" : "id-ID", priceFormatter: v => (v < 0 ? "" : pf(v)) },   // tanpa label harga negatif di sumbu
    });
    const nonNeg = { autoscaleInfoProvider: orig => { const r = orig(); if (r && r.priceRange && r.priceRange.minValue < 0) r.priceRange.minValue = 0; return r; } };
    const add = (S, legacy, opt) => chart.addSeries ? chart.addSeries(S, opt) : chart[legacy](opt);
    const lo = candles.length ? Math.min(...candles.map(x => x.l)) : 1, prec = Math.min(12, Math.max(2, 3 - Math.floor(Math.log10(Math.max(lo, 1e-12))))), fmt = { type: "price", precision: prec, minMove: Math.pow(10, -prec) };
    if (prefs.type === "candle") main = add(LW.CandlestickSeries, "addCandlestickSeries", { upColor: c.up, downColor: c.down, borderVisible: false, wickUpColor: c.up, wickDownColor: c.down, priceFormat: fmt, ...nonNeg });
    else if (prefs.type === "area") main = add(LW.AreaSeries, "addAreaSeries", { lineColor: c.up, topColor: c.up + "55", bottomColor: c.up + "05", lineWidth: 2, priceFormat: fmt, ...nonNeg });
    else main = add(LW.LineSeries, "addLineSeries", { color: c.up, lineWidth: 2, priceFormat: fmt, ...nonNeg });
    vol = add(LW.HistogramSeries, "addHistogramSeries", { priceFormat: { type: "volume" }, priceScaleId: "", lastValueVisible: false, priceLineVisible: false, visible: prefs.vol });
    vol.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    ma1 = add(LW.LineSeries, "addLineSeries", { color: "#f59e0b", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, visible: prefs.ma, priceFormat: fmt });
    ma2 = add(LW.LineSeries, "addLineSeries", { color: "#a78bfa", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, visible: prefs.ma, priceFormat: fmt });
    chart.subscribeCrosshairMove(p => showLegend(p && p.time ? candles.find(x => x.t === p.time) : null));
    fill(); chart.timeScale().fitContent();
  }
  const sma = (n) => candles.map((x, i) => i + 1 < n ? null : { time: x.t, value: candles.slice(i + 1 - n, i + 1).reduce((a, y) => a + y.c, 0) / n }).filter(Boolean);
  function fill() {
    const c = colors();
    main.setData(candles.map(x => prefs.type === "candle" ? { time: x.t, open: x.o, high: x.h, low: x.l, close: x.c } : { time: x.t, value: x.c }));
    vol.setData(candles.map(x => ({ time: x.t, value: x.v, color: (x.c >= x.o ? c.up : c.down) + "66" })));
    ma1.setData(sma(20)); ma2.setData(sma(50)); showLegend(null);
  }
  const pf = v => { const a = Math.abs(v); if (!(a > 0)) return "0"; const d = a >= 1 ? 2 : Math.min(12, 3 - Math.floor(Math.log10(a))); return v.toFixed(d); };
  function showLegend(k) {
    const x = k || candles[candles.length - 1]; if (!x) { legend.innerHTML = ""; return; }
    const ch = (x.c / x.o - 1) * 100, up = x.c >= x.o;
    legend.innerHTML = `<b>${esc(o.symbol || "")}</b> <span>O ${pf(x.o)}</span> <span>H ${pf(x.h)}</span> <span>L ${pf(x.l)}</span> <span>C ${pf(x.c)}</span> <span class="${up ? "pos" : "neg"}">${ch >= 0 ? "+" : ""}${ch.toFixed(2)}%</span>`;
  }
  let loading = 0;
  async function load() {
    const tok = ++loading, [, tf, agg] = PC_TFS[prefs.tf];
    root.querySelectorAll("[data-tf]").forEach(b => b.classList.toggle("on", +b.dataset.tf === prefs.tf));
    note.textContent = "…";
    try {
      const r = await o.fetch(tf, agg, 300);
      if (tok !== loading || dead) return;
      candles = r.candles || [];
      if (!candles.length) { note.textContent = T("intel.nochart"); }
      else {
        const peak = Math.max(...candles.map(x => x.h)), last = candles[candles.length - 1].c, d = (last / peak - 1) * 100;
        note.innerHTML = `<span class="${d <= -50 ? "neg" : d <= -20 ? "warnc" : "muted"}">${T("intel.dd", d.toFixed(1))}</span>${r.stale ? " · cache" : ""}`;
      }
      build();
    } catch (e) {
      if (tok !== loading || dead) return;
      const rl = e.message === "rate_limited";
      note.innerHTML = `${rl ? T("intel.ratelimit") : T("intel.chartfail")} <button class="btn ghost sm" type="button" data-retry>${T("intel.retry")}</button>`;
      note.querySelector("[data-retry]").onclick = load;
      if (rl && !load.auto) { load.auto = true; setTimeout(() => { if (!dead) load(); }, 6000); }
    }
  }
  root.querySelectorAll("[data-tf]").forEach(b => b.onclick = () => { prefs.tf = +b.dataset.tf; savePrefs(); load(); });
  sel.onchange = () => { prefs.type = sel.value; savePrefs(); if (candles.length) build(); };
  cb("log").onchange = e => { prefs.log = e.target.checked; savePrefs(); if (chart) chart.priceScale("right").applyOptions({ mode: prefs.log ? 1 : 0 }); };
  cb("vol").onchange = e => { prefs.vol = e.target.checked; savePrefs(); if (vol) vol.applyOptions({ visible: prefs.vol }); };
  cb("ma").onchange = e => { prefs.ma = e.target.checked; savePrefs(); if (ma1) { ma1.applyOptions({ visible: prefs.ma }); ma2.applyOptions({ visible: prefs.ma }); } };
  cb("fit").onclick = () => chart && chart.timeScale().fitContent();
  cb("full").onclick = () => { if (document.fullscreenElement) document.exitFullscreen(); else root.requestFullscreen?.(); };
  async function refresh() {
    if (dead || !chart) return;
    const [, tf, agg] = PC_TFS[prefs.tf];
    try { const r = await o.fetch(tf, agg, 300); if (!dead && r.candles && r.candles.length) { candles = r.candles; fill(); } } catch { }
  }
  const rt = o.refreshMs ? setInterval(refresh, o.refreshMs) : null;
  load();
  return { destroy() { dead = true; if (rt) clearInterval(rt); try { chart && chart.remove(); } catch { } chart = null; } };
}
