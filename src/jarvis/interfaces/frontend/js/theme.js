// Loaded before the stylesheet so the saved theme applies without a flash.
// The night theme is the default look: "auto" is kept only when chosen in the settings.
(() => {
  let theme = null;
  try { theme = localStorage.getItem("jarvis-theme"); } catch {}
  if (theme !== "auto") document.documentElement.dataset.theme = theme === "light" ? "light" : "dark";
})();
