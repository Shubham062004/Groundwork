(() => {
  try {
    const key = "groundwork.theme";
    const stored = window.localStorage.getItem(key);
    const theme = stored === "light" || stored === "dark" || stored === "system" ? stored : "system";
    const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const isDark = theme === "dark" || (theme === "system" && prefersDark);
    document.documentElement.classList.toggle("dark", isDark);
    document.documentElement.dataset.theme = theme;
  } catch {
    // Ignore storage access errors in restricted browsing contexts.
  }
})();
