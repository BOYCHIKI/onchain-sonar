/* Onchain Sonar landing: the only script. It decides whether the navigation links fit inline or sit in a popover.
   Without JavaScript the header stays collapsed (menu button + native popover), which still works. */
(() => {
  const header = document.querySelector(".site-header");
  const inner = header && header.querySelector(".header-inner");
  const menu = document.getElementById("site-menu");
  if (!header || !inner || !menu) return;

  let lastWidth = 0;
  function layout() {
    const wasOpen = menu.matches(":popover-open");
    header.classList.add("is-measuring", "is-wide");          // measure with the links inline
    menu.removeAttribute("popover");
    const fits = inner.scrollWidth <= inner.clientWidth;
    header.classList.toggle("is-wide", fits);
    if (fits) menu.removeAttribute("popover");                // inline navigation is not a popover
    else menu.setAttribute("popover", "auto");                // collapsed navigation is
    requestAnimationFrame(() => header.classList.remove("is-measuring"));
    if (!fits && wasOpen && typeof menu.showPopover === "function") menu.showPopover();
  }
  new ResizeObserver(() => {
    const w = header.clientWidth;
    if (w === lastWidth) return;                              // ignore height-only changes to avoid loops
    lastWidth = w;
    layout();
  }).observe(header);
  layout();
})();
