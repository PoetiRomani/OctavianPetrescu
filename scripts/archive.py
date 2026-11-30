"""Read the preserved Blogger responses and verify the independent public inventories."""
import hashlib
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source"
CONTENT = ROOT / "content"
BROWSER = SOURCE / "browser.json"
BLOG = "https://arhiva-octavianpetrescu-poezii.blogspot.com/"
POST_PATH = re.compile(r"[0-9]{4}/[0-9]{2}/[a-z0-9-]+\.html")
NEW_PATH = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
ROMAN = re.compile(r"(?:I|II|III|IV|V|VI|VII|VIII|IX|X)\.")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return path.read_bytes().decode("utf-8")


def json_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def capture_checksum(text):
    """Checksum used while transferring the verbatim browser capture."""
    checksum = 2166136261
    data = text.encode("utf-16-le")
    for low, high in zip(data[::2], data[1::2]):
        checksum = ((checksum ^ (low + 256 * high)) * 16777619) & 0xFFFFFFFF
    return f"{checksum:08x}"


class LiteraryMarkup(HTMLParser):
    def handle_starttag(self, tag, attrs):
        require(tag in {"p", "span", "br", "i"}, f"Marcaj Blogger neașteptat: {tag}")
        for key, value in attrs:
            require(key in {"class", "style"} and value is not None, f"Atribut neașteptat: {key}")
            if key == "style":
                require(not re.search(r"url\s*\(|expression\s*\(|@import", value, re.I),
                        "Referință activă în stilul importat.")

    def handle_endtag(self, tag):
        require(tag in {"p", "span", "br", "i"}, f"Marcaj Blogger neașteptat: /{tag}")

    def handle_comment(self, data):
        require(False, "Comentariu HTML neașteptat în corpul importat.")

    def handle_decl(self, decl):
        require(False, "Declarație HTML neașteptată în corpul importat.")


def read_source():
    checks = {}
    for line in read(SOURCE / "SHA256SUMS").splitlines():
        checksum, name = line.split("  ", 1)
        require(name == "browser.json" or re.fullmatch(r"blogger/(?:feed-[0-9]{3}\.json|sitemap\.xml)", name),
                "Intrare neașteptată în lista de amprente.")
        checks[name] = checksum
    snapshot_files = {BROWSER.relative_to(SOURCE).as_posix()}
    snapshot_files.update(p.relative_to(SOURCE).as_posix() for p in (SOURCE / "blogger").iterdir() if p.is_file())
    require(set(checks) == snapshot_files, "Lista de amprente a sursei este incompletă.")
    for name in sorted(checks):
        require(sha((SOURCE / name).read_bytes()) == checks[name], f"Arhiva păstrată diferă: {name}")
    evidence = json.loads(read(BROWSER))
    require(evidence["source"] == BLOG, "Adresa sursei diferă.")
    archive_files = [SOURCE / "blogger" / f"feed-{page['start']:03}.json" for page in evidence["feed"]]
    require(set(archive_files) == set((SOURCE / "blogger").glob("feed-*.json")),
            "Lista răspunsurilor Blogger diferă.")
    expected_start = 1
    entries = []
    total = None
    for path, page in zip(archive_files, evidence["feed"]):
        raw = read(path)
        require(capture_checksum(raw) == page["checksum"], f"Captura sursă diferă: {path.name}")
        feed = json.loads(raw)["feed"]
        start = int(feed["openSearch$startIndex"]["$t"])
        count = int(feed["openSearch$totalResults"]["$t"])
        if total is None:
            total = count
        require(start == expected_start == page["start"] and count == total,
                f"Paginare Blogger inconsistentă: {path.name}")
        chunk = feed["entry"]
        require(len(chunk) == min(int(feed["openSearch$itemsPerPage"]["$t"]), total - start + 1),
                f"Număr de postări neașteptat: {path.name}")
        entries.extend(chunk)
        expected_start += len(chunk)
    require(len(entries) == total, "Fluxul Blogger este incomplet.")
    sitemap_raw = read(SOURCE / "blogger" / "sitemap.xml")
    require(capture_checksum(sitemap_raw) == evidence["sitemap"]["checksum"], "Sitemap-ul sursă diferă.")
    sitemap = ElementTree.fromstring(sitemap_raw)
    sitemap_urls = [node.text for node in sitemap.findall("s:url/s:loc", NS)]
    feed_urls = [next(link["href"] for link in e["link"] if link["rel"] == "alternate") for e in entries]
    ids = [e["id"]["$t"].split("-")[-1] for e in entries]
    page_evidence = evidence["posts"]
    archive_urls = {url for page in page_evidence for url in page["archive"]}
    listing_urls = {url for page in evidence["listing"] for url in page["posts"]}
    require(len(set(ids)) == len(set(feed_urls)) == total, "ID-uri sau URL-uri duplicate.")
    require(len(sitemap_urls) == total and set(sitemap_urls) == set(feed_urls) == archive_urls,
            "Fluxul, sitemap-ul și arhiva pe zile conțin inventare diferite.")
    require(listing_urls <= archive_urls and len(evidence["listing"][-1]["posts"]) > 0
            and evidence["listing"][-1]["next"] is None, "Paginarea publică nu a fost verificată.")
    require([page["url"] for page in page_evidence] == feed_urls, "Verificarea postărilor este incompletă.")
    posts = []
    for entry, url, ident, browser in zip(entries, feed_urls, ids, page_evidence):
        title = entry["title"]["$t"]
        path = urlsplit(url).path[1:]
        require(url == BLOG + path and POST_PATH.fullmatch(path), f"Adresă originală neașteptată: {url}")
        require(browser["id"] == ident and browser["canonical"] == url, f"Identitate diferită: {url}")
        require(browser["title"] == "\n" + title + "\n", f"Titlu diferit: {url}")
        published = entry["published"]["$t"]
        require(datetime.fromisoformat(published).replace(microsecond=0) == datetime.fromisoformat(browser["dateIso"]),
                f"Dată diferită: {url}")
        require(entry["content"]["type"] == "html", f"Corp neacceptat: {url}")
        raw = entry["content"]["$t"]
        LiteraryMarkup().feed(raw)
        lines = [line.strip() for line in browser["visible"].splitlines() if line.strip()]
        numbered = [line for line in lines if ROMAN.fullmatch(line)]
        multipart = len(numbered) > 1
        posts.append({
            "id": ident, "url": url, "path": path, "title": title, "date": published, "date_html": browser["dateIso"],
            "date_text": browser["date"][1:-1], "html": raw, "sha256": sha(raw.encode()),
            "format": "blogger", "multipart": multipart, "lines": lines, "browser": browser,
        })
    return posts, {
        "identified": total, "sitemap": len(sitemap_urls), "daily": len(archive_urls),
        "listings": len(evidence["listing"]), "listed": len(listing_urls),
        "missing_from_listing": [url for url in feed_urls if url not in listing_urls],
        "captured": evidence["captured"],
    }


def import_original():
    posts, _ = read_source()
    for post in posts:
        path = CONTENT / "blogger" / (post["id"] + ".html")
        raw = post["html"].encode()
        if path.exists():
            require(path.read_bytes() == raw, f"Fișierul importat a fost modificat: {path.name}")
        else:
            path.write_bytes(raw)
    metadata = [{key: p[key] for key in ("id", "url", "path", "title", "date", "date_html", "date_text", "sha256")}
                for p in posts]
    index = CONTENT / "blogger" / "index.json"
    if index.exists():
        require(json.loads(read(index)) == metadata, "Metadatele importate au fost modificate.")
    else:
        json_write(index, metadata)
    return len(posts)


def read_posts():
    originals, facts = read_source()
    index = json.loads(read(CONTENT / "blogger" / "index.json"))
    require(len(index) == len(originals), "Indexul conținutului importat este incomplet.")
    expected = {p["id"] + ".html" for p in originals}
    require({p.name for p in (CONTENT / "blogger").glob("*.html")} == expected,
            "Lista fișierelor literare importate diferă.")
    for metadata, post in zip(index, originals):
        require(metadata == {key: post[key] for key in ("id","url","path","title","date","date_html","date_text","sha256")},
                f"Metadatele de lucru diferă de Blogger: {post['id']}")
        path = CONTENT / "blogger" / (post["id"] + ".html")
        require(path.read_bytes() == post["html"].encode(), f"Textul de lucru diferă de Blogger: {path.name}")
    additions = []
    for folder in sorted((CONTENT / "noi").iterdir()):
        if not folder.is_dir():
            continue
        slug = folder.name
        require(NEW_PATH.fullmatch(slug), f"Nume de director invalid: {slug}")
        meta = json.loads(read(folder / "meta.json"))
        for key in ("titlu", "data", "data_afisata"):
            require(isinstance(meta[key], str) and meta[key].strip(), f"Câmp invalid: {slug}/{key}")
        datetime.fromisoformat(meta["data"])
        text = read(folder / "text.txt")
        for value in (meta["titlu"], meta["data_afisata"], text):
            require("\r" not in value and "\0" not in value and not value.startswith("\ufeff"),
                    f"Salvați {slug} ca UTF-8 fără BOM, cu rânduri LF.")
        additions.append({
            "id": slug, "path": f"poezii/{slug}/index.html", "title": meta["titlu"],
            "date": meta["data"], "date_html": meta["data"], "date_text": meta["data_afisata"], "format": "text",
            "text": text, "multipart": bool(meta.get("mai_multe_parti", False)),
        })
    return originals, additions, facts


if __name__ == "__main__":
    print(f"Postări Blogger importate și verificate: {import_original()}")
