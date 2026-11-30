"""Generate and validate the static edition. Requires only Python 3.9+."""
import argparse
import html
import json
import posixpath
import re
import shutil
import tempfile
import unicodedata
from datetime import datetime, timezone
from itertools import groupby
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

from archive import ROOT, json_write, read, read_posts, require

AUTHOR = "Octavian Petrescu"
PREVIEW_URL = "https://example.invalid/"
INDEX = "poezii/index.html"
CHRONOLOGY = "cronologie/index.html"
MONTHS = "ianuarie februarie martie aprilie mai iunie iulie august septembrie octombrie noiembrie decembrie".split()
ALPHABET = "aăâbcdefghiîjklmnopqrsștțuvwxyz"
BODY_OPEN = "<!-- corp-literar:inceput -->"
BODY_END = "<!-- corp-literar:sfarsit -->"


def e(value):
    return html.escape(str(value), quote=True)


def js(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def inline_text(post):
    return post["browser"]["visible"] if post["format"] == "blogger" else post["text"]


def romanian_key(value):
    text = unicodedata.normalize("NFC", value.casefold()).translate(str.maketrans("şţ", "șț"))
    return tuple((ALPHABET.index(c) + 1, "") if c in ALPHABET else (len(ALPHABET) + 1, c)
                 for c in text.strip())


def letter(value):
    for char in unicodedata.normalize("NFC", value.upper()).translate(str.maketrans("ŞŢ", "ȘȚ")):
        if char.isalnum():
            return char if char.isalpha() else "#"
    return "#"


def date_key(post):
    when = datetime.fromisoformat(post["date"])
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def href(current, target):
    return posixpath.relpath(target, posixpath.dirname(current) or ".")


def canonical(base, path):
    return base + (path[:-len("index.html")] if path.endswith("/index.html") or path == "index.html" else path)


def page(path, current, title, description, body, base, published, config, structured, post=None, search=False):
    at = lambda target: e(href(path, target))
    theme = '<button class="theme" type="button" aria-label="Temă întunecată" data-theme-toggle hidden><span class="icon" aria-hidden="true">◐</span><span class="theme-text">Temă</span></button>'
    nav = []
    for label, route in (("Poezii", CHRONOLOGY), ("Index alfabetic", INDEX), ("Caută", CHRONOLOGY + "#cauta")):
        is_current = ' aria-current="page"' if route == current else ""
        nav.append(f'<a href="{at(route)}"{is_current}>{label}</a>')
    scripts = f'<script defer src="{at("assets/paths.js")}"></script>'
    if search:
        scripts += f'<script defer src="{at("assets/catalog.js")}"></script>'
    scripts += f'<script defer src="{at("assets/site.js")}"></script>'
    robots = "index, follow" if published else "noindex, nofollow"
    url = canonical(base, path)
    verification = config.get("google_site_verification")
    verify_tag = f'<meta name="google-site-verification" content="{e(verification)}">' if verification and path == "index.html" else ""
    kind = "article" if post is not None else "website"
    article = f'<meta property="article:published_time" content="{e(post["date"])}">' if post else ""
    source_path = post["path"] if post else ""
    name = AUTHOR if path == "index.html" else f"{title} | {AUTHOR}"
    return f"""<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(name)}</title>
<meta name="description" content="{e(description)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{e(url)}">
<meta property="og:type" content="{kind}">
<meta property="og:locale" content="ro_RO">
<meta property="og:site_name" content="{AUTHOR}">
<meta property="og:title" content="{e(name)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(url)}">
{article}{verify_tag}
<link rel="stylesheet" href="{at("assets/site.css")}">
<script src="{at("assets/theme.js")}"></script>
<script type="application/ld+json">{js(structured)}</script>
{scripts}
</head>
<body data-root="{at("index.html").removesuffix("index.html")}" data-path="{e(source_path)}">
<a class="skip" href="#continut">Sari la conținut</a>
<header class="head"><div class="wrap">
<a class="wordmark" href="{at("index.html")}">{AUTHOR}</a>
<nav class="menu" aria-label="Navigare principală">{"".join(nav)}{theme}</nav>
</div></header>
{body}
<footer class="foot"><div class="wrap"><span>{AUTHOR}</span><a href="{at(CHRONOLOGY)}">Poezii</a></div></footer>
</body>
</html>
"""


def row(post, current):
    return (f'<li><a class="row" href="{e(href(current, post["path"]))}">'
            f'<span class="row-title">{e(post["title"])}</span>'
            f'<time datetime="{e(post["date_html"])}">{e(post["date_text"])}</time></a></li>')


def entries(posts, current):
    return '<ul class="entries">' + "".join(row(p, current) for p in posts) + "</ul>"


def search_box():
    return ('<form class="search" role="search" id="cauta" data-search hidden>'
            '<label class="sr-only" for="cuvinte">Caută după titlu sau în text</label>'
            '<input type="search" id="cuvinte" placeholder="Caută după titlu sau în text" autocomplete="off">'
            '</form>')


def search_results():
    return ('<p class="search-status" data-search-status role="status" hidden></p>'
            '<ul class="entries" data-search-results aria-label="Rezultatele căutării" hidden></ul>')


def index_trail(current):
    links = []
    for name, path in (("Index cronologic", CHRONOLOGY), ("Index alfabetic", INDEX)):
        selected = ' aria-current="page"' if current == path else ""
        links.append(f'<a class="quiet" href="{e(href(current, path))}"{selected}>{name}</a>')
    return '<nav class="index-trail" aria-label="Indexuri">' + "".join(links) + '</nav>'


def random_link(current, target):
    return f'<a class="quiet" data-random href="{e(href(current, target))}"><span aria-hidden="true">↗</span> Lectură aleatorie</a>'


def home(posts):
    return f"""<main class="wrap" id="continut">
<section class="hero" aria-labelledby="nume">
<div><p class="label">Poezii</p><h1 id="nume">{AUTHOR}</h1></div>
<div class="hero-actions"><a class="action" href="{CHRONOLOGY}">Explorează poeziile <span aria-hidden="true">→</span></a>
{random_link("index.html", posts[0]["path"])}</div>
</section>
<section class="collection" aria-labelledby="publicate">
<div class="collection-head"><h2 id="publicate">Poezii publicate</h2>{search_box()}</div>
{search_results()}
<div data-default-content>{entries(posts[:6], "index.html")}{index_trail("index.html")}</div>
</section></main>"""


def catalogue(posts, current, alpha):
    key = (lambda p: letter(p["title"])) if alpha else (lambda p: p["date"][:10])
    groups = []
    for i, (heading, batch) in enumerate(groupby(posts, key), 1):
        if not alpha:
            d = datetime.fromisoformat(heading)
            heading = f"{d.day} {MONTHS[d.month - 1]} {d.year}"
        groups.append((f"grup-{i}", heading, entries(batch, current)))
    jump = ""
    if alpha:
        jump = '<nav class="jump" aria-label="Sari la literă">' + "".join(
            f'<a href="#{ident}">{e(label)}</a>' for ident, label, _ in groups) + "</nav>"
    sections = "".join(f'<section class="division" aria-labelledby="{ident}"><h2 id="{ident}">{e(label)}</h2>{lis}</section>'
                       for ident, label, lis in groups)
    title = "Index alfabetic" if alpha else "Index cronologic"
    return f"""<main class="wrap" id="continut">
<div class="index-intro"><p class="label">Poezii</p><h1>{title}</h1>{index_trail(current)}</div>
<section class="collection" aria-label="{title}">
<div class="collection-head"><p>{len(posts)} de postări</p>{search_box()}</div>
{search_results()}<div data-default-content>{jump}{sections}</div>
</section></main>"""


def poem(post, older, newer, fallback):
    path = post["path"]
    links = []
    for other, rel, label in ((newer, "prev", "Postarea mai recentă"), (older, "next", "Postarea mai veche")):
        if other:
            links.append(f'<a rel="{rel}" href="{e(href(path, other["path"]))}">'
                         f'<span>{label}</span><strong>{e(other["title"])}</strong></a>')
    nav = '<nav class="reader-nav" aria-label="Între postări">' + "".join(links) + '</nav>' if links else ""
    if post["format"] == "blogger":
        text = "\n" + post["html"] + "\n"
        extra = ""
    else:
        text = e(post["text"])
        extra = " new-content"
    return f"""<main class="reader" id="continut">
<div class="reader-top"><a class="quiet" href="{e(href(path, CHRONOLOGY))}"><span aria-hidden="true">←</span> Toate poeziile</a>{random_link(path, fallback)}</div>
<article>
<header class="poem-head">
<h1 data-literary-title>
{e(post["title"])}
</h1>
<time class="published" data-literary-date datetime="{e(post["date_html"])}">
{e(post["date_text"])}
</time>
</header>
<div class="manuscript{extra}" data-literary-body>{BODY_OPEN}{text}{BODY_END}</div>
</article>{nav}
</main>"""


def schema(base, path, title, post=None):
    author_id = base + "#autor"
    author = {"@type": "Person", "@id": author_id, "name": AUTHOR, "url": base}
    url = canonical(base, path)
    if post:
        work = {"@type": "CreativeWork", "@id": url + "#text", "name": title, "url": url,
                "inLanguage": "ro", "author": {"@id": author_id}, "datePublished": post["date"],
                "mainEntityOfPage": url}
        if post.get("url"):
            work["isBasedOn"] = post["url"]
        item = work
    else:
        item = {"@type": "WebSite" if path == "index.html" else "CollectionPage", "name": title,
                "url": url, "inLanguage": "ro", "about": {"@id": author_id}}
    return {"@context": "https://schema.org", "@graph": [author, item]}


def write_site(out, config, originals, additions, base, published):
    posts = sorted(originals + additions, key=date_key, reverse=True)
    require(posts and len({p["path"] for p in posts}) == len(posts), "URL-uri literare duplicate.")
    styles = out / "assets"
    shutil.copytree(ROOT / "assets", styles)
    alpha = sorted(posts, key=lambda p: romanian_key(p["title"]))
    chron = sorted(posts, key=lambda p: p["date"][:10], reverse=True)
    documents = {}

    def add(path, current, title, description, body, post=None, search=False):
        documents[path] = page(path, current, title, description, body, base, published, config,
                               schema(base, path, title, post), post, search)

    add("index.html", None, AUTHOR, f"Poezii de {AUTHOR}. Index cronologic și alfabetic.",
        home(posts), search=True)
    add(CHRONOLOGY, CHRONOLOGY, "Index cronologic", f"Indexul cronologic al poeziilor publicate de {AUTHOR}.",
        catalogue(chron, CHRONOLOGY, False), search=True)
    add(INDEX, INDEX, "Index alfabetic", f"Indexul alfabetic al poeziilor publicate de {AUTHOR}.",
        catalogue(alpha, INDEX, True), search=True)

    for i, post in enumerate(posts):
        fallback = posts[0 if i else min(1, len(posts) - 1)]["path"]
        older = posts[i + 1] if i + 1 < len(posts) else None
        newer = posts[i - 1] if i else None
        description = f'{post["title"]} — {AUTHOR}. Publicat: {post["date_text"]}.'
        add(post["path"], None, post["title"], description, poem(post, older, newer, fallback), post)

    for path, document in documents.items():
        dest = out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(document, encoding="utf-8")

    catalog = [[p["path"], p["title"], p["date_html"], p["date_text"], inline_text(p)] for p in alpha]
    (styles / "catalog.js").write_text(f"window.literaryCatalog={js(catalog)};\n", encoding="utf-8")
    (styles / "paths.js").write_text(f"window.literaryPaths={js([p['path'] for p in posts])};\n", encoding="utf-8")
    node = ElementTree.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in documents:
        item = ElementTree.SubElement(node, "url")
        ElementTree.SubElement(item, "loc").text = canonical(base, path)
    ElementTree.indent(node)
    ElementTree.ElementTree(node).write(out / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    (out / ".nojekyll").touch()
    robots = f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n" if published else "User-agent: *\nDisallow: /\n"
    (out / "robots.txt").write_text(robots, encoding="utf-8")
    return documents


def check_url(value):
    parsed = urlsplit(value)
    require(parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password
            and not parsed.query and not parsed.fragment and not parsed.port and parsed.hostname != "example.invalid"
            and re.fullmatch(r"(?:/[a-zA-Z0-9._-]+)*/?", parsed.path),
            "Setați URL-ul public HTTPS exact, inclusiv subdirectorul repo-ului unde este cazul.")
    return value.rstrip("/") + "/"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "public")
    parser.add_argument("--release", action="store_true", help="Generează paginile indexabile pentru publicare.")
    parser.add_argument("--url", help="URL-ul GitHub Pages sau domeniul propriu.")
    args = parser.parse_args()
    config = json.loads(read(ROOT / "site.json"))
    base = check_url(args.url or config.get("url", "")) if args.release else PREVIEW_URL
    originals, additions, stats = read_posts()
    dest = args.out.resolve()
    require(dest.parent == ROOT and dest.name in {"public", "release"}, "Alegeți directorul public sau release.")
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp) / "site"
        docs = write_site(stage, config, originals, additions, base, args.release)
        from verify import check_files
        check_files(stage, originals + additions, base, set(docs), args.release)
        if dest.exists():
            shutil.rmtree(dest)
        stage.rename(dest)
    print(f"{len(originals)} postări Blogger, {len(additions)} adăugiri, {len(docs)} pagini HTML verificate → {dest.name}")


if __name__ == "__main__":
    main()
