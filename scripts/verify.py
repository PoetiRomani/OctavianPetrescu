"""Check source fidelity, generated HTML, and the results of a browser audit."""
import argparse
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

from archive import NS, ROOT, json_write, read, read_posts, require, sha
from build import BODY_END, BODY_OPEN, CHRONOLOGY, INDEX, canonical, e, js

SIZES = (390, 768, 1440)
THEMES = ("light", "dark")


class Document(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.ids = set()
        self.canonical = None
        self.meta = {}
        self.feed(read(path))
        self.close()

    def handle_starttag(self, tag, attrs):
        info = dict(attrs)
        ident = info.get("id")
        if ident:
            require(ident not in self.ids, f"ID HTML repetat: {ident}")
            self.ids.add(ident)
        if tag in {"a", "link", "script"}:
            address = info.get("href") or info.get("src")
            if address:
                if tag == "link" and info.get("rel") == "canonical":
                    self.canonical = address
                else:
                    self.links.append(address)
        if tag == "meta":
            key = info.get("name") or info.get("property")
            if key:
                self.meta[key] = info.get("content")


def article_parts(document):
    require(document.count(BODY_OPEN) == document.count(BODY_END) == 1, "Delimitare a corpului literar diferită.")
    body = document.split(BODY_OPEN, 1)[1].split(BODY_END, 1)[0]
    title = re.findall(r"<h1 data-literary-title>(.*?)</h1>", document, re.S)
    date = re.findall(r'<time class="published" data-literary-date datetime="([^"]*)">(.*?)</time>', document, re.S)
    require(len(title) == len(date) == 1, "Titlu sau dată literară lipsă.")
    return title[0], date[0], body


def diff_at(actual, expected):
    index = next((i for i, pair in enumerate(zip(actual, expected)) if pair[0] != pair[1]),
                 min(len(actual), len(expected)))
    return f"la caracterul {index + 1}; sursă {expected[index:index+10]!r}, pagină {actual[index:index+10]!r}"


def exact(actual, expected, label):
    require(actual == expected, label + (" diferă " + diff_at(actual, expected) if actual != expected else ""))


def check_files(site, posts, base, expected, published):
    observed = {path.relative_to(site).as_posix() for path in site.rglob("*.html")}
    require(observed == expected, "Inventarul fișierelor HTML a fost modificat.")
    docs = {path: Document(site / path) for path in observed}
    for path in sorted(observed):
        doc = docs[path]
        require(doc.canonical == canonical(base, path) == doc.meta.get("og:url"), f"Canonical diferit: {path}")
        require(doc.meta.get("robots") == ("index, follow" if published else "noindex, nofollow"),
                f"Directivă robots diferită: {path}")
        require(doc.meta.get("description") and doc.meta.get("og:title"), f"Metadate lipsă: {path}")
        for address in doc.links:
            target = urlsplit(address)
            if target.scheme or target.netloc:
                continue
            resolved = (site / path).parent / unquote(target.path) if target.path else site / path
            try:
                local = resolved.resolve().relative_to(site.resolve()).as_posix()
            except ValueError:
                raise ValueError(f"Trimitere din {path} în afara site-ului: {address}")
            if resolved.is_dir():
                local = local.rstrip("/") + "/index.html"
            require((site / local).is_file(), f"Trimitere invalidă din {path}: {address}")
            if target.fragment and local in docs:
                require(unquote(target.fragment) in docs[local].ids, f"Ancoră invalidă din {path}: {address}")

    for post in posts:
        path = post["path"]
        title, (date_iso, date), body = article_parts(read(site / path))
        exact(title, "\n" + e(post["title"]) + "\n", path + " / titlu HTML")
        exact(date, "\n" + e(post["date_text"]) + "\n", path + " / dată afișată")
        exact(date_iso, e(post["date_html"]), path + " / datetime")
        expected_body = "\n" + post["html"] + "\n" if post["format"] == "blogger" else e(post["text"])
        exact(body, expected_body, path + " / corp HTML")
    for path in (INDEX, CHRONOLOGY):
        targets = Counter(((site / path).parent / urlsplit(address).path).resolve()
                          for address in docs[path].links if not urlsplit(address).scheme)
        require(all(targets[(site / p["path"]).resolve()] == 1 for p in posts),
                f"{path} nu leagă exact o dată fiecare postare.")
    sitemap = ElementTree.parse(site / "sitemap.xml")
    urls = [node.text for node in sitemap.findall("s:url/s:loc", NS)]
    require(len(urls) == len(expected) and set(urls) == {canonical(base, p) for p in expected},
            "Sitemap-ul generat diferă de paginile HTML.")
    robots = read(site / "robots.txt")
    exact(robots, f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n" if published
          else "User-agent: *\nDisallow: /\n", "robots.txt")
    return sha("\n".join(f"{p.relative_to(site).as_posix()} {sha(p.read_bytes())}"
                         for p in sorted(site.rglob("*")) if p.is_file()).encode())


def browser_reference(post):
    if post["format"] == "blogger":
        reference = post["browser"]
        return {key: reference[key] for key in ("dom", "visible", "title", "titleVisible", "date", "dateVisible", "dateIso")}
    return {
        "dom": post["text"], "visible": post["text"], "title": "\n" + post["title"] + "\n",
        "titleVisible": None, "date": "\n" + post["date_text"] + "\n", "dateVisible": None,
        "dateIso": post["date_html"],
    }


def browser_data(site, records, digest, outfile, local=False):
    items = [{"path": p["path"], "expected": browser_reference(p)} for p in records]
    if not local:
        json_write(outfile, {"digest": digest, "sizes": SIZES, "themes": THEMES, "posts": items})
        return
    css = read(site / "assets/site.css")
    for item, post in zip(items, records):
        document = read(site / item["path"])
        document = re.sub(r"<script\b[^>]*>.*?</script>", "", document, flags=re.S | re.I)
        item["html"] = re.sub(r'<link rel="stylesheet" href="[^"]+">', lambda _: "<style>" + css + "</style>", document)
        if post["format"] == "blogger":
            original = ('<section aria-hidden="true" style="position:fixed;inset:0 auto auto 0;width:100%;'
                        'pointer-events:none;opacity:0"><div id="source-fragment" '
                        'style="font:17px/normal serif;white-space:normal">'
                        + "\n" + post["html"] + "\n</div></section>")
            item["html"] = item["html"].replace("</body>", original + "</body>", 1)
    check_script = read(ROOT / "scripts/browser-check.js")
    document = f"""<!doctype html><html lang="ro"><meta charset="utf-8">
<title>Verificare în browser | Octavian Petrescu</title>
<h1>Verificare în browser</h1>
<p id="status" role="status">Verificarea este în curs.</p>
<button type="button" id="save" hidden>Salvează rezultatele</button>
<pre id="errors"></pre>
<script>const input = {js({"digest": digest, "sizes": SIZES, "themes": THEMES, "posts": items})};</script>
<script>{check_script}</script>
</html>"""
    outfile.write_text(document, encoding="utf-8")


def validate_browser(report, posts, digest):
    require(report["digest"] == digest, "Rezultatele din browser aparțin altui build.")
    require(isinstance(report["engine"], str) and report["engine"], "Browserul nu a fost identificat.")
    need = {(p["path"], width, theme) for p in posts for width in SIZES for theme in THEMES}
    checks = report["results"]
    observed = {(row["path"], row["width"], row["theme"]) for row in checks}
    require(len(checks) == len(need) and observed == need, "Lista verificărilor în browser este incompletă.")
    errors = [row for row in checks if row["differences"]]
    require(not errors, "Diferențe în browser: " + json.dumps(errors[:3], ensure_ascii=False))
    return len(checks), report["engine"], sum(bool(row.get("browserLineSerialization")) for row in checks)


def expand_receipt(data, posts):
    if "receipt" not in data:
        return data
    cases = [(p["path"], width, theme) for p in posts for width in SIZES for theme in THEMES]
    stripe = "".join(data["receipt"])
    require(len(stripe) == len(cases) and set(stripe) <= {".", "S"},
            "Bonul de audit este incomplet sau indică diferențe.")
    return {**data, "results": [
        {"path": path, "width": width, "theme": theme, "differences": [],
         "browserLineSerialization": char == "S"}
        for (path, width, theme), char in zip(cases, stripe)
    ]}


def report_file(path, originals, additions, facts, browser, page_count):
    multipart = [p for p in originals if p["multipart"]]
    short = [p for p in originals if len(p["lines"]) == 1]
    require(not set(p["id"] for p in multipart) & set(p["id"] for p in short), "Clasificare inconsistentă.")
    check_count, engine, serialization = browser
    out = [
        "# Raport de integritate", "",
        "**Octavian Petrescu · Poezii**", "",
        f'Captură Blogger din {facts["captured"]}. Verificarea ediției statice a trecut.', "",
        "| Verificare | Rezultat |", "| --- | ---: |",
        f'| Postări identificate în sursă | {facts["identified"]} |',
        f'| Adrese unice în sitemap-ul Blogger | {facts["sitemap"]} |',
        f'| Adrese unice în arhiva pe zile | {facts["daily"]} |',
        f'| Adrese unice în paginarea publică ({facts["listings"]} pagini) | {facts["listed"]} |',
        f'| Postări Blogger importate | {len(originals)} |',
        f'| Poezii publicate fără părți numerotate | {len(originals)-len(multipart)-len(short)} |',
        f'| Creații cu mai multe părți numerotate în sursă | {len(multipart)} |',
        f'| Postări literare de un singur rând | {len(short)} |',
        f'| Pagini literare | {len(originals)+len(additions)} |',
        f'| Pagini HTML în total | {page_count} |',
        f'| Verificări în browser | {check_count} |',
        "| Diferențe de text, omisiuni sau erori | 0 |", "",
        "## Metodă", "",
        "Corpul HTML importat este comparat caracter cu caracter cu răspunsul Blogger integral. "
        "Titlul și data afișată sunt verificate separat. Linkurile și sitemap-ul sunt comparate cu inventarul generat.", "",
        f"Motorul verificat raportează: {engine}. "
        "Fiecare pagină a fost verificată la 390, 768 și 1440 px, în ambele teme, cu scripturile site-ului dezactivate. "
        "Am comparat textul DOM cu captura paginii publice Blogger, caracter cu caracter. "
        "În același motor de browser, am comparat textul afișat de pagina nouă cu textul afișat "
        "de fragmentul HTML original, inclusiv spațiile și rândurile goale. "
        "Liniile lungi se pot rearanja în funcție de lățimea ecranului.", "",
        f"În {serialization} cazuri, serializarea rândurilor prin innerText diferă între motorul capturii "
        "Blogger și cel al auditului. Verificarea compară fragmentul original și pagina generată "
        "în același motor, unde diferențele de afișare sunt zero.", "",
        "Tipul «cu mai multe părți» provine din secțiunile numerotate existente în corpul original. "
        "Părțile rămân pe aceeași pagină și în aceeași ordine. "
        "«Proiect 20» este inclus integral, ca postare literară de un singur rând.", "",
        "Fluxul Blogger păstrează milisecundele pentru sortare și metadate. Câmpul datetime din HTML "
        "reproduce precizia paginii Blogger, iar data vizibilă păstrează scrierea originală.", "",
        "Paginarea publică nu a afișat patru adrese prezente în flux, sitemap și arhiva pe zile. "
        "Fiecare dintre acestea are o pagină individuală verificată.", "",
    ]
    out += [f"- [{url.rsplit('/',1)[1]}]({url})" for url in facts["missing_from_listing"]]
    out += ["", "## Rezultat individual", "",
            "| Nr. | Titlu original | Tip | HTML | Browser |", "| ---: | --- | --- | --- | --- |"]
    for i, p in enumerate(originals + additions, 1):
        title = p["title"].replace("|", "\\|").replace("\n", " ")
        if p in multipart:
            label = "Mai multe părți"
        elif p in short:
            label = "Postare"
        else:
            label = "Poezie"
        out.append(f"| {i} | {title} | {label} | Identic | Identic |")
    out += ["", "Titlurile din tabel sunt destinate lecturii. "
            "În fișierele de conținut și în HTML sunt păstrate și spațiile de la extremități.", ""]
    path.write_text("\n".join(out), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=ROOT / "public")
    parser.add_argument("--prepare-browser", type=Path, help="Referință JSON pentru testarea în browser.")
    parser.add_argument("--local-browser", type=Path, help="Pagină locală de audit pentru Safari.")
    parser.add_argument("--browser-result", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    site = args.site.resolve()
    originals, additions, facts = read_posts()
    posts = originals + additions
    expected = {"index.html", INDEX, CHRONOLOGY, *(p["path"] for p in posts)}
    home = Document(site / "index.html")
    digest = check_files(site, posts, home.canonical, expected, home.meta["robots"] == "index, follow")
    print(f"{len(posts)} texte și {len(expected)} pagini HTML verificate. SHA-256 {digest}")
    if args.prepare_browser:
        browser_data(site, posts, digest, args.prepare_browser)
    if args.local_browser:
        browser_data(site, posts, digest, args.local_browser, local=True)
    if args.report:
        require(args.browser_result is not None, "Raportul final necesită un audit complet în browser.")
    if args.browser_result:
        browser = validate_browser(expand_receipt(json.loads(read(args.browser_result)), posts), posts, digest)
        print(f"{browser[0]} verificări în browser fără diferențe.")
        if args.report:
            report_file(args.report, originals, additions, facts, browser, len(expected))


if __name__ == "__main__":
    main()
