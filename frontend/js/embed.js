/**
 * AIIN ("ARTIFICAL INTELLIGENCEI In") — 1-Line Floating Crimson Chat & Media Bubble
 * Usage:
 *   <script src="http://<aiin-server>:8080/embed.js" data-aiin-server="http://<aiin-server>:8080" defer></script>
 */
(() => {
  "use strict";
  if (window.__AIIN_WIDGET_MOUNTED__) return;
  window.__AIIN_WIDGET_MOUNTED__ = true;

  const currentScript =
    document.currentScript ||
    Array.from(document.getElementsByTagName("script")).find((s) =>
      (s.src || "").includes("/embed.js")
    );

  let serverBase =
    (currentScript && currentScript.getAttribute("data-aiin-server")) || "";
  if (!serverBase && currentScript && currentScript.src) {
    try {
      serverBase = new URL(currentScript.src).origin;
    } catch {
      serverBase = window.location.origin;
    }
  }
  if (!serverBase) serverBase = window.location.origin;
  serverBase = serverBase.replace(/\/+$/, "");

  const root = document.createElement("div");
  root.id = "aiin-floating-widget-root";
  root.style.cssText =
    "position:fixed;bottom:22px;right:22px;z-index:2147483000;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,sans-serif;";

  const panel = document.createElement("div");
  panel.style.cssText = [
    "display:none",
    "position:absolute",
    "bottom:70px",
    "right:0",
    "width:392px",
    "max-width:calc(100vw - 32px)",
    "height:560px",
    "max-height:calc(100vh - 110px)",
    "background:#FFFFFF",
    "border:1px solid #E5E7EB",
    "border-radius:10px",
    "overflow:hidden",
    "box-shadow:0 18px 44px rgba(17,24,39,0.18)",
  ].join(";");

  const iframe = document.createElement("iframe");
  iframe.src = `${serverBase}/embed`;
  iframe.title = "AIIN Local Intelligence Assistant";
  iframe.style.cssText = "width:100%;height:100%;border:0;background:#FFFFFF;";
  panel.appendChild(iframe);

  const btn = document.createElement("button");
  btn.type = "button";
  btn.setAttribute("aria-label", "Open AIIN Local Assistant");
  btn.style.cssText = [
    "display:inline-flex",
    "align-items:center",
    "gap:10px",
    "height:54px",
    "padding:0 18px 0 14px",
    "border-radius:999px",
    "border:1px solid #08745A",
    "background:linear-gradient(135deg,#0A2463 0%,#0D9473 100%)",
    "color:#FFFFFF",
    "font-size:13.5px",
    "font-weight:700",
    "letter-spacing:0.04em",
    "cursor:pointer",
    "box-shadow:0 12px 28px rgba(10,36,99,0.32)",
    "transition:opacity 0.15s ease, transform 0.15s ease",
  ].join(";");

  const iconSvg =
    '<svg width="24" height="24" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg">' +
    '<polygon points="24,2 7,12 24,22" fill="#0A2463"/>' +
    '<polygon points="24,2 41,12 24,22" fill="#125B9A"/>' +
    '<polygon points="7,12 2,31 14,42 24,48 16,24" fill="#054A3D"/>' +
    '<polygon points="41,12 46,31 34,42 24,48 32,24" fill="#0D9473"/>' +
    '<polygon points="7,12 24,18 41,12 24,48" fill="#FFFFFF"/>' +
    '<polygon points="14,17 24,24 34,17 24,37" fill="#0A2463"/>' +
    "</svg>";

  btn.innerHTML = `${iconSvg}<span>Ask AIIN</span>`;
  btn.addEventListener("mouseenter", () => {
    btn.style.transform = "translateY(-2px)";
  });
  btn.addEventListener("mouseleave", () => {
    btn.style.transform = "translateY(0)";
  });

  let open = false;
  btn.addEventListener("click", () => {
    open = !open;
    panel.style.display = open ? "block" : "none";
    btn.querySelector("span").textContent = open ? "Close AIIN" : "Ask AIIN";
  });

  root.appendChild(panel);
  root.appendChild(btn);
  document.body.appendChild(root);
})();
