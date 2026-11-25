/* Intel: kartu panas pasar, pencarian token, case file (bukti + grafik harga + peta relasi wallet + linimasa).
   Dimuat SEBELUM app.js; memakai helper global app.js (api, T, view, esc, short, usd, px, ago, toast, $) saat dipanggil. */
Object.assign(I18N.id, {
  "nav.intel": "Intel", "intel.title": "Intel Token", "intel.sub": "Case file: bukti, relasi wallet, dan grafik harga. Heuristik dari data Sonar, bukan saran finansial.",
  "intel.search": "Cari simbol / nama / alamat…", "intel.go": "Buka", "intel.chain": "Chain (untuk alamat 0x)", "intel.recent": "Token yang dikenal Sonar (paling berisiko dulu)",
  "intel.none": "Tidak ada hasil. Tempel alamat token lalu tekan Buka.", "intel.unknown": "Token ini belum dikenal Sonar.", "intel.scan": "Pindai token ini",
  "intel.queued": "Dijadwalkan. Muat ulang beberapa menit lagi.", "intel.back": "← Intel", "intel.verdict": "Skor risiko", "intel.liq": "Likuiditas", "intel.fdv": "FDV",
  "intel.vol": "Vol 24 jam", "intel.bs": "Beli / jual 1 jam", "intel.age": "Umur pool", "intel.chart": "Grafik harga", "intel.nochart": "Tidak ada data grafik (pool belum dikenal).",
  "intel.evidence": "Bukti", "intel.noevid": "Tidak ada indikator.", "intel.map": "Peta relasi wallet", "intel.maphelp": "Ukuran gelembung = % suplai. Warna = kelompok. Garis panah = didanai oleh (hanya bila ada bukti on-chain). Geser peta, Ctrl + scroll atau tombol +/− untuk zoom, klik gelembung untuk detail.",
  "intel.timeline": "Linimasa event", "intel.notl": "Belum ada event untuk token ini.", "intel.prov": "Sumber data", "intel.copied": "Alamat disalin",
  "intel.ratelimit": "Sumber data (GeckoTerminal) sedang membatasi permintaan. Coba lagi sebentar.", "intel.retry": "Coba lagi", "intel.chartfail": "Data grafik gagal dimuat.",
  "src.sol_rpc": "Pemindaian RPC Solana (mint, pemegang, bundle)", "src.etherscan": "Etherscan V2 (transfer, deployer, pembeli awal)", "src.geckoterminal": "GeckoTerminal (pool, likuiditas, transaksi 1 jam)", "src.events": "Event Sonar (linimasa)",
  "intel.dd": "Dari puncak jendela ke harga terakhir: {0}%", "bm.search": "Cari alamat / label…", "bm.hidepool": "Sembunyikan pool", "bm.load": "Muat {0} pemegang terbesar",
  "bm.refresh": "Segarkan peta", "bm.toomany": "Token ini punya terlalu banyak akun (> 5000): daftar penuh tidak bisa diambil, menampilkan grafik RPC.", "bm.status": "{0} dari {1} pemegang · sumber {2}", "bm.status2": "{0} wallet · sumber {1}",
  "bm.cached": "dari cache ({0} lalu)", "bm.supply": "Suplai", "bm.value": "Nilai", "bm.group": "Kelompok", "bm.fundedby": "Didanai oleh", "bm.funds": "Mendanai",
  "lg.cluster": "Pendana sama", "lg.labeled": "Berlabel (garis putih)", "intel.summary": "Ringkasan", "home.stats": "Ringkasan pasar", "home.risky": "Token paling berisiko (dikenal Sonar)", "intel.disc": "Heuristik: pola yang sering muncul pada peluncuran bermasalah. Bukan bukti niat jahat dan bukan saran finansial.",
  "lv.high": "TINGGI", "lv.medium": "SEDANG", "lv.low": "RENDAH", "lv.unknown": "?", "sev.crit": "Kritis", "sev.warn": "Waspada", "sev.info": "Info", "sev.ok": "Aman",
  "lg.token": "Token", "lg.creator": "Pembuat", "lg.bundle": "Bundle", "lg.sniper": "Sniper", "lg.holder": "Pemegang", "lg.pool": "Pool (dugaan)", "lg.funder": "Pendana", "lg.buyer": "Pembeli awal",
  "heat.title": "Panas pasar (meme)", "heat.sub": "Aktivitas peluncuran, tekanan beli, kualitas likuiditas, dan porsi token berisiko.", "heat.cold": "Dingin", "heat.cool": "Sejuk",
  "heat.warm": "Hangat", "heat.hot": "Panas", "heat.activity": "Aktivitas", "heat.pressure": "Tekanan beli", "heat.quality": "Likuiditas", "heat.danger": "Token berisiko",
  "heat.raw": "{0} pool baru/jam · beli {1}% · {2} pool aktif", "heat.hist": "7 hari",
  "heat.tipt": "Cara membaca skor 0–100",
  "heat.tip": "Mengukur seberapa ramai pasar MEME (bukan volatilitas harga). Bobot: Aktivitas 35% (pool baru 1 jam terakhir vs rata-rata 24 jam; 2x rata-rata = penuh) · Tekanan beli 30% (porsi beli vs jual; 40% = 0, 65% = penuh) · Likuiditas 20% (porsi pool aktif dengan likuiditas ≥ $25K) · Token berisiko 15% (makin sedikit token berisiko tinggi, makin baik). Level: <30 Dingin, 30–49 Sejuk, 50–69 Hangat, 70+ Panas. Hanya dari pool yang dilihat Sonar; bukan saran finansial.",
  "ind.scan": "Belum selesai dipindai: status {0}. Bukti belum lengkap.", "ind.mint_auth": "Mint authority masih aktif: penerbit bisa mencetak token baru dan mengencerkan pemegang.",
  "ind.mint_auth.ok": "Mint authority sudah dicabut: suplai tidak bisa ditambah.", "ind.freeze_auth": "Freeze authority aktif: penerbit bisa membekukan akun token tertentu.",
  "ind.creator": "Pembuat tidak terdeteksi (token terlalu tua atau di luar jangkauan pemindaian); analisis bundle tidak tersedia.",
  "ind.dev_history": "Pembuat ini membuat {0} token lain yang dipindai Sonar; {1} bermasalah (risiko tinggi atau pemegang besar sudah menjual).", "ind.dev_history.info": "Pembuat ini membuat {0} token lain yang dipindai Sonar; tidak ada yang bermasalah (riwayat bisa tidak lengkap).",
  "ind.sniper_state": "Wallet sniper/bundle memegang {0}% suplai (puncak {1}%).", "ind.sniper_state.crit": "Wallet sniper/bundle mulai keluar: kini {0}% suplai dari puncak {1}%. Pemegang lain berisiko menjadi likuiditas keluar.",
  "ind.creator_sold": "Pembuat melepas sebagian besar: kini {0}% vs puncak {1}% (turun {2} poin).", "ind.creator_hold": "Pembuat memegang {0}% suplai (puncak {1}%).",
  "ind.concentration": "10 pemegang terbesar (di luar pool) memegang {0}% suplai.", "ind.concentration.ok": "Konsentrasi pemegang wajar: 10 teratas (di luar pool) memegang {0}%.",
  "ind.bundle": "{0} wallet membeli di slot peluncuran dan memegang {1}% suplai.", "ind.same_slot": "{0} wallet membeli tepat di slot peluncuran (pola paket transaksi).",
  "ind.snipers": "Sniper: {0} wallet membeli beberapa slot setelah peluncuran ({1}% suplai).", "ind.linked_creator": "Wallet bundle didanai pembuat: kemungkinan satu pelaku.",
  "ind.linked_groups": "{0} kelompok wallet bundle didanai sumber yang sama (kemungkinan satu pelaku).", "ind.cluster_sold": "Klaster dev menjual: kini {0}% vs puncak {1}%.",
  "ind.no_sells": "{0} pembelian dan 0 penjualan dalam 1 jam: pola khas honeypot.", "ind.low_liq": "Likuiditas pool tipis (${0}): harga mudah bergeser, sulit keluar.",
  "ind.fdv_liq": "FDV ${0} = {1}x likuiditas: kapitalisasi sulit direalisasikan.",
  "ind.dev_alloc": "Deployer + wallet terhubung pernah menguasai {0}% suplai ({1} wallet terhubung).", "ind.dev_out": "Klaster dev melepas token: {0}% dijual di DEX, {1}% dipindahkan keluar.",
  "ind.dev_pool": "{0}% suplai masuk pool dari klaster dev (indikasi penarikan likuiditas).", "ind.insiders": "{0} wallet didanai langsung oleh deployer (kemungkinan satu pelaku).",
  "ind.approx": "Data dev parsial: daftar transfer terpotong atau ada celah.", "ind.cluster": "Klaster {0}: {1} pembeli awal didanai sumber yang sama.",
});
Object.assign(I18N.en, {
  "nav.intel": "Intel", "intel.title": "Token Intel", "intel.sub": "Case file: evidence, wallet links and price chart. Heuristics from Sonar data, not financial advice.",
  "intel.search": "Search symbol / name / address…", "intel.go": "Open", "intel.chain": "Chain (for 0x addresses)", "intel.recent": "Tokens known to Sonar (riskiest first)",
  "intel.none": "No results. Paste a token address and press Open.", "intel.unknown": "Sonar does not know this token yet.", "intel.scan": "Scan this token",
  "intel.queued": "Queued. Reload in a few minutes.", "intel.back": "← Intel", "intel.verdict": "Risk score", "intel.liq": "Liquidity", "intel.fdv": "FDV",
  "intel.vol": "24h volume", "intel.bs": "Buys / sells 1h", "intel.age": "Pool age", "intel.chart": "Price chart", "intel.nochart": "No chart data (pool not known yet).",
  "intel.evidence": "Evidence", "intel.noevid": "No indicators.", "intel.map": "Wallet relationship map", "intel.maphelp": "Bubble size = % of supply. Colour = group. Arrow = funded by (only where on-chain evidence exists). Drag the map, Ctrl + scroll or the +/− buttons to zoom, click a bubble for details.",
  "intel.timeline": "Event timeline", "intel.notl": "No events for this token yet.", "intel.prov": "Data sources", "intel.copied": "Address copied",
  "intel.ratelimit": "The data source (GeckoTerminal) is rate-limiting requests. Try again shortly.", "intel.retry": "Retry", "intel.chartfail": "Chart data failed to load.",
  "src.sol_rpc": "Solana RPC scan (mint, holders, bundle)", "src.etherscan": "Etherscan V2 (transfers, deployer, early buyers)", "src.geckoterminal": "GeckoTerminal (pool, liquidity, 1h trades)", "src.events": "Sonar events (timeline)",
  "intel.dd": "From window peak to last price: {0}%", "bm.search": "Search address / label…", "bm.hidepool": "Hide pool", "bm.load": "Load top {0} holders",
  "bm.refresh": "Refresh map", "bm.toomany": "This token has too many accounts (> 5000): the full list cannot be fetched, showing the RPC graph.", "bm.status": "{0} of {1} holders · source {2}", "bm.status2": "{0} wallets · source {1}",
  "bm.cached": "from cache ({0} ago)", "bm.supply": "Supply", "bm.value": "Value", "bm.group": "Group", "bm.fundedby": "Funded by", "bm.funds": "Funds",
  "lg.cluster": "Same funder", "lg.labeled": "Labelled (white ring)", "intel.summary": "Summary", "home.stats": "Market summary", "home.risky": "Riskiest tokens (known to Sonar)", "intel.disc": "Heuristic: patterns that often appear in problematic launches. Not proof of bad intent and not financial advice.",
  "lv.high": "HIGH", "lv.medium": "MEDIUM", "lv.low": "LOW", "lv.unknown": "?", "sev.crit": "Critical", "sev.warn": "Warning", "sev.info": "Info", "sev.ok": "OK",
  "lg.token": "Token", "lg.creator": "Creator", "lg.bundle": "Bundle", "lg.sniper": "Sniper", "lg.holder": "Holder", "lg.pool": "Pool (probable)", "lg.funder": "Funder", "lg.buyer": "Early buyer",
  "heat.title": "Market heat (memes)", "heat.sub": "Launch activity, buy pressure, liquidity quality and share of risky tokens.", "heat.cold": "Cold", "heat.cool": "Cool",
  "heat.warm": "Warm", "heat.hot": "Hot", "heat.activity": "Activity", "heat.pressure": "Buy pressure", "heat.quality": "Liquidity", "heat.danger": "Risky tokens",
  "heat.raw": "{0} new pools/h · {1}% buys · {2} active pools", "heat.hist": "7 days",
  "heat.tipt": "How to read the 0–100 score",
  "heat.tip": "Measures how busy the MEME market is (not price volatility). Weights: Activity 35% (new pools in the last hour vs the 24h average; 2x average = full) · Buy pressure 30% (share of buys vs sells; 40% = 0, 65% = full) · Liquidity 20% (share of active pools with ≥ $25K liquidity) · Risky tokens 15% (fewer high-risk tokens = better). Bands: <30 Cold, 30–49 Cool, 50–69 Warm, 70+ Hot. Based only on pools Sonar has seen; not financial advice.",
  "ind.scan": "Scan not finished: status {0}. Evidence is incomplete.", "ind.mint_auth": "Mint authority still active: the issuer can mint new tokens and dilute holders.",
  "ind.mint_auth.ok": "Mint authority revoked: supply cannot be increased.", "ind.freeze_auth": "Freeze authority active: the issuer can freeze specific token accounts.",
  "ind.creator": "Creator not detected (token too old or outside scan range); bundle analysis unavailable.",
  "ind.dev_history": "This creator made {0} other token(s) Sonar scanned; {1} had problems (high risk or big holders dumped).", "ind.dev_history.info": "This creator made {0} other token(s) Sonar scanned; none had problems (history may be incomplete).",
  "ind.sniper_state": "Sniper/bundle wallets hold {0}% of supply (peak {1}%).", "ind.sniper_state.crit": "Sniper/bundle wallets are exiting: now {0}% of supply from a {1}% peak. Other holders risk becoming exit liquidity.",
  "ind.creator_sold": "Creator sold most of the position: now {0}% vs peak {1}% (down {2} points).", "ind.creator_hold": "Creator holds {0}% of supply (peak {1}%).",
  "ind.concentration": "Top 10 holders (excluding pool) hold {0}% of supply.", "ind.concentration.ok": "Holder concentration looks normal: top 10 (excluding pool) hold {0}%.",
  "ind.bundle": "{0} wallets bought in the launch slot and hold {1}% of supply.", "ind.same_slot": "{0} wallets bought exactly in the launch slot (bundled-transaction pattern).",
  "ind.snipers": "Snipers: {0} wallet(s) bought a few slots after launch ({1}% of supply).", "ind.linked_creator": "Bundle wallets were funded by the creator: likely one actor.",
  "ind.linked_groups": "{0} groups of bundle wallets share a funder (likely one actor).", "ind.cluster_sold": "Dev cluster sold: now {0}% vs peak {1}%.",
  "ind.no_sells": "{0} buys and 0 sells in 1 hour: typical honeypot pattern.", "ind.low_liq": "Thin pool liquidity (${0}): price moves easily, hard to exit.",
  "ind.fdv_liq": "FDV ${0} = {1}x liquidity: market cap is hard to realise.",
  "ind.dev_alloc": "Deployer + linked wallets once controlled {0}% of supply ({1} linked wallets).", "ind.dev_out": "Dev cluster is offloading: {0}% sold on DEX, {1}% moved out.",
  "ind.dev_pool": "{0}% of supply entered the pool from the dev cluster (possible liquidity pull).", "ind.insiders": "{0} wallets were funded directly by the deployer (likely one actor).",
  "ind.approx": "Partial dev data: transfer list truncated or has gaps.", "ind.cluster": "Cluster {0}: {1} early buyers funded by the same source.",
});

const NETWORK_OF = { 1: "eth", 56: "bsc", 8453: "base", 42161: "arbitrum", 10: "optimism", 137: "polygon_pos", 43114: "avax" };
const fillT = (tpl, p) => tpl.replace(/\{(\d+)\}/g, (_, i) => { const v = (p || [])[+i]; return typeof v === "number" && Math.abs(v) >= 1000 ? v.toLocaleString("en-US") : (v ?? ""); });
const indText = i => { const t = I18N[LANG]["ind." + i.id + "." + i.severity] ?? I18N[LANG]["ind." + i.id]; return t ? fillT(t, i.p) : i.detail; };
const lvBadge = l => `<span class="badge b-${l === "high" ? "gD" : l === "medium" ? "gC" : l === "low" ? "gA" : "g0"}">${T("lv." + (l || "unknown"))}</span>`;

/* ---------- panas pasar ---------- */
function heatBody(h) {
  const s = h.score, col = s >= 70 ? "var(--g2)" : s >= 50 ? "var(--amber)" : s >= 30 ? "var(--cyan)" : "var(--mut)";
  const a = Math.PI * (1 - s / 100), x = 100 + 80 * Math.cos(a), y = 100 - 80 * Math.sin(a);
  const gauge = `<svg viewBox="0 0 200 122" class="gauge"><path d="M20 100 A80 80 0 0 1 180 100" fill="none" stroke="var(--line2)" stroke-width="12" stroke-linecap="round"/>
    ${s > 0 ? `<path d="M20 100 A80 80 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)}" fill="none" stroke="${col}" stroke-width="12" stroke-linecap="round"/>` : ""}
    <text x="100" y="94" text-anchor="middle" class="gv" fill="currentColor">${s}</text><text x="100" y="116" text-anchor="middle" class="gl" fill="${col}">${T("heat." + h.label)}</text></svg>`;
  const c = h.components, comp = [["activity", c.activity, 0], ["pressure", c.pressure, 0], ["quality", c.quality, 0], ["danger", c.danger, 1]]
    .map(([k, v, bad]) => `<div class="hrow"><span>${T("heat." + k)}</span><div class="hbar"><i style="width:${Math.round(v * 100)}%;background:${bad ? "var(--red)" : "var(--g)"}"></i></div></div>`).join("");
  const hist = (h.history || []).slice(-96), sp = hist.length > 1 ? (() => {
    const w = 220, ht = 44, mx = i => (i / (hist.length - 1)) * w, my = v => ht - 4 - (v / 100) * (ht - 8);
    return `<svg viewBox="0 0 ${w} ${ht}" class="spark"><polyline fill="none" stroke="${col}" stroke-width="1.6" points="${hist.map((p, i) => mx(i).toFixed(1) + "," + my(p[1]).toFixed(1)).join(" ")}"/></svg>`;
  })() : "";
  const r = h.raw, pct = r.buys + r.sells ? Math.round(r.buys / (r.buys + r.sells) * 100) : 0;
  return `<div class="heatgrid"><div>${gauge}</div><div class="hcomp">${comp}</div>
    <div class="hside"><div class="muted" style="font-size:11.5px">${T("heat.raw", r.new_1h, pct, r.active_pools)}</div>${sp}<div class="muted" style="font-size:10.5px">${T("heat.hist")}</div></div></div>
    <p class="muted" style="font-size:11.5px;margin:10px 0 0">${T("heat.sub")} <span class="tip" tabindex="0" role="note" aria-label="${esc(T("heat.tipt"))}" data-tip="${esc(T("heat.tip"))}">?</span></p>`;
}

/* ---------- peta gelembung (canvas: pan, zoom, pilih, sorot kelompok) ---------- */
const BM_COL = { creator: "#ef4444", bundle: "#f59e0b", sniper: "#a78bfa", pool: "#8a978f", holder: "#64748b", funder: "#22d3ee", buyer: "#60a5fa" };
const BM_PAL = ["#22d3ee", "#f472b6", "#60a5fa", "#a3e635", "#fb923c", "#c084fc", "#2dd4bf", "#facc15"];
const hashStr = t => { let h = 0; for (let i = 0; i < t.length; i++) h = (h * 31 + t.charCodeAt(i)) >>> 0; return h; };
const bmColor = n => n.group && n.group.startsWith("f:") ? BM_PAL[hashStr(n.group) % BM_PAL.length] : BM_COL[n.group || n.type] || BM_COL.holder;
const rgba = (hex, a) => { const v = parseInt(hex.slice(1), 16); return `rgba(${v >> 16},${(v >> 8) & 255},${v & 255},${a})`; };
function normMap(g) {
  const nodes = g.nodes.filter(n => n.type !== "token").map(n => ({ ...n, group: n.group || (["creator", "bundle", "sniper", "pool"].includes(n.type) ? n.type : null) }));
  const ids = new Set(nodes.map(n => n.id));
  return { nodes, edges: g.edges.filter(e => e.kind !== "holds" && ids.has(e.source) && ids.has(e.target)) };
}

function bubbleCanvas(box, input) {
  box.innerHTML = `<div class="bmc"><canvas></canvas><div class="bmc-tip"></div><div class="bmc-ctl"><button type="button" data-z="in">+</button><button type="button" data-z="out">−</button><button type="button" data-z="fit">⤢</button></div></div>
    <div class="bm-lg"></div><div class="bm-sel"></div>`;
  const wrap = box.querySelector(".bmc"), cv = wrap.querySelector("canvas"), ctx = cv.getContext("2d"), tip = wrap.querySelector(".bmc-tip"), legend = box.querySelector(".bm-lg"), selBox = box.querySelector(".bm-sel");
  let nodes = [], edges = [], byId = {}, view = { k: 1, x: 0, y: 0 }, sel = null, hover = null, hidePool = false, W = 600, H = 400, raf = 0;
  const dpr = window.devicePixelRatio || 1, ptrs = new Map();
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || "#888";

  function resize() {
    W = wrap.clientWidth || 600; H = Math.max(340, Math.min(600, Math.round(W * 0.74)));
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.height = H + "px"; cv.style.width = "100%";
  }
  function visible() { return nodes.filter(n => !(hidePool && n.type === "pool")); }
  function pack() {
    const order = [...nodes].sort((a, b) => b.r - a.r), anchor = {}, CELL = 150, grid = new Map();
    let frontier = 0;   // CELL >= 2 x radius maks + celah
    const key = (cx, cy) => cx + "," + cy;
    const free = (x, y, r) => {
      const cx = Math.floor(x / CELL), cy = Math.floor(y / CELL);
      for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) { const arr = grid.get(key(cx + i, cy + j)); if (arr) for (const p of arr) if ((p.x - x) ** 2 + (p.y - y) ** 2 < (p.r + r + 1.4) ** 2) return false; }
      return true;
    };
    for (const n of order) {
      const anchored = !!(n.group && anchor[n.group]), base = anchored ? anchor[n.group] : { x: 0, y: 0 };
      let rad = anchored ? 0 : Math.max(0, frontier - 28), ang = 0, done = false;   // dari pusat: lanjut dari garis depan yang sudah terisi
      for (let s = 0; s < 40000 && !done; s++) {            // spiral rapat dari titik acuan; langkah busur ~ ukuran gelembung
        const x = base.x + rad * Math.cos(ang), y = base.y + rad * Math.sin(ang);
        if (free(x, y, n.r)) { n.x = x; n.y = y; done = true; break; }
        const dA = Math.min(0.6, (n.r + 1.2) / Math.max(rad, n.r * 2));
        ang += dA; rad += (2 * n.r + 2.4) * dA / (2 * Math.PI);
      }
      if (!done) { n.x = base.x + rad; n.y = base.y; }
      if (!anchored) frontier = Math.max(frontier, Math.hypot(n.x, n.y));
      const k = key(Math.floor(n.x / CELL), Math.floor(n.y / CELL)); if (!grid.has(k)) grid.set(k, []); grid.get(k).push(n);
      if (n.group && !anchor[n.group]) anchor[n.group] = n;
    }
  }
  function fit() {
    const vs = visible(); if (!vs.length) return;
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    vs.forEach(n => { x0 = Math.min(x0, n.x - n.r); y0 = Math.min(y0, n.y - n.r); x1 = Math.max(x1, n.x + n.r); y1 = Math.max(y1, n.y + n.r); });
    const k = Math.min(W / (x1 - x0 + 40), H / (y1 - y0 + 40));
    view = { k, x: W / 2 - ((x0 + x1) / 2) * k, y: H / 2 - ((y0 + y1) / 2) * k };
    schedule();
  }
  function setData(d) {
    const dd = d.nodes ? d : { nodes: [], edges: [] };
    nodes = dd.nodes.map(n => ({ ...n, r: n.pct == null ? 5 : Math.max(3.4, Math.min(64, Math.sqrt(Math.max(n.pct, 0)) * 8.2)) }));
    byId = Object.fromEntries(nodes.map(n => [n.id, n]));
    edges = dd.edges.filter(e => byId[e.source] && byId[e.target]);
    sel = null; selBox.innerHTML = "";
    pack(); resize(); fit(); drawLegend();
  }
  function drawLegend() {
    const gs = new Set(nodes.map(n => n.group && n.group.startsWith("f:") ? "cluster" : (n.group || n.type)));
    const names = { creator: "lg.creator", bundle: "lg.bundle", sniper: "lg.sniper", pool: "lg.pool", cluster: "lg.cluster", holder: "lg.holder", funder: "lg.funder", buyer: "lg.buyer" };
    const dotCol = { cluster: BM_PAL[0] };
    legend.innerHTML = Object.keys(names).filter(k => gs.has(k)).map(k => `<span class="lg"><i class="lgd" style="background:${rgba(dotCol[k] || BM_COL[k], .3)};border-color:${dotCol[k] || BM_COL[k]}"></i>${T(names[k])}</span>`).join("") +
      (nodes.some(n => n.label_name) ? `<span class="lg"><i class="lgd" style="border-color:#fff"></i>${T("lg.labeled")}</span>` : "");
  }
  function schedule() { if (!raf) raf = requestAnimationFrame(() => { raf = 0; draw(); }); }
  function inGroup(n) { return sel && (n === sel || (sel.group && n.group === sel.group)); }
  function draw() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    ctx.save(); ctx.translate(view.x, view.y); ctx.scale(view.k, view.k);
    const k = view.k, tx = css("--tx"), vs = visible(), show = new Set(vs.map(n => n.id));
    ctx.lineCap = "round";
    for (const e of edges) {
      if (!show.has(e.source) || !show.has(e.target)) continue;
      const A = byId[e.source], B = byId[e.target], on = !sel || inGroup(A) || inGroup(B);
      const dx = B.x - A.x, dy = B.y - A.y, d = Math.hypot(dx, dy) || 1, ux = dx / d, uy = dy / d, x1 = A.x + ux * A.r, y1 = A.y + uy * A.r, x2 = B.x - ux * B.r, y2 = B.y - uy * B.r;
      ctx.globalAlpha = on ? 0.7 : 0.08; ctx.strokeStyle = e.kind === "created" ? "#ef4444" : "#22d3ee"; ctx.fillStyle = ctx.strokeStyle; ctx.lineWidth = 1.3 / k;
      ctx.setLineDash(e.kind === "funded" ? [5 / k, 3 / k] : []); ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); ctx.setLineDash([]);
      const hl = 7 / k; ctx.beginPath(); ctx.moveTo(x2, y2); ctx.lineTo(x2 - ux * hl - uy * hl * 0.45, y2 - uy * hl + ux * hl * 0.45); ctx.lineTo(x2 - ux * hl + uy * hl * 0.45, y2 - uy * hl - ux * hl * 0.45); ctx.closePath(); ctx.fill();
    }
    for (const n of [...vs].sort((a, b) => b.r - a.r)) {
      const col = bmColor(n);
      ctx.globalAlpha = !sel || inGroup(n) ? 1 : 0.16;
      ctx.beginPath(); ctx.arc(n.x, n.y, n.r, 0, 6.2832); ctx.fillStyle = rgba(col, n.type === "pool" ? 0.08 : 0.26); ctx.fill();
      ctx.lineWidth = (n === sel ? 3 : n === hover ? 2.4 : 1.5) / k; ctx.strokeStyle = n.label_name ? "#ffffff" : col;
      ctx.setLineDash(n.type === "pool" ? [4 / k, 3 / k] : []); ctx.stroke(); ctx.setLineDash([]);
      if (n.r * k >= 15 && n.pct != null) { ctx.fillStyle = tx; ctx.textAlign = "center"; ctx.textBaseline = "middle"; const fs = Math.min(n.r * 0.55, 13 / k); ctx.font = `600 ${fs}px ui-monospace,Menlo,monospace`; ctx.fillText(n.pct >= 10 ? n.pct.toFixed(0) + "%" : n.pct.toFixed(1) + "%", n.x, n.y); }
    }
    ctx.restore(); ctx.globalAlpha = 1;
  }
  const toWorld = (mx, my) => [(mx - view.x) / view.k, (my - view.y) / view.k];
  function hit(mx, my) {
    const [wx, wy] = toWorld(mx, my); let best = null;
    for (const n of visible()) if ((n.x - wx) ** 2 + (n.y - wy) ** 2 <= n.r ** 2 && (!best || n.r < best.r)) best = n;
    return best;
  }
  function zoomAt(mx, my, f) { const k = Math.max(0.05, Math.min(60, view.k * f)), r = k / view.k; view.x = mx - (mx - view.x) * r; view.y = my - (my - view.y) * r; view.k = k; schedule(); }
  function describe(n) {
    const g = n.group || n.type, members = n.group ? nodes.filter(m => m.group === n.group) : [n], tot = members.reduce((a, m) => a + (m.pct || 0), 0);
    const inc = edges.filter(e => e.target === n.id).map(e => byId[e.source]), out = edges.filter(e => e.source === n.id).map(e => byId[e.target]);
    selBox.innerHTML = `<div class="bm-card"><div><b>${esc(n.label_name || short(n.id, 6))}</b> <span class="muted">${esc(T("lg." + (g.startsWith("f:") ? "cluster" : g)))}</span></div>
      <div class="mono" style="word-break:break-all;font-size:11.5px;margin:4px 0">${esc(n.id)}</div>
      <div class="bm-kv">${n.pct != null ? `<span>${T("bm.supply")} <b>${n.pct.toFixed(n.pct >= 1 ? 2 : 3)}%</b></span>` : ""}${n.usd ? `<span>${T("bm.value")} <b>${usd(n.usd)}</b></span>` : ""}
      ${n.group ? `<span>${T("bm.group")} <b>${members.length}</b> · <b>${tot.toFixed(1)}%</b></span>` : ""}${inc.length ? `<span>${T("bm.fundedby")} <b>${esc(short(inc[0].id, 4))}</b></span>` : ""}${out.length ? `<span>${T("bm.funds")} <b>${out.length}</b></span>` : ""}</div>
      <div style="margin-top:6px"><button class="btn ghost sm" type="button" data-cp="${esc(n.id)}">${T("wd.copy")}</button> <a class="btn ghost sm" href="https://solscan.io/account/${esc(n.id)}" target="_blank" rel="noopener">Solscan</a></div></div>`;
    const b = selBox.querySelector("[data-cp]"); if (b) b.onclick = () => navigator.clipboard?.writeText(n.id).then(() => toast(T("intel.copied")));
  }
  let drag = null;
  cv.style.touchAction = "pan-y";   // geser vertikal menggulir halaman; geser horizontal menggeser peta; tombol +/- untuk zoom
  cv.addEventListener("pointerdown", e => { cv.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, { x: e.offsetX, y: e.offsetY }); drag = { moved: 0, x: e.offsetX, y: e.offsetY, pinch: ptrs.size === 2 ? Math.hypot(...[...ptrs.values()].reduce((a, p, i) => i ? [p.x - a.x, p.y - a.y] : p, 0)) : 0 }; });
  cv.addEventListener("pointermove", e => {
    const p = ptrs.get(e.pointerId);
    if (p && ptrs.size === 2) {
      ptrs.set(e.pointerId, { x: e.offsetX, y: e.offsetY }); const [a, b] = [...ptrs.values()], d = Math.hypot(a.x - b.x, a.y - b.y);
      if (drag && drag.pinch) { zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, d / drag.pinch); drag.moved = 99; } if (drag) drag.pinch = d; return;
    }
    if (p && drag) { const dx = e.offsetX - drag.x, dy = e.offsetY - drag.y; drag.moved += Math.abs(dx) + Math.abs(dy); if (drag.moved > 4) { view.x += dx; view.y += dy; schedule(); } drag.x = e.offsetX; drag.y = e.offsetY; ptrs.set(e.pointerId, { x: e.offsetX, y: e.offsetY }); tip.style.display = "none"; return; }
    const n = hit(e.offsetX, e.offsetY); if (n !== hover) { hover = n; schedule(); }
    if (n) { tip.style.display = "block"; tip.style.left = Math.min(e.offsetX + 12, W - 190) + "px"; tip.style.top = Math.max(e.offsetY - 8, 4) + "px"; tip.innerHTML = `<b>${esc(n.label_name || short(n.id, 5))}</b>${n.pct != null ? " · " + n.pct.toFixed(2) + "%" : ""}<br><span class="muted">${esc(T("lg." + ((n.group || n.type).startsWith("f:") ? "cluster" : (n.group || n.type))))}</span>`; } else tip.style.display = "none";
    cv.style.cursor = n ? "pointer" : "grab";
  });
  const up = e => { const moved = drag ? drag.moved : 99; ptrs.delete(e.pointerId); if (!ptrs.size) { if (moved <= 4) { const n = hit(e.offsetX, e.offsetY); sel = n === sel ? null : n; if (sel) describe(sel); else selBox.innerHTML = ""; schedule(); } drag = null; } };
  cv.addEventListener("pointerup", up); cv.addEventListener("pointercancel", e => { ptrs.delete(e.pointerId); drag = null; });
  cv.addEventListener("pointerleave", () => { hover = null; tip.style.display = "none"; schedule(); });
  cv.addEventListener("wheel", e => { if (!(e.ctrlKey || e.metaKey)) return; e.preventDefault(); zoomAt(e.offsetX, e.offsetY, Math.pow(1.0015, -e.deltaY)); }, { passive: false });   // roda biasa = scroll halaman
  wrap.querySelectorAll("[data-z]").forEach(b => b.onclick = () => { const z = b.dataset.z; if (z === "fit") fit(); else zoomAt(W / 2, H / 2, z === "in" ? 1.4 : 1 / 1.4); });
  if (window.ResizeObserver) new ResizeObserver(() => { const w = wrap.clientWidth; if (w && Math.abs(w - W) > 2) { resize(); fit(); } }).observe(wrap);
  setData(input);
  return {
    setData, fit,
    setHidePool(b) { hidePool = b; fit(); },
    focus(q) {
      q = (q || "").trim().toLowerCase(); if (!q) { sel = null; selBox.innerHTML = ""; schedule(); return false; }
      const n = nodes.find(m => m.id.toLowerCase().startsWith(q) || (m.label_name || "").toLowerCase().includes(q)) || nodes.find(m => m.id.toLowerCase().includes(q));
      if (!n) return false; sel = n; describe(n); view.k = Math.max(view.k, 2); view.x = W / 2 - n.x * view.k; view.y = H / 2 - n.y * view.k; schedule(); return true;
    },
  };
}

/* ---------- papan klaster: tampilan utama siapa memegang apa (ringan, tanpa canvas) ---------- */
Object.assign(I18N.id, {
  "board.title": "Papan klaster", "board.linked": "Pasokan terhubung", "board.linkedsub": "dikuasai kelompok yang saling terhubung", "board.wallets": "{0} wallet", "board.wallet1": "1 wallet",
  "board.others": "Holder lain", "board.top": "Holder teratas", "board.show": "Tampilkan di peta", "board.pool": "Tidak dihitung: pool likuiditas {0}%", "board.none": "Belum ada kelompok wallet terhubung untuk token ini.",
  "board.openmap": "Buka tampilan gelembung", "board.mapnote": "Tampilan gelembung berat dan opsional. Papan klaster di atas sudah merangkum siapa memegang apa.", "board.risk": "Risiko",
  "board.r.high": "tinggi", "board.r.medium": "sedang", "board.r.low": "rendah", "board.members": "Anggota", "board.funded": "didanai oleh", "board.of": "dari suplai",
});
Object.assign(I18N.en, {
  "board.title": "Cluster board", "board.linked": "Linked supply", "board.linkedsub": "held by connected wallet groups", "board.wallets": "{0} wallets", "board.wallet1": "1 wallet",
  "board.others": "Other holders", "board.top": "Top holders", "board.show": "Show on map", "board.pool": "Not counted: liquidity pool {0}%", "board.none": "No connected wallet groups found for this token yet.",
  "board.openmap": "Open bubble view", "board.mapnote": "The bubble view is heavy and optional. The cluster board above already summarises who holds what.", "board.risk": "Risk",
  "board.r.high": "high", "board.r.medium": "medium", "board.r.low": "low", "board.members": "Members", "board.funded": "funded by", "board.of": "of supply",
});
function clusterBoard(box, graph, onMap) {
  const d = normMap(graph), nodes = d.nodes, pool = nodes.filter(n => n.type === "pool").reduce((a, n) => a + (n.pct || 0), 0);
  const gm = new Map(), LINKED = new Set(["creator", "bundle", "sniper", "cluster"]);
  for (const n of nodes) {
    if (n.type === "pool") continue;
    const k = n.group || n.type || "holder", kind = k.startsWith("f:") ? "cluster" : k;
    const lk = LINKED.has(kind) ? k : "others";
    let g = gm.get(lk); if (!g) { g = { k: lk, kind: lk === "others" ? "others" : kind, nodes: [], pct: 0, col: lk === "others" ? BM_COL.holder : bmColor(n) }; gm.set(lk, g); }
    g.nodes.push(n); g.pct += n.pct || 0;
  }
  const all = [...gm.values()].sort((a, b) => b.pct - a.pct), linked = all.filter(g => g.kind !== "others"), others = gm.get("others");
  let ci = 0; linked.forEach(g => { g.name = g.kind === "cluster" ? `${T("lg.cluster")} #${++ci}` : T("lg." + g.kind); });
  const total = all.reduce((a, g) => a + g.pct, 0) || 1, linkedPct = linked.reduce((a, g) => a + g.pct, 0);
  const risk = p => p >= 10 ? "high" : p >= 3 ? "medium" : "low", pf = p => p >= 10 ? p.toFixed(1) : p.toFixed(2);
  const src = ids => { const s = new Set(ids), e = d.edges.find(x => s.has(x.target) && !s.has(x.source)); return e ? short(e.source, 4) : null; };
  const R = 62, C = 2 * Math.PI * R; let off = 0;
  const segs = all.filter(g => g.pct > 0).map(g => { const len = (g.pct / total) * C, s = `<circle r="${R}" cx="80" cy="80" fill="none" stroke="${g.col}" stroke-width="20" stroke-dasharray="${Math.max(0, len - 1.5).toFixed(2)} ${(C - len + 1.5).toFixed(2)}" stroke-dashoffset="${(-off).toFixed(2)}" transform="rotate(-90 80 80)"/>`; off += len; return s; }).join("");
  const ring = `<svg viewBox="0 0 160 160" class="cb-ring"><circle r="${R}" cx="80" cy="80" fill="none" stroke="var(--line2)" stroke-width="20"/>${segs}
    <text x="80" y="78" text-anchor="middle" class="cb-big" fill="currentColor">${linkedPct.toFixed(linkedPct >= 10 ? 0 : 1)}%</text><text x="80" y="97" text-anchor="middle" class="cb-sm" fill="var(--mut)">${T("board.linked")}</text></svg>`;
  const card = g => {
    const ids = g.nodes.map(n => n.id), f = src(ids), rk = risk(g.pct), members = [...g.nodes].sort((a, b) => (b.pct || 0) - (a.pct || 0)).slice(0, 8);
    return `<details class="cb-card"><summary><i class="cb-dot" style="background:${g.col}"></i><span class="cb-name">${esc(g.name)}</span>
      <span class="cb-pct mono">${pf(g.pct)}%</span><span class="badge b-${rk === "high" ? "SELL" : rk === "medium" ? "REDUCE" : "BUY"}">${T("board.r." + rk)}</span>
      <div class="cb-bar"><i style="width:${Math.min(100, g.pct / (linked[0].pct || 1) * 100).toFixed(1)}%;background:${g.col}"></i></div>
      <span class="cb-meta muted">${(g.nodes.length === 1 ? T("board.wallet1") : T("board.wallets", g.nodes.length))}${f ? ` · ${T("board.funded")} <span class="mono">${esc(f)}</span>` : ""}</span></summary>
      <div class="cb-mem">${members.map(n => `<div class="cb-row"><span class="mono">${esc(n.label_name || short(n.id, 5))}</span><span class="mono muted">${n.pct != null ? pf(n.pct) + "%" : "—"}</span>
        <button class="btn ghost sm" type="button" data-cp="${esc(n.id)}">${T("wd.copy")}</button><button class="btn ghost sm" type="button" data-map="${esc(n.id)}">${T("board.show")}</button></div>`).join("")}</div></details>`;
  };
  const top = nodes.filter(n => n.type !== "pool" && n.pct != null).sort((a, b) => b.pct - a.pct).slice(0, 8);
  const colOf = n => (linked.find(g => g.nodes.includes(n)) || { col: BM_COL.holder }).col;
  box.innerHTML = `<div class="cb"><div class="cb-l">${ring}${pool ? `<p class="muted cb-note">${T("board.pool", pool.toFixed(1))}</p>` : ""}<p class="muted cb-note">${T("board.linkedsub")}</p></div>
    <div class="cb-r">${linked.length ? linked.map(card).join("") : `<div class="empty">${T("board.none")}</div>`}
      ${others && others.pct > 0 ? `<div class="cb-oth muted"><i class="cb-dot" style="background:${BM_COL.holder}"></i>${T("board.others")} · ${(others.nodes.length === 1 ? T("board.wallet1") : T("board.wallets", others.nodes.length))} · <b class="mono">${pf(others.pct)}%</b></div>` : ""}</div></div>
    ${top.length ? `<h3 class="cb-h">${T("board.top")}</h3><div class="tw"><table><tbody>${top.map((n, i) => `<tr><td class="muted">${i + 1}</td><td><i class="cb-dot" style="background:${colOf(n)}"></i><span class="mono">${esc(n.label_name || short(n.id, 6))}</span></td><td class="r mono">${pf(n.pct)}%</td>
      <td class="r"><button class="btn ghost sm" type="button" data-cp="${esc(n.id)}">${T("wd.copy")}</button></td></tr>`).join("")}</tbody></table></div>` : ""}`;
  box.querySelectorAll("[data-cp]").forEach(b => b.onclick = e => { e.preventDefault(); navigator.clipboard?.writeText(b.dataset.cp).then(() => toast(T("intel.copied"))); });
  box.querySelectorAll("[data-map]").forEach(b => b.onclick = () => onMap && onMap(b.dataset.map));
}

/* ---------- Command Center (Home): kartu prioritas "apa yang penting sekarang?" ---------- */
Object.assign(I18N.id, {
  "cc.title": "Command Center", "cc.calm": "Tenang. Tidak ada yang melewati ambang alert saat ini.", "cc.more": "+{0} lagi",
  "cc.move": "{0} {1} {2}% dalam 24 jam", "cc.up": "naik", "cc.down": "turun", "cc.move.s": "Harga mark ${0}. Ketuk untuk membuka Terminal.",
  "cc.funding": "Funding {0} {1}% APR", "cc.fund.p": "Long membayar short: posisi long ramai.", "cc.fund.n": "Short membayar long: posisi short ramai.",
  "cc.liq": "{0} {1} paus terlikuidasi dalam ±{2}% dari harga {3}", "cc.liq.s": "{0} posisi yang dipantau (bukan seluruh pasar).", "cc.short": "SHORT", "cc.long": "LONG",
  "cc.risky": "{0} token berisiko tinggi dipindai dalam 24 jam", "cc.risky.s": "Tertinggi: {0} · risiko {1}/100",
  "cc.dev": "Dev {0} · {1}", "cc.dev.s": "{0} dalam 6 jam terakhir. Ketuk untuk detail.", "cc.dv.SNIPER_EXIT": "sniper/bundle keluar", "cc.dv.DEV_SELL": "menjual", "cc.dv.DEV_MOVE": "memindahkan token", "cc.dv.DEV_SPLIT": "memecah wallet", "cc.dv.DEV_LP": "menarik likuiditas",
  "cc.whale": "Paus {0} {1} {2} · {3}", "cc.whale.s": "Dalam 1 jam terakhir.", "cc.heat": "Pasar meme {0} (skor {1})", "cc.heat.s": "Lihat Radar Meme.",
  "cc.sev.high": "penting", "cc.sev.med": "perhatikan", "cc.sev.info": "info",
});
Object.assign(I18N.en, {
  "cc.title": "Command Center", "cc.calm": "All quiet. Nothing crosses your alert thresholds right now.", "cc.more": "+{0} more",
  "cc.move": "{0} {1} {2}% in 24h", "cc.up": "up", "cc.down": "down", "cc.move.s": "Mark ${0}. Tap to open the Terminal.",
  "cc.funding": "{0} funding {1}% APR", "cc.fund.p": "Longs pay shorts: crowded long.", "cc.fund.n": "Shorts pay longs: crowded short.",
  "cc.liq": "{0} of whale {1}s liquidate within ±{2}% of {3}", "cc.liq.s": "{0} tracked position(s), not the whole market.", "cc.short": "SHORT", "cc.long": "LONG",
  "cc.risky": "{0} high-risk token(s) scanned in 24h", "cc.risky.s": "Highest: {0} · risk {1}/100",
  "cc.dev": "Dev {0} · {1}", "cc.dev.s": "{0} within the last 6 hours. Tap for details.", "cc.dv.SNIPER_EXIT": "snipers/bundle exiting", "cc.dv.DEV_SELL": "selling", "cc.dv.DEV_MOVE": "moving tokens", "cc.dv.DEV_SPLIT": "splitting wallets", "cc.dv.DEV_LP": "pulling liquidity",
  "cc.whale": "Whale {0} {1} {2} · {3}", "cc.whale.s": "Within the last hour.", "cc.heat": "Meme market is {0} (score {1})", "cc.heat.s": "See Meme Radar.",
  "cc.sev.high": "important", "cc.sev.med": "watch", "cc.sev.info": "info",
});
function commandBody(d) {
  const px = v => v >= 1000 ? v.toLocaleString("en-US", { maximumFractionDigits: 0 }) : v >= 1 ? v.toFixed(2) : v.toPrecision(4);
  const txt = c => {
    switch (c.t) {
      case "move": return [T("cc.move", c.coin, T(c.chg > 0 ? "cc.up" : "cc.down"), Math.abs(c.chg).toFixed(2)), T("cc.move.s", px(c.mark))];
      case "funding": return [T("cc.funding", c.coin, (c.apr > 0 ? "+" : "") + c.apr), T(c.apr > 0 ? "cc.fund.p" : "cc.fund.n")];
      case "liq": return [T("cc.liq", usd(c.usd), T(c.side === "short" ? "cc.short" : "cc.long"), c.span, c.coin), T("cc.liq.s", c.n)];
      case "conf": return [T("cc.conf", c.coin, T("cf." + c.label), (c.bias > 0 ? "+" : "") + c.bias), T("cc.conf.s", c.conviction)];
      case "risky": return [T("cc.risky", c.n), T("cc.risky.s", c.symbol, c.risk)];
      case "dev": return [T("cc.dev", T("cc.dv." + c.type), c.symbol), T("cc.dev.s", c.pct != null ? c.pct + "% " + (LANG === "id" ? "suplai," : "of supply,") : "")];
      case "whale": return [T("cc.whale", c.type, c.coin, c.side, usd(c.usd)), T("cc.whale.s")];
      default: return [T("cc.heat", T("heat." + c.label), c.score), T("cc.heat.s")];
    }
  };
  window.ccTxt = txt;
  if (!d.cards.length) return `<div class="cc-calm"><i class="cb-dot" style="background:var(--g)"></i>${T("cc.calm")}</div>`;
  return `<div class="cc">${d.cards.map(c => { const [t, s] = txt(c); return `<a class="cc-card sev-${c.sev}" href="${esc(c.href)}"><span class="cc-sev">${T("cc.sev." + c.sev)}</span><div class="cc-t">${c.coin && ["move", "funding", "liq", "conf"].includes(c.t) ? tkLogo("hl", c.coin, c.coin, 20) : ""}${esc(t)}</div><div class="cc-s">${esc(s)}</div></a>`; }).join("")}</div>${d.total > d.cards.length ? `<p class="muted" style="font-size:11.5px;margin:10px 0 0">${T("cc.more", d.total - d.cards.length)}</p>` : ""}`;
}

/* ---------- Konfluensi: satu arah + keyakinan per koin, setiap faktor terlihat ---------- */
Object.assign(I18N.id, {
  "oc.title": "Hasil sinyal meme", "oc.none": "Belum ada sinyal yang diukur. Hasil muncul setelah sinyal meme berumur 1 jam.", "oc.tracked": "{0} sinyal dilacak. Harga diukur ulang setelah 1, 6 dan 24 jam.", "oc.all": "Semua", "oc.clean": "Tanpa peringatan", "oc.flagged": "Dengan peringatan", "oc.spike": "Lonjakan aktivitas", "oc.med": "Keyakinan sedang", "oc.low": "Keyakinan rendah", "oc.up": "naik", "oc.med2": "median", "oc.rug": "ambruk", "oc.few": "Sampel baru {0}: belum cukup", "oc.note": "Sel baru ditampilkan bila sampel minimal {0}. ambruk = turun 50% atau lebih. Harga publik tertunda, tanpa biaya dan slippage. Bukan prediksi dan bukan saran finansial.",
  "nav.dompet": "Dompet", "wl.title": "Kategori dompet", "wl.sub": "Dev, bot, smart money dan whale dipisah supaya jelas siapa mereka. Setiap dompet disertai alasannya.", "wl.dev": "Dev", "wl.bot": "Bot", "wl.smart": "Smart money", "wl.whale": "Whale", "wl.d_dev": "pembuat token yang dipindai Sonar", "wl.d_bot": "bot/MM dan sniper peluncuran", "wl.d_smart": "trader berkualitas dan profit", "wl.d_whale": "akun besar yang dipantau", "wl.wallet": "Dompet", "wl.chain": "Jaringan", "wl.why": "Alasan", "wl.addr": "Alamat", "wl.empty": "Belum ada dompet di kategori ini.", "wl.note": "Kategori adalah heuristik dari data yang dikumpulkan Sonar, bukan fakta dan bukan saran finansial. Satu dompet bisa masuk beberapa kategori.",
  "pf.title": "Profil langsung", "pf.nochart": "Belum ada data PnL untuk periode ini.", "pf.value": "Nilai", "pf.entry": "Entry", "pf.liq": "Likuidasi", "pf.margin": "Margin", "pf.fund": "Funding", "pf.nopos": "Tidak ada posisi terbuka.", "pf.px": "Harga", "pf.when": "Waktu", "pf.noord": "Tidak ada order terbuka.", "pf.dir": "Arah", "pf.nofill": "Belum ada fill.", "pf.fund7": "Funding 7 hari:", "pf.amt": "Jumlah", "pf.rate": "Rate", "pf.nofund": "Tidak ada funding 7 hari terakhir.", "pf.type": "Jenis", "pf.noled": "Tidak ada deposit/penarikan 90 hari terakhir.", "pf.equity": "Ekuitas akun", "pf.wd": "bisa ditarik", "pf.posval": "Nilai posisi", "pf.lev": "leverage", "pf.marginused": "Margin terpakai", "pf.bias": "Bias arah", "pf.perf": "Win rate", "pf.pnl": "PnL perp", "pf.all": "Semua", "pf.t.pos": "Posisi", "pf.t.ord": "Order terbuka", "pf.t.fil": "Fill terbaru", "pf.t.fun": "Funding", "pf.t.led": "Deposit & penarikan", "pf.partial": "Sebagian data gagal dimuat:", "pf.note": "Data langsung dari API publik Hyperliquid, diambil saat halaman dibuka. Bukan saran finansial.", "pf.b.long": "Condong long", "pf.b.short": "Condong short", "pf.b.neutral": "Netral", "pf.b.flat": "Tanpa posisi",
  "evm.title": "Dompet EVM yang dipantau", "evm.sub": "Ketik nama .eth atau alamat 0x. Transfer token masuk/keluar dicatat (Blockscout, publik). Nama ENS dipakai sebagai nama dompet.", "evm.ph": "requisiem.eth atau 0x...", "evm.label": "Label (opsional)", "evm.add": "Pantau", "evm.none": "Belum ada dompet EVM yang dipantau.", "evm.recent": "Transfer terbaru", "evm.added": "Dipantau:",
  "rk.all": "Semua platform", "rk.platform": "Platform", "rk.profit": "Profit", "rk.where": "Bermain di", "rk.track": "Pantau", "rk.tracked": "dipantau", "rk.added": "Dompet ditambahkan ke pantauan", "rk.empty": "Belum ada data peringkat untuk filter ini. Hyperliquid terisi dari leaderboard publik; Solana DEX terisi bertahap dari Helius; Solana KOL butuh kunci MadeOnSol (Pengaturan).", "rk.note": "Peringkat profit dari data publik yang tersedia, tanpa market maker yang terdeteksi. Profit besar bisa karena keberuntungan atau bot. Platform lain belum punya sumber data di Sonar. Bukan saran finansial.", "wl.rank": "Peringkat", "wl.d_rank": "profit terbesar per platform",
  "set.mos": "MadeOnSol (peringkat KOL Solana)", "set.mossub": "Peringkat KOL Solana berdasarkan PnL (7 hari, 30 hari, 180 hari) masuk ke tab Peringkat. Kunci gratis dari madeonsol.com/pricing (200 permintaan per hari); Sonar memakai 12 per hari.", "set.moson": "Aktifkan MadeOnSol", "set.moskey": "Kunci API (msk_...)", "set.moslim": "Jumlah KOL per jendela", "set.mosrun": "Jalankan sekarang", "set.mosnokey": "Kunci belum diisi. Isi, lalu Simpan.", "set.mosoff": "Kunci tersimpan, tetapi belum diaktifkan.", "set.moswait": "Aktif; menunggu putaran pertama (maks. 15 menit) atau tekan Jalankan sekarang.", "set.mosrows": "{0} baris peringkat diterima", "set.moskeys": "kolom yang diterima: {0}", "set.mosskip": "Dilewati: {0}", "set.mosdone": "Selesai: {0} dompet. {1}",
  "rk.score": "Skor", "rk.sortpnl": "Urut: Profit", "rk.sortscore": "Urut: Skor", "rk.t.win": "Win rate", "rk.t.tokens": "Token ditutup", "rk.t.early": "Masuk awal", "rk.t.top": "Porsi trade terbaik", "rk.t.partial": "Riwayat parsial",
  "nr.title": "Narasi pasar", "nr.all": "Lihat semua {0} narasi", "nr.sub": "Pilih narasi untuk melihat koin di dalamnya.", "nr.cb": "{0} koin · {1}% naik", "nr.back": "Kembali", "nr.up": "Naik", "nr.pop2": "Pilih koin untuk membuka Terminal-nya.", "nr.coin": "Koin", "nr.price": "Harga", "nr.vol": "Volume 24j", "nr.breadth": "{0}% naik", "nr.lead": "pemimpin", "nr.note": "Pemetaan koin ke narasi bersifat perkiraan dan statis. Perubahan 24 jam berbobot volume dari perp Hyperliquid. Bukan saran finansial.",
  "cf.title": "Konfluensi pasar", "cf.conv": "keyakinan {0}%", "cf.cov": "{0}% faktor tersedia", "cf.bearish": "Bearish", "cf.lean_bear": "Condong turun", "cf.mixed": "Campuran", "cf.lean_bull": "Condong naik", "cf.bullish": "Bullish",
  "cf.f.momentum": "Harga {0}% dalam 24 jam", "cf.f.funding": "Funding {0}% APR (posisi ramai dibaca kontrarian)", "cf.f.oi": "Open interest {0}% dalam 1 jam (OI naik + harga naik = long baru)",
  "cf.f.whales": "Paus yang dipantau: net {0} ({1} posisi)", "cf.f.liq": "Bahan bakar likuidasi: net {0} (short di atas mendorong naik, long di bawah mendorong turun)", "cf.f.book": "Bid = {0}% dari kedalaman 20 level",
  "cf.track": "Jejak rekam skor kuat (|bias| ≥ {0}): setelah {1} jam, {2}% searah dari {3} sampel, rata-rata {4}%.", "cf.track.few": "Sampel baru {0}: belum cukup untuk menilai.",
  "cf.notrack": "Jejak rekam terbentuk seiring Sonar merekam skor tiap jam ({0} titik sejauh ini). Belum cukup untuk menilai.", "cf.disc": "Heuristik dari data yang direkam, bukan prediksi dan bukan saran finansial.", "cf.none": "Belum ada data cukup untuk koin ini.",
  "cc.conf": "Konfluensi {0}: {1} ({2})", "cc.conf.s": "Keyakinan {0}%. Buka Terminal untuk rinciannya.",
});
Object.assign(I18N.en, {
  "oc.title": "Meme signal results", "oc.none": "No signals measured yet. Results appear once a meme signal is 1 hour old.", "oc.tracked": "{0} signals tracked. Price is re-measured after 1, 6 and 24 hours.", "oc.all": "All", "oc.clean": "No warnings", "oc.flagged": "With warnings", "oc.spike": "Activity spikes", "oc.med": "Medium confidence", "oc.low": "Low confidence", "oc.up": "up", "oc.med2": "median", "oc.rug": "collapsed", "oc.few": "Only {0} samples: not enough yet", "oc.note": "A cell is shown only with at least {0} samples. collapsed = down 50% or more. Public prices are delayed and exclude fees and slippage. Not a prediction and not financial advice.",
  "nav.dompet": "Wallets", "wl.title": "Wallet categories", "wl.sub": "Dev, bot, smart money and whale are kept apart so it is clear who they are. Every wallet comes with its reason.", "wl.dev": "Dev", "wl.bot": "Bot", "wl.smart": "Smart money", "wl.whale": "Whale", "wl.d_dev": "creators of tokens Sonar scanned", "wl.d_bot": "bots/MM and launch snipers", "wl.d_smart": "high-quality, profitable traders", "wl.d_whale": "large tracked accounts", "wl.wallet": "Wallet", "wl.chain": "Network", "wl.why": "Why", "wl.addr": "Address", "wl.empty": "No wallets in this category yet.", "wl.note": "Categories are heuristics from the data Sonar collects, not facts and not financial advice. A wallet can be in several categories.",
  "pf.title": "Live profile", "pf.nochart": "No PnL data for this period yet.", "pf.value": "Value", "pf.entry": "Entry", "pf.liq": "Liquidation", "pf.margin": "Margin", "pf.fund": "Funding", "pf.nopos": "No open positions.", "pf.px": "Price", "pf.when": "Time", "pf.noord": "No open orders.", "pf.dir": "Direction", "pf.nofill": "No fills yet.", "pf.fund7": "7-day funding:", "pf.amt": "Amount", "pf.rate": "Rate", "pf.nofund": "No funding in the last 7 days.", "pf.type": "Type", "pf.noled": "No deposits/withdrawals in the last 90 days.", "pf.equity": "Account equity", "pf.wd": "withdrawable", "pf.posval": "Position value", "pf.lev": "leverage", "pf.marginused": "Margin used", "pf.bias": "Direction bias", "pf.perf": "Win rate", "pf.pnl": "Perp PnL", "pf.all": "All", "pf.t.pos": "Positions", "pf.t.ord": "Open orders", "pf.t.fil": "Recent fills", "pf.t.fun": "Funding", "pf.t.led": "Deposits & withdrawals", "pf.partial": "Some data failed to load:", "pf.note": "Live data from Hyperliquid's public API, fetched when the page opens. Not financial advice.", "pf.b.long": "Leans long", "pf.b.short": "Leans short", "pf.b.neutral": "Neutral", "pf.b.flat": "No positions",
  "evm.title": "Watched EVM wallets", "evm.sub": "Type a .eth name or a 0x address. Token transfers in/out are recorded (Blockscout, public). The ENS name is used as the wallet name.", "evm.ph": "requisiem.eth or 0x...", "evm.label": "Label (optional)", "evm.add": "Watch", "evm.none": "No EVM wallets watched yet.", "evm.recent": "Recent transfers", "evm.added": "Watching:",
  "rk.all": "All platforms", "rk.platform": "Platform", "rk.profit": "Profit", "rk.where": "Plays on", "rk.track": "Track", "rk.tracked": "tracked", "rk.added": "Wallet added to tracking", "rk.empty": "No ranking data for this filter yet. Hyperliquid fills from the public leaderboard; Solana DEX fills gradually from Helius; Solana KOL needs a MadeOnSol key (Settings).", "rk.note": "Profit ranking from the public data available, with detected market makers removed. Big profit can be luck or bots. Other platforms have no data source in Sonar yet. Not financial advice.", "wl.rank": "Ranking", "wl.d_rank": "biggest profit per platform",
  "set.mos": "MadeOnSol (Solana KOL ranking)", "set.mossub": "Solana KOL ranking by PnL (7 days, 30 days, 180 days) feeds the Ranking tab. Free key at madeonsol.com/pricing (200 requests per day); Sonar uses 12 per day.", "set.moson": "Enable MadeOnSol", "set.moskey": "API key (msk_...)", "set.moslim": "KOLs per window", "set.mosrun": "Run now", "set.mosnokey": "No key yet. Enter it, then Save.", "set.mosoff": "Key saved, but not enabled.", "set.moswait": "Enabled; waiting for the first cycle (up to 15 min) or press Run now.", "set.mosrows": "{0} ranking rows received", "set.moskeys": "columns received: {0}", "set.mosskip": "Skipped: {0}", "set.mosdone": "Done: {0} wallets. {1}",
  "rk.score": "Score", "rk.sortpnl": "Sort: Profit", "rk.sortscore": "Sort: Score", "rk.t.win": "Win rate", "rk.t.tokens": "Closed tokens", "rk.t.early": "Early entries", "rk.t.top": "Best-trade share", "rk.t.partial": "Partial history",
  "nr.title": "Market narratives", "nr.all": "See all {0} narratives", "nr.sub": "Pick a narrative to see the coins inside it.", "nr.cb": "{0} coins · {1}% up", "nr.back": "Back", "nr.up": "Up", "nr.pop2": "Pick a coin to open its Terminal.", "nr.coin": "Coin", "nr.price": "Price", "nr.vol": "24h volume", "nr.breadth": "{0}% up", "nr.lead": "leader", "nr.note": "Coin-to-narrative mapping is approximate and static. Volume-weighted 24h change from Hyperliquid perps. Not financial advice.",
  "cf.title": "Market confluence", "cf.conv": "conviction {0}%", "cf.cov": "{0}% of factors available", "cf.bearish": "Bearish", "cf.lean_bear": "Leans down", "cf.mixed": "Mixed", "cf.lean_bull": "Leans up", "cf.bullish": "Bullish",
  "cf.f.momentum": "Price {0}% in 24h", "cf.f.funding": "Funding {0}% APR (crowding is read as a contrarian signal)", "cf.f.oi": "Open interest {0}% in 1h (rising OI with rising price = new longs)",
  "cf.f.whales": "Tracked whales: net {0} ({1} positions)", "cf.f.liq": "Liquidation fuel: net {0} (shorts above push up, longs below push down)", "cf.f.book": "Bids are {0}% of top-20 depth",
  "cf.track": "Track record of strong scores (|bias| ≥ {0}): after {1}h, {2}% moved the same way across {3} samples, average {4}%.", "cf.track.few": "Only {0} samples so far: not enough to judge.",
  "cf.notrack": "The track record builds as Sonar records hourly scores ({0} points so far). Not enough to judge yet.", "cf.disc": "Heuristic from recorded data. Not a prediction and not financial advice.", "cf.none": "Not enough data for this coin yet.",
  "cc.conf": "{0} confluence: {1} ({2})", "cc.conf.s": "Conviction {0}%. Open the Terminal for the breakdown.",
});
function confluenceBody(d) {
  if (!d.scores.length) return `<div class="empty">${T("cf.none")}</div>`;
  const fv = (f) => f.id === "whales" || f.id === "liq" ? (f.v >= 0 ? "+" : "−") + usd(Math.abs(f.v)) : f.id === "book" ? f.v : (f.v > 0 ? "+" : "") + f.v;
  const card = s => {
    const col = s.bias > 20 ? "var(--g2)" : s.bias < -20 ? "var(--red)" : "var(--amber)", half = Math.min(50, Math.abs(s.bias) / 2), left = s.bias >= 0 ? 50 : 50 - half;
    const rows = s.factors.map(f => `<div class="cf-f"><div class="cf-fb"><i style="left:${f.s >= 0 ? 50 : 50 + f.s * 50}%;width:${Math.abs(f.s) * 50}%;background:${f.s >= 0 ? "var(--g)" : "var(--red)"}"></i></div><span>${esc(T("cf.f." + f.id, fv(f), f.n || ""))}</span></div>`).join("");
    return `<details class="cf-card"><summary><span class="cf-coin">${tkLogo("hl", s.coin, s.coin, 22)}<b>${esc(s.coin)}</b></span><span class="cf-lab" style="color:${col}">${T("cf." + s.label)}</span><span class="cf-bias mono" style="color:${col}">${s.bias > 0 ? "+" : ""}${s.bias}</span>
      <div class="cf-bar"><i style="left:${left}%;width:${half}%;background:${col}"></i></div><span class="cf-meta muted">${T("cf.conv", s.conviction)} · ${T("cf.cov", s.coverage)}</span></summary><div class="cf-fs">${rows}</div></details>`;
  };
  const t = d.track, h = t.horizons["24"] && t.horizons["24"].n ? ["24", t.horizons["24"]] : t.horizons["4"] && t.horizons["4"].n ? ["4", t.horizons["4"]] : null;
  const track = h ? (h[1].n >= 20 ? T("cf.track", t.min_bias, h[0], h[1].hit_rate, h[1].n, (h[1].avg_move_pct > 0 ? "+" : "") + h[1].avg_move_pct) : T("cf.track.few", h[1].n)) : T("cf.notrack", t.samples);
  return `<div class="cf">${d.scores.map(card).join("")}</div><p class="muted" style="font-size:11.5px;margin:12px 0 0">${esc(track)}<br>${T("cf.disc")}</p>`;
}

/* ---------- halaman ---------- */
function riskyBody(rs) {
  return rs.length ? `<div class="tw"><table><tbody>${rs.map(r => `<tr class="click" data-h="#/intel/${r.chain}/${r.contract}"><td>${tkLogo("tok", r.chain + "/" + r.contract, r.symbol, 22)}<b class="mono">${esc(r.symbol || "?")}</b></td><td class="mono muted">${r.chain === "solana" ? "SOL" : esc(r.chain)}</td>
    <td class="mono">${esc(short(r.contract, 4))}</td><td class="r mono">${r.risk == null ? "—" : Math.round(r.risk)}</td><td>${lvBadge(r.level)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("intel.none")}</div>`;
}

async function pgIntel(chain, contract) {
  if (!contract) return intelHome();
  if (window._pc) { try { window._pc.destroy(); } catch { } window._pc = null; }
  let c;
  try { c = await api(`/api/intel/case?chain=${encodeURIComponent(chain)}&contract=${encodeURIComponent(contract)}`); }
  catch (e) {
    view.innerHTML = `<div class="head"><div><a href="#/intel" class="muted">${T("intel.back")}</a><h1 style="margin-top:6px">${T("intel.title")}</h1></div></div>
      <div class="card"><p>${T("intel.unknown")}</p><p class="mono muted" style="word-break:break-all">${esc(contract)}</p><button class="btn" id="in_scan">${T("intel.scan")}</button></div>`;
    $("#in_scan").onclick = async () => {
      try {
        if (chain === "solana") await api("/api/sol/tokens", { method: "POST", body: { mint: contract } });
        else await api("/api/tokens", { method: "POST", body: { chain_id: +chain, contract } });
        toast(T("intel.queued"));
      } catch (x) { toast(x.message, true); }
    };
    return;
  }
  const m = c.market, evm = chain !== "solana", network = (m && m.network) || (evm ? NETWORK_OF[+chain] : "solana");
  const age = m && m.created_ts ? ago(m.created_ts).replace(/ ?(lalu|ago)$/, "") : "—";
  const copy = a => navigator.clipboard?.writeText(a).then(() => toast(T("intel.copied")));
  view.innerHTML = `<div class="head"><div><a href="#/intel" class="muted">${T("intel.back")}</a><h1 style="margin-top:6px;display:flex;align-items:center;gap:2px">${tkLogo("tok", chainKey(chain) + "/" + contract, c.symbol, 34)}${esc(c.symbol || short(contract, 4))} ${lvBadge(c.verdict.level)}</h1>
    <div class="hero-addr">${esc(contract)} <button class="btn ghost sm" id="in_cp">${T("wd.copy")}</button></div><p class="sub">${esc(c.name || "")}</p></div></div>
    <div id="ws_host"></div>
    <p class="muted" style="font-size:11.5px;margin-top:14px">${T("intel.prov")}: ${c.provenance.map(k => esc(T("src." + k))).join(" · ")}<br>${T("intel.disc")}</p>`;
  $("#in_cp").onclick = () => copy(contract);
  const tiles = [[T("intel.verdict"), c.verdict.score == null ? "—" : Math.round(c.verdict.score) + "/100", lvBadge(c.verdict.level)],
    [T("intel.liq"), m ? usd(m.liquidity) : "—", ""], [T("intel.fdv"), m ? usd(m.fdv) : "—", ""], [T("intel.vol"), m ? usd(m.vol24) : "—", ""],
    [T("intel.bs"), m ? `${m.buys_h1} / ${m.sells_h1}` : "—", m ? `${T("intel.age")} ${age}` : ""]];
  const nMap = c.graph.nodes.filter(n => n.type !== "token").length;
  let mapGo = null, mapApi = null;
  const onMap = id => { if (!mapApi && mapGo) mapGo(); if (mapApi) { mapApi.focus(id); const box = document.querySelector('[data-id="map"]'); if (box) box.scrollIntoView({ behavior: "smooth", block: "center" }); } };
  workspace($("#ws_host"), "intel", [
    { id: "summary", size: 12, title: () => T("intel.summary"), render: b => { b.innerHTML = `<div class="tiles">${tiles.map(t => `<div class="tile"><div class="k">${t[0]}</div><div class="v">${t[1]}</div><div class="s">${t[2]}</div></div>`).join("")}</div>`; } },
    { id: "board", size: 12, title: () => T("board.title"), render: b => clusterBoard(b, c.graph, onMap) },
    {
      id: "chart", size: 8, title: () => T("intel.chart"), render: b => {
        if (!m || !m.pool) { b.innerHTML = `<div class="empty">${T("intel.nochart")}</div>`; return; }
        if (window._pc) { try { window._pc.destroy(); } catch { } }
        window._pc = proChart(b, { symbol: c.symbol, fetch: (tf, agg, limit) => api(`/api/chart?network=${network}&pool=${m.pool}&tf=${tf}&agg=${agg}&limit=${limit}`) });
      },
    },
    {
      id: "evidence", size: 4, title: () => `${T("intel.evidence")} <span class="mono">${c.indicators.length}</span>`, render: b => {
        b.innerHTML = c.indicators.length ? `<div class="inds">${c.indicators.map(i => `<div class="ind ${i.severity}"><span class="sev">${T("sev." + i.severity)}</span><div><div>${esc(indText(i))}</div>${i.evidence.length ? `<div class="evd">${i.evidence.slice(0, 6).map(a => `<code data-copy="${esc(a)}" title="${esc(a)}">${esc(short(a, 4))}</code>`).join("")}</div>` : ""}</div></div>`).join("")}</div>` : `<div class="empty">${T("intel.noevid")}</div>`;
        b.querySelectorAll("[data-copy]").forEach(el => el.onclick = () => copy(el.dataset.copy));
      },
    },
    {
      id: "map", size: 8, title: () => `${T("intel.map")} <span class="mono bm-count">${nMap}</span>`, render: (b, el) => {
       const build = () => {
        b.innerHTML = `<div class="row bm-bar"><div><input class="bm-q" placeholder="${T("bm.search")}" autocomplete="off"></div><label class="toggle"><input type="checkbox" class="bm-hp"> ${T("bm.hidepool")}</label>
          ${c.map && c.map.solana && c.map.ready ? `<button class="btn" type="button" id="bm_load">${T("bm.load", c.map.top)}</button>` : ""}</div>
          <div class="bm-box"></div><p class="muted bm-status" style="font-size:11.5px;margin:8px 0 0">${T("intel.maphelp")}</p>`;
        const mp = bubbleCanvas(b.querySelector(".bm-box"), normMap(c.graph)), st = b.querySelector(".bm-status"), cnt = el.querySelector(".bm-count");
        mapApi = mp;
        b.querySelector(".bm-q").oninput = e => mp.focus(e.target.value);
        b.querySelector(".bm-hp").onchange = e => mp.setHidePool(e.target.checked);
        const ld = b.querySelector("#bm_load");
        if (ld) ld.onclick = async () => {
          ld.disabled = true; st.textContent = "…";
          try {
            const r = await api(`/api/intel/map?contract=${encodeURIComponent(contract)}${ld.dataset.done ? "&refresh=1" : ""}`);
            mp.setData(r); cnt.textContent = r.shown;
            const parts = [r.total ? T("bm.status", r.shown, r.total, r.source) : T("bm.status2", r.shown, r.source)];
            if (r.cached_at) parts.push(T("bm.cached", ago(r.cached_at)));
            if (r.too_many) parts.push(T("bm.toomany")); if (r.error) parts.push(esc(r.error));
            st.innerHTML = parts.join(" · ") + `<br>${T("intel.maphelp")}`; ld.dataset.done = "1"; ld.textContent = T("bm.refresh");
          } catch (x) { st.textContent = x.message; }
          ld.disabled = false;
        };
       };
       mapGo = build;                                   // gelembung dirender hanya bila diminta (lebih ringan); mode tangkapan layar langsung
       if (new URLSearchParams(location.search).get("cap") === "map") build();
       else { b.innerHTML = `<div class="empty"><p class="muted" style="margin:0 0 10px">${T("board.mapnote")}</p><button class="btn" type="button" id="bm_open">${T("board.openmap")}</button></div>`; b.querySelector("#bm_open").onclick = build; }
      },
    },
    { id: "thesis", size: 12, title: () => T("ai.title"), render: b => thesisPanel(b, () => ({ scope: "token", chain: String(chain), contract })) },
    { id: "notes", size: 4, title: () => T("nt.title"), render: b => { notesCard(b, "token", `${chain}/${contract}`); } },
    {
      id: "timeline", size: 4, title: () => T("intel.timeline"), render: b => {
        b.innerHTML = `<div class="feed">${c.timeline.length ? c.timeline.map(t => `<div class="ev"><span class="t">${ago(t.ts)}</span><span class="badge b-${t.kind === "DEV" ? "gD" : "SIG"}">${esc(t.type)}</span><div class="main"><span class="sigtitle">${esc(sigTitle({ kind: t.kind, type: t.type, coin: t.coin, title: t.title, detail: t.detail }))}</span></div></div>`).join("") : `<div class="empty">${T("intel.notl")}</div>`}</div>`;
      },
    },
  ]);
}

async function intelHome() {
  const q = (window._inq || "").trim();
  const { results } = await api("/api/intel/search?q=" + encodeURIComponent(q));
  view.innerHTML = `<div class="head"><div><h1>${T("intel.title")}</h1><p class="sub">${T("intel.sub")}</p></div></div>
    <div class="card"><form id="in_f" class="row"><div style="flex:3 1 320px"><input id="in_q" placeholder="${T("intel.search")}" value="${esc(q)}" autocomplete="off"></div>
      <div><select id="in_c" title="${T("intel.chain")}"><option value="8453">Base</option><option value="1">Ethereum</option><option value="56">BNB Chain</option><option value="42161">Arbitrum</option></select></div>
      <button class="btn" type="submit">${T("intel.go")}</button></form></div>
    <div class="card" style="margin-top:16px"><h2>${T("intel.recent")} <span class="mono">${results.length}</span></h2>
      ${results.length ? `<div class="tw"><table><tbody>${results.map(r => `<tr class="click" data-h="#/intel/${r.chain}/${r.contract}"><td>${tkLogo("tok", r.chain + "/" + r.contract, r.symbol, 24)}<b class="mono">${esc(r.symbol || "?")}</b><div class="muted" style="font-size:11px">${esc(r.name || "")}</div></td>
        <td class="mono muted">${r.chain === "solana" ? "SOL" : esc(r.chain)}</td><td class="mono">${esc(short(r.contract, 5))}</td><td class="r mono">${r.risk == null ? "—" : Math.round(r.risk)}</td><td>${lvBadge(r.level)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${T("intel.none")}</div>`}</div>`;
  view.querySelectorAll("tr.click").forEach(tr => tr.onclick = () => location.hash = tr.dataset.h);
  $("#in_f").onsubmit = e => {
    e.preventDefault(); const v = $("#in_q").value.trim();
    if (/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(v)) location.hash = "#/intel/solana/" + v;
    else if (/^0x[0-9a-fA-F]{40}$/.test(v)) location.hash = `#/intel/${$("#in_c").value}/${v}`;
    else { window._inq = v; intelHome(); }
  };
}
