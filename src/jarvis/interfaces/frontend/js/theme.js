// Loaded before the stylesheet so the saved theme applies without a flash.
(() => {
  let theme = null;
  try { theme = localStorage.getItem("jarvis-theme"); } catch {}
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
})();
