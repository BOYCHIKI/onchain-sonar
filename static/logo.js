/* Logo koin/token: gambar asli dari /api/logo (server memvalidasi & men-cache), dengan avatar huruf sebagai cadangan.
   Token dikunci per (chain, kontrak), bukan simbol, supaya token tiruan bersimbol sama tidak mendapat logo token asli. */
const tkHash = s => { let h = 0; for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0; return h; };
const chainKey = id => (String(id) === "101" || id === "solana" ? "solana" : String(id));

/** Logo resmi yang dibundel lokal: ikon bawaan Hyperliquid untuk ETH bukan berlian Ethereum. */
const LOCAL_COIN = { ETH: "/static/coins/eth.svg" };

/** kind "hl": id = nama koin Hyperliquid. kind "tok": id = "chain/kontrak" (chain: solana | id chain EVM). */
function tkLogo(kind, id, sym, size = 22) {
  let src;
  if (kind === "hl") src = LOCAL_COIN[id] || `/api/logo?kind=hl&coin=${encodeURIComponent(id)}`;
  else { const [c, ...r] = String(id).split("/"); src = `/api/logo?kind=tok&chain=${encodeURIComponent(chainKey(c))}&contract=${encodeURIComponent(r.join("/"))}`; }
  const t = String(sym || "?").replace(/[^A-Za-z0-9]/g, "").slice(0, 2).toUpperCase() || "?", h = tkHash(String(id)) % 360;
  return `<span class="tkl" style="--s:${size}px"><i style="background:hsl(${h} 36% 26%);color:hsl(${h} 70% 84%)">${esc(t)}</i><img src="${src}" alt="" loading="lazy" decoding="async" onload="this.parentNode.classList.add('ok')" onerror="this.remove()"></span>`;
}

/** Logo untuk baris event: perp HL, sinyal (kontrak atau listing HL), event dev, dan swap wallet Solana. */
function evLogo(e, size = 20) {
  const d = e.detail || {};
  if (e.kind === "HL" && e.coin) return tkLogo("hl", e.coin, e.coin, size);
  if (e.kind === "SIGNAL" && (d.source === "hl_listing" || d.source === "hl_delist") && d.ticker) return tkLogo("hl", d.ticker, d.ticker, size);
  const mint = d.mint, contract = d.contract, chain = d.chain;
  if (mint) return tkLogo("tok", "solana/" + mint, e.coin || d.ticker, size);
  if (contract && chain != null && chain !== "") return tkLogo("tok", chainKey(chain) + "/" + contract, e.coin || d.ticker, size);
  return "";
}
