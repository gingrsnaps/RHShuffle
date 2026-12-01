/* Small shared enhancements. Native links and forms still work without JS. */
(() => {
  "use strict";
  document.documentElement.classList.add("js");
  // Navigation can wrap on phones. Keep anchor targets below its real height.
  const header = document.querySelector(".site-header");
  let headerOffset = 0;
  function updateHeaderOffset() {
    const next = header ? Math.ceil(header.getBoundingClientRect().height) + 16 : 16;
    if (next !== headerOffset) {
      document.documentElement.style.setProperty("--header-offset", next + "px");
      headerOffset = next;
    }
  }
  updateHeaderOffset();
  if (header && typeof ResizeObserver !== "undefined")
    new ResizeObserver(updateHeaderOffset).observe(header);
  else addEventListener("resize", updateHeaderOffset, { passive: true });
  // Deep links to a recovery form or diagnostics must reveal their ancestors.
  function revealAnchor() {
    let key;
    try {
      key = decodeURIComponent(location.hash.slice(1));
    } catch {
      return;
    }
    const target = document.getElementById(key);
    if (!target) return;
    let opened = false;
    for (let node = target; node; node = node.parentElement) {
      if (node.tagName === "DETAILS" && !node.open) {
        node.open = true;
        opened = true;
      }
    }
    if (opened)
      requestAnimationFrame(() => target.scrollIntoView({ block: "start" }));
  }
  addEventListener("hashchange", revealAnchor);
  revealAnchor();
})();
