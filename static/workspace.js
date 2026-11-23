/* Workspace: halaman tersusun dari PANEL yang bisa dipilih (tampil/sembunyi), diurutkan (seret judul atau tombol ↑↓) dan diubah lebarnya.
   Pilihan disimpan di localStorage per halaman (kenyamanan per browser). Dimuat sebelum intel.js/app.js. */
Object.assign(I18N.id, {
  "ws.customize": "Atur tampilan", "ws.done": "Selesai", "ws.reset": "Reset tata letak", "ws.panels": "Panel yang ditampilkan", "ws.hint": "Seret judul panel untuk memindah · tombol ⇔ mengubah lebar · centang untuk menampilkan/menyembunyikan.",
  "ws.full": "Perbesar (Esc untuk menutup)", "ws.up": "Naik", "ws.down": "Turun", "ws.size": "Ubah lebar", "ws.hide": "Sembunyikan", "side.min": "Ciutkan/lebarkan menu",
});
Object.assign(I18N.en, {
  "ws.customize": "Customize", "ws.done": "Done", "ws.reset": "Reset layout", "ws.panels": "Visible panels", "ws.hint": "Drag a panel title to move it · ⇔ changes width · tick to show/hide.",
  "ws.full": "Expand (Esc to close)", "ws.up": "Move up", "ws.down": "Move down", "ws.size": "Change width", "ws.hide": "Hide", "side.min": "Collapse/expand menu",
});

const WS_SIZES = [4, 6, 8, 12];
const WS_LABEL = { 4: "S", 6: "M", 8: "L", 12: "XL" };

function workspace(host, key, panels) {
  let tab = 1;                                     // tiga tata letak (Layout 1-3) per halaman, masing-masing disimpan terpisah
  try { tab = Math.min(3, Math.max(1, +localStorage.getItem("wsTab:" + key) || 1)); } catch { }
  const keyFor = t => "ws:" + key + (t > 1 ? ":t" + t : "");
  let lsKey = keyFor(tab);
  const loadState = () => {
    let s = {};
    try { s = JSON.parse(localStorage.getItem(lsKey)) || {}; } catch { }
    s.order = Array.isArray(s.order) ? s.order : [];
    s.size = s.size && typeof s.size === "object" ? s.size : {};
    if (!Array.isArray(s.hidden)) s.hidden = tab === 1 ? panels.filter(p => p.hidden).map(p => p.id) : [];   // bawaan sederhana hanya di Layout 1; Layout 2-3 menampilkan semua panel
    return s;
  };
  let st = loadState();
  const save = () => { try { localStorage.setItem(lsKey, JSON.stringify(st)); } catch { } };
  const byId = Object.fromEntries(panels.map(p => [p.id, p]));
  const title = p => (typeof p.title === "function" ? p.title() : p.title);
  const size = p => (WS_SIZES.includes(st.size[p.id]) ? st.size[p.id] : p.size || 12);
  const order = () => { const o = st.order.filter(id => byId[id]); panels.forEach(p => { if (!o.includes(p.id)) o.push(p.id); }); return o; };

  host.innerHTML = `<div class="ws-bar"><div class="ws-tabs">${[1, 2, 3].map(n => `<button class="ws-tab" type="button" data-tab="${n}" title="Layout ${n}">Layout ${n}</button>`).join("")}</div><button class="btn ghost sm" type="button" data-ws="edit">⚙ ${T("ws.customize")}</button></div>
    <div class="ws-menu"><div class="ws-menu-h">${T("ws.panels")}</div><div class="ws-menu-l">${panels.map(p => `<label class="toggle"><input type="checkbox" data-vis="${p.id}"> ${esc(title(p).replace(/<[^>]+>/g, ""))}</label>`).join("")}</div>
      <p class="muted" style="font-size:11.5px;margin:8px 0">${T("ws.hint")}</p><button class="btn ghost sm" type="button" data-ws="reset">${T("ws.reset")}</button></div>
    <div class="ws"></div>`;
  const grid = host.querySelector(".ws"), btn = host.querySelector('[data-ws="edit"]'), menu = host.querySelector(".ws-menu");
  let dragId = null;

  function mount(p) {
    const el = document.createElement("section");
    el.className = "card ws-p"; el.dataset.id = p.id; el.style.gridColumn = `span ${size(p)}`;
    el.innerHTML = `<div class="ws-h"><h2>${title(p)}</h2><span class="ws-tools"><button type="button" data-a="full" title="${T("ws.full")}" aria-label="${T("ws.full")}">⤢</button><button type="button" data-a="up" title="${T("ws.up")}">↑</button><button type="button" data-a="down" title="${T("ws.down")}">↓</button>
      <button type="button" data-a="size" title="${T("ws.size")}">⇔ <i>${WS_LABEL[size(p)]}</i></button><button type="button" data-a="hide" title="${T("ws.hide")}">✕</button></span></div><div class="ws-b"></div>`;
    p.render(el.querySelector(".ws-b"), el);
    const h = el.querySelector(".ws-h");
    h.addEventListener("dragstart", e => { dragId = p.id; e.dataTransfer.effectAllowed = "move"; try { e.dataTransfer.setData("text/plain", p.id); } catch { } });
    h.addEventListener("dragend", () => { dragId = null; grid.querySelectorAll(".drop-b,.drop-a").forEach(x => x.classList.remove("drop-b", "drop-a")); });
    el.addEventListener("dragover", e => { if (!dragId || dragId === p.id) return; e.preventDefault(); const r = el.getBoundingClientRect(), before = e.clientY < r.top + r.height / 2; el.classList.toggle("drop-b", before); el.classList.toggle("drop-a", !before); });
    el.addEventListener("dragleave", () => el.classList.remove("drop-b", "drop-a"));
    el.addEventListener("drop", e => {
      e.preventDefault(); const before = el.classList.contains("drop-b"); el.classList.remove("drop-b", "drop-a");
      const src = grid.querySelector(`[data-id="${dragId}"]`); if (!src || src === el) return;
      grid.insertBefore(src, before ? el : el.nextSibling); st.order = [...grid.children].map(c => c.dataset.id); save();
    });
    el.querySelector(".ws-tools").addEventListener("click", e => {
      const a = e.target.closest("[data-a]")?.dataset.a; if (!a) return;
      if (a === "full") { wsFull(el); return; }
      if (a === "hide") { st.hidden = [...new Set([...st.hidden, p.id])]; save(); sync(); }
      else if (a === "size") { const i = WS_SIZES.indexOf(size(p)); st.size[p.id] = WS_SIZES[(i + 1) % WS_SIZES.length]; save(); el.style.gridColumn = `span ${st.size[p.id]}`; e.target.closest("button").querySelector("i").textContent = WS_LABEL[st.size[p.id]]; window.dispatchEvent(new Event("resize")); }
      else { const sib = a === "up" ? el.previousElementSibling : el.nextElementSibling; if (sib) { grid.insertBefore(el, a === "up" ? sib : sib.nextSibling); st.order = [...grid.children].map(c => c.dataset.id); save(); } }
    });
    return el;
  }
  function sync() {                                   // samakan DOM dengan keadaan (urutan + tampil/sembunyi)
    const hid = new Set(st.hidden), want = order().filter(id => !hid.has(id)), have = new Map([...grid.children].map(c => [c.dataset.id, c]));
    have.forEach((el, id) => { if (!want.includes(id)) { el.remove(); have.delete(id); } });
    want.forEach((id, i) => {
      let el = have.get(id) || mount(byId[id]);
      const cur = grid.children[i]; if (cur !== el) grid.insertBefore(el, cur || null);
    });
    menu.querySelectorAll("[data-vis]").forEach(c => { c.checked = !hid.has(c.dataset.vis); });
    window.dispatchEvent(new Event("resize"));
  }
  btn.onclick = () => { const on = !host.classList.contains("ws-edit"); host.classList.toggle("ws-edit", on); grid.classList.toggle("edit", on); grid.querySelectorAll(".ws-h").forEach(h => { h.draggable = on; }); btn.textContent = on ? "✓ " + T("ws.done") : "⚙ " + T("ws.customize"); };
  menu.addEventListener("change", e => {
    const id = e.target.dataset.vis; if (!id) return;
    st.hidden = e.target.checked ? st.hidden.filter(x => x !== id) : [...new Set([...st.hidden, id])]; save(); sync();
    if (host.classList.contains("ws-edit")) grid.querySelectorAll(".ws-h").forEach(h => { h.draggable = true; });
  });
  menu.querySelector('[data-ws="reset"]').onclick = () => { st = { order: [], size: {}, hidden: panels.filter(p => p.hidden).map(p => p.id) }; save(); grid.innerHTML = ""; sync(); };
  const tabs = host.querySelectorAll("[data-tab]");
  const paintTabs = () => tabs.forEach(b => b.classList.toggle("on", +b.dataset.tab === tab));
  tabs.forEach(b => b.onclick = () => {
    const t = +b.dataset.tab; if (t === tab) return;
    tab = t; lsKey = keyFor(t); try { localStorage.setItem("wsTab:" + key, String(t)); } catch { }
    st = loadState(); grid.innerHTML = ""; sync(); paintTabs();
    if (host.classList.contains("ws-edit")) grid.querySelectorAll(".ws-h").forEach(x => { x.draggable = true; });
  });
  paintTabs();
  sync();
  const cap = new URLSearchParams(location.search).get("cap");        // mode tangkapan layar: hanya satu panel, tanpa menu/ticker
  if (cap && byId[cap]) {
    document.body.classList.add("cap");
    const ch = +new URLSearchParams(location.search).get("ch"); if (ch >= 200 && ch <= 800) document.documentElement.style.setProperty("--capch", ch + "px");   // tinggi kanvas chart saat tangkapan layar
    grid.querySelectorAll(".ws-p").forEach(p => { if (p.dataset.id === cap) p.style.gridColumn = "1 / -1"; else p.style.display = "none"; });
    const rep = () => { const p = grid.querySelector(`[data-id="${cap}"]`); if (p) document.body.dataset.caph = Math.ceil(p.getBoundingClientRect().height); };
    setInterval(rep, 400); rep();                                       // tinggi panel dilaporkan agar tangkapan layar bisa dipotong pas
  }
  return {
    el: id => grid.querySelector(`[data-id="${id}"]`),
    body: id => grid.querySelector(`[data-id="${id}"] .ws-b`),
    set(id, html) { const b = grid.querySelector(`[data-id="${id}"] .ws-b`); if (b) b.innerHTML = html; },
  };
}

/* sidebar ringkas (ikon saja) agar area kerja lebih lebar */
(() => {
  const apply = on => document.body.classList.toggle("side-min", !!on);
  let on = false; try { on = localStorage.getItem("sideMin") === "1"; } catch { }
  const init = () => {
    apply(on);
    const b = document.getElementById("sidemin"); if (!b) return;
    b.onclick = () => { on = !document.body.classList.contains("side-min"); apply(on); try { localStorage.setItem("sideMin", on ? "1" : "0"); } catch { } window.dispatchEvent(new Event("resize")); };
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();

/* Perbesar panel: muncul di atas halaman (pop-up) dengan latar redup; Esc, klik latar atau tombol ⤢ menutup. */
function wsFull(el) {
  const close = () => { el.classList.remove("ws-full"); document.body.classList.remove("ws-lock"); document.querySelector(".ws-scrim")?.remove(); document.removeEventListener("keydown", onKey); window.dispatchEvent(new Event("resize")); };
  const onKey = e => { if (e.key === "Escape") close(); };
  if (el.classList.contains("ws-full")) { close(); return; }
  const scrim = document.createElement("div"); scrim.className = "ws-scrim"; scrim.addEventListener("click", close); document.body.appendChild(scrim);
  el.classList.add("ws-full"); document.body.classList.add("ws-lock"); document.addEventListener("keydown", onKey);
  window.dispatchEvent(new Event("resize"));            // chart/kanvas menyesuaikan ukuran baru
}
