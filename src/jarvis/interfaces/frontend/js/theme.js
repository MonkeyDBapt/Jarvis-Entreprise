// Loaded before the stylesheet so the saved theme applies without a flash.
// The night theme is the default look: "auto" is kept only when chosen in the settings.
(() => {
  const root = document.documentElement;
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  const saved = () => {
    try { return localStorage.getItem("jarvis-theme"); } catch { return null; }
  };
  const apply = () => {
    const theme = saved();
    root.dataset.theme = theme === "light" || (theme === "auto" && !system.matches) ? "light" : "dark";
  };
  root.dataset.screen = "home";
  apply();
  system.addEventListener("change", apply);
  window.addEventListener("valko-theme", apply);
})();
