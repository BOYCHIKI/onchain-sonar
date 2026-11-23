/* Onchain Sonar landing scripts: (1) decide whether the nav links fit inline or sit in a popover,
   (2) a soft light that follows the pointer across feature tiles. Without JavaScript the page still works. */
(() => {
  const header = document.querySelector(".site-header");
  const inner = header && header.querySelector(".header-inner");
  const menu = document.getElementById("site-menu");
  if (header && inner && menu) {
    let lastWidth = 0;
    const layout = () => {
      const wasOpen = menu.matches(":popover-open");
      header.classList.add("is-measuring", "is-wide");        // measure with the links inline
      menu.removeAttribute("popover");
      const fits = inner.scrollWidth <= inner.clientWidth;
      header.classList.toggle("is-wide", fits);
      if (fits) menu.removeAttribute("popover"); else menu.setAttribute("popover", "auto");
      requestAnimationFrame(() => header.classList.remove("is-measuring"));
      if (!fits && wasOpen && typeof menu.showPopover === "function") menu.showPopover();
    };
    new ResizeObserver(() => {
      const w = header.clientWidth;
      if (w === lastWidth) return;                            // ignore height-only changes
      lastWidth = w;
      layout();
    }).observe(header);
    layout();
  }

  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    let raf = 0, last = null;
    document.addEventListener("pointermove", e => {
      const t = e.target.closest && e.target.closest(".tile");
      if (!t) return;
      last = { t, x: e.clientX, y: e.clientY };
      if (!raf) raf = requestAnimationFrame(() => {
        raf = 0;
        const r = last.t.getBoundingClientRect();
        last.t.style.setProperty("--mx", (last.x - r.left) + "px");
        last.t.style.setProperty("--my", (last.y - r.top) + "px");
      });
    }, { passive: true });
  }
})();

/* lightbox: klik tangkapan layar untuk memperbesar (dialog bawaan: Esc dan klik latar menutup) */
(() => {
  const dlg = document.getElementById("lightbox"); if (!dlg || !dlg.showModal) return;
  const big = dlg.querySelector("img");
  document.querySelectorAll(".stage img, .media").forEach(i => { i.dataset.zoom = ""; i.tabIndex = 0; i.setAttribute("role", "button"); });
  const open = i => { big.src = i.currentSrc || i.src; big.alt = i.alt; dlg.showModal(); };
  document.addEventListener("click", e => { const i = e.target.closest("img[data-zoom]"); if (i) open(i); });
  document.addEventListener("keydown", e => { if ((e.key === "Enter" || e.key === " ") && e.target.matches?.("img[data-zoom]")) { e.preventDefault(); open(e.target); } });
  dlg.addEventListener("click", e => { if (e.target === dlg || e.target === big) dlg.close(); });
})();
