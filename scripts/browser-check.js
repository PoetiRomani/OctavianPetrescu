/* Local audit page. The production scripts are disabled in every tested iframe. */
const status = document.getElementById("status");
const pause = () => new Promise(resolve => setTimeout(resolve, 0));
const readers = Array.from({ length: 4 }, () => {
  const iframe = document.createElement("iframe");
  iframe.style.cssText = "position:absolute;left:-2000px;top:0;height:820px;border:0";
  iframe.title = "Pagină de verificare";
  document.body.append(iframe);
  return iframe;
});
const cases = input.posts.flatMap(post => input.sizes.flatMap(width => input.themes.map(theme => ({
  ...post, width, theme,
}))));
const results = [];
let cursor = 0;
async function audit(frame) {
  while (cursor < cases.length) {
    const { path, expected, html, width, theme } = cases[cursor++];
    frame.style.width = width + "px";
    const doc = await new Promise(resolve => {
      frame.onload = () => resolve(frame.contentDocument);
      frame.srcdoc = html.replace('<html lang="ro">', `<html lang="ro" data-theme="${theme}">`);
    });
    const body = doc.querySelector("[data-literary-body]");
    const title = doc.querySelector("[data-literary-title]");
    const date = doc.querySelector("[data-literary-date]");
    const observed = {
      dom: body?.textContent,
      visible: body?.innerText,
      title: title?.textContent,
      titleVisible: title?.innerText,
      date: date?.textContent,
      dateVisible: date?.innerText,
      dateIso: date?.getAttribute("datetime"),
    };
    const differences = [];
    const source = doc.getElementById("source-fragment");
    const reference = { ...expected };
    if (source) {
      reference.visible = source.innerText;
      const insertedMarkup = body?.innerHTML.replace("<!-- corp-literar:inceput -->", "")
        .replace("<!-- corp-literar:sfarsit -->", "");
      if (insertedMarkup !== source.innerHTML || source.textContent !== expected.dom) {
        differences.push({ field: "sourceMarkup" });
      }
      const structural = element => Array.from(element.querySelectorAll("*")).map(node => {
        const css = doc.defaultView.getComputedStyle(node);
        return [node.tagName, css.display, css.whiteSpace, css.textTransform, css.visibility];
      });
      if (JSON.stringify(structural(body)) !== JSON.stringify(structural(source))) {
        differences.push({ field: "textFlow" });
      }
    }
    for (const [field, value] of Object.entries(reference)) {
      if (value === null || observed[field] === value) continue;
      const actual = observed[field] ?? "";
      let at = 0;
      while (at < value.length && actual[at] === value[at]) at++;
      differences.push({ field, at, expected: value.slice(at, at + 16), actual: actual.slice(at, at + 16) });
    }
    const root = doc.documentElement;
    if (root.clientWidth !== width || root.scrollWidth > width) {
      differences.push({ field: "viewport", width, client: root.clientWidth, scroll: root.scrollWidth });
    }
    if (doc.defaultView.getComputedStyle(root).colorScheme !== theme) {
      differences.push({ field: "theme", theme });
    }
    results.push({ path, width, theme, differences, browserLineSerialization: Boolean(source && source.innerText !== expected.visible) });
    status.textContent = `${results.length} / ${cases.length} verificate`;
    await pause();
  }
}
Promise.all(readers.map(audit)).then(() => {
  readers.forEach(frame => frame.remove());
  const errors = results.filter(row => row.differences.length);
  window.literaryBrowserAudit = { digest: input.digest, engine: navigator.userAgent, results };
  const observed = new Map(results.map(row => [JSON.stringify([row.path, row.width, row.theme]), row]));
  const ordered = cases.map(row => observed.get(JSON.stringify([row.path, row.width, row.theme])));
  const receipt = document.createElement("p");
  const serialization = ordered.filter(row => row?.browserLineSerialization).length;
  receipt.textContent = `Audit ${input.digest} | ${results.length} | ${errors.length} | ${serialization} | ${navigator.userAgent}`;
  document.body.append(receipt);
  for (let i = 0; i < ordered.length; i += 240) {
    const stripe = document.createElement("p");
    stripe.textContent = "Lot " + (i / 240 + 1) + " " + ordered.slice(i, i + 240)
      .map(row => row?.differences.length ? "E" : row?.browserLineSerialization ? "S" : ".").join("");
    document.body.append(stripe);
  }
  status.textContent = `${results.length} / ${cases.length} verificate. ${errors.length} cazuri cu diferențe.`;
  document.title = errors.length ? `Diferențe (${errors.length})` : `Verificat (${results.length})`;
  document.getElementById("errors").textContent = JSON.stringify(errors.slice(0, 5), null, 2);
  const control = document.getElementById("save");
  control.hidden = false;
  control.addEventListener("click", () => {
    const report = JSON.stringify(window.literaryBrowserAudit);
    const url = URL.createObjectURL(new Blob([report], { type: "application/json" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "audit-site-literar.json";
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
}).catch(error => {
  status.textContent = "Verificarea a eșuat. " + error;
});
