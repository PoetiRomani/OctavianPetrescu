(() => {
  try {
    const theme = localStorage.getItem("preferinta-tema");
    if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
  } catch {
    // The device preference also works when storage is disabled.
  }
})();
