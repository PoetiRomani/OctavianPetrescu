(() => {
  const root = document.documentElement;
  const theme = document.querySelector("[data-theme-toggle]");
  const preference = matchMedia("(prefers-color-scheme: dark)");
  const isDark = () => (root.dataset.theme || (preference.matches ? "dark" : "light")) === "dark";
  const updateTheme = () => theme.setAttribute("aria-pressed", String(isDark()));
  theme.hidden = false;
  updateTheme();
  preference.addEventListener("change", updateTheme);
  theme.addEventListener("click", () => {
    root.dataset.theme = isDark() ? "light" : "dark";
    try {
      localStorage.setItem("preferinta-tema", root.dataset.theme);
    } catch {
      // The selected theme still applies to this page.
    }
    updateTheme();
  });

  for (const link of document.querySelectorAll("[data-random]")) {
    link.addEventListener("click", event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || !window.literaryPaths?.length) return;
      const candidates = window.literaryPaths.filter(path => path !== document.body.dataset.path);
      if (!candidates.length) return;
      event.preventDefault();
      location.href = document.body.dataset.root + candidates[Math.floor(Math.random() * candidates.length)];
    });
  }

  const search = document.querySelector("[data-search]");
  if (!search || !window.literaryCatalog) return;
  const input = search.querySelector("input");
  const results = document.querySelector("[data-search-results]");
  const status = document.querySelector("[data-search-status]");
  const defaultContent = document.querySelector("[data-default-content]");
  function fold(value) {
    return value.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("ro");
  }
  const catalog = window.literaryCatalog.map(([path, title, iso, date, content]) => ({
    path, title, iso, date, key: fold(title + "\n" + content),
  }));
  function renderSearch() {
    const terms = fold(input.value).trim().split(/\s+/).filter(Boolean);
    results.hidden = status.hidden = !terms.length;
    defaultContent.hidden = Boolean(terms.length);
    results.replaceChildren();
    if (!terms.length) return;
    const matches = catalog.filter(post => terms.every(term => post.key.includes(term)));
    status.textContent = matches.length === 0 ? "Niciun rezultat." :
      matches.length === 1 ? "1 rezultat" : `${matches.length} rezultate`;
    const fragment = document.createDocumentFragment();
    for (const post of matches) {
      const row = document.createElement("li");
      const link = document.createElement("a");
      const title = document.createElement("span");
      const time = document.createElement("time");
      link.className = "row";
      link.href = document.body.dataset.root + post.path;
      title.className = "row-title";
      title.textContent = post.title;
      time.dateTime = post.iso;
      time.textContent = post.date;
      link.append(title, time);
      row.append(link);
      fragment.append(row);
    }
    results.append(fragment);
  }
  search.hidden = false;
  search.addEventListener("submit", event => event.preventDefault());
  input.addEventListener("input", renderSearch);
  input.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      input.value = "";
      renderSearch();
    }
  });
  renderSearch();
})();
