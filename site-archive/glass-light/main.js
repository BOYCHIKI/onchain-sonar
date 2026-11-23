/* Onchain Sonar landing: tiny progressive enhancements (the page works without JavaScript except the mobile menu). */
(() => {
  const menu = document.getElementById("menu"), links = document.getElementById("links");
  if (menu && links) {
    menu.addEventListener("click", () => { const o = links.classList.toggle("open"); menu.setAttribute("aria-expanded", String(o)); });
    links.addEventListener("click", e => { if (e.target.closest("a")) { links.classList.remove("open"); menu.setAttribute("aria-expanded", "false"); } });
  }
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const items = document.querySelectorAll(".rv");
  if (reduce || !("IntersectionObserver" in window)) { items.forEach(el => el.classList.add("in")); }
  else {
    const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    items.forEach(el => io.observe(el));
  }
  if (!reduce) {                                   // soft light that follows the pointer across glass panels
    let raf = 0, last = null;
    document.addEventListener("pointermove", e => {
      const g = e.target.closest && e.target.closest(".glass"); if (!g) return;
      last = { g, x: e.clientX, y: e.clientY };
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; const r = last.g.getBoundingClientRect(); last.g.style.setProperty("--mx", (last.x - r.left) + "px"); last.g.style.setProperty("--my", (last.y - r.top) + "px"); });
    }, { passive: true });
  }
})();
