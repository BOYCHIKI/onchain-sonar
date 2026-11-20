/* Strip ticker tipis di atas halaman (gaya terminal): harga + perubahan 24 jam koin utama dan skor panas pasar meme. Data dari endpoint yang sudah ada. */
(() => {
  const FIRST = ["BTC", "ETH", "SOL", "HYPE"];
  const fmt = v => (v >= 1000 ? v.toLocaleString("en-US", { maximumFractionDigits: 0 }) : v >= 1 ? v.toFixed(2) : v.toPrecision(4));
  async function tick() {
    const box = document.getElementById("ticker"); if (!box) return;
    try {
      const [mk, ht] = await Promise.all([fetch("/api/terminal/markets").then(r => r.ok ? r.json() : null), fetch("/api/heat").then(r => r.ok ? r.json() : null).catch(() => null)]);
      if (!mk || !mk.markets) return;
      const items = FIRST.map(c => mk.markets.find(m => m.coin === c)).filter(Boolean);
      const col = !ht ? "var(--mut)" : ht.score >= 70 ? "var(--g2)" : ht.score >= 50 ? "var(--amber)" : ht.score >= 30 ? "var(--cyan)" : "var(--mut)";
      box.innerHTML = items.map(m => `<a class="tk-i" href="#/terminal/${encodeURIComponent(m.coin)}">${tkLogo("hl", m.coin, m.coin, 15)}<b>${m.coin}</b><span class="mono">${fmt(m.mark)}</span><span class="mono ${m.chg24 >= 0 ? "pos" : "neg"}">${(m.chg24 >= 0 ? "+" : "") + m.chg24.toFixed(2)}%</span></a>`).join("")
        + (ht ? `<a class="tk-i tk-heat" href="#/beranda" title="${(typeof T === "function" ? T("heat.title") + " · " + T("heat.tip") : "Market heat").replace(/"/g, "&quot;")}"><b>HEAT</b><span class="mono" style="color:${col}">${ht.score}</span><i class="tk-dot" style="background:${col}"></i></a>` : "");
    } catch { /* ticker hanya pelengkap */ }
  }
  const start = () => { tick(); setInterval(tick, 20000); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();

/* tooltip ikon "?": satu kotak mengambang, diposisikan agar selalu di dalam layar */
(() => {
  let box;
  const show = el => {
    if (!box) { box = document.createElement("div"); box.id = "tipbox"; document.body.appendChild(box); }
    box.textContent = el.dataset.tip || ""; box.style.display = "block";
    const r = el.getBoundingClientRect(), b = box.getBoundingClientRect();
    const left = Math.max(8, Math.min(innerWidth - b.width - 8, r.left + r.width / 2 - b.width / 2));
    const top = r.top - b.height - 8 >= 8 ? r.top - b.height - 8 : r.bottom + 8;
    box.style.left = left + "px"; box.style.top = top + "px";
  };
  const hide = () => { if (box) box.style.display = "none"; };
  document.addEventListener("mouseover", e => { const t = e.target.closest && e.target.closest(".tip"); if (t) show(t); });
  document.addEventListener("mouseout", e => { if (e.target.closest && e.target.closest(".tip")) hide(); });
  document.addEventListener("focusin", e => { const t = e.target.closest && e.target.closest(".tip"); if (t) show(t); });
  document.addEventListener("focusout", hide);
  document.addEventListener("scroll", hide, true);
})();
