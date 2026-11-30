# Octavian Petrescu · Poezii

Site static de autor pentru GitHub Pages. Ediția include toate cele 167 de postări publice identificate în [arhiva Blogger](https://arhiva-octavianpetrescu-poezii.blogspot.com/).

## Deschide site-ul pe Mac

Dezarhivează proiectul și deschide `public/index.html` în Safari sau Chrome. Meniul **Poezii** deschide indexul cronologic, de la cele mai recente postări la cele mai vechi. **Index alfabetic** este disponibil în același meniu. Poți explora arhiva, căuta în text, schimba tema și deschide o postare la întâmplare direct din această copie. Pentru regenerare este suficient Python 3.9 sau o versiune mai nouă.

```sh
python3 scripts/build.py
```

| Director sau fișier | Conținut |
| --- | --- |
| `content/blogger/` | Fragmentele literare originale, câte un fișier HTML per postare, și metadatele lor |
| `content/noi/` | Textele adăugate ulterior de autor |
| `source/blogger/` | Răspunsurile integrale din fluxul Blogger și sitemap-ul sursă |
| `source/browser.json` | Inventarele, titlurile, datele și referințele DOM capturate din Blogger |
| `assets/site.css` | Tipografia, culorile și structura vizuală |
| `scripts/` | Importul, generatorul și testele de integritate |
| `public/` | Copia locală completă pentru consultare, cu indexarea dezactivată |
| `Raport-integritate.md` | Inventarul și rezultatul individual al verificării |

## Adaugă un text

1. Creează un subdirector în `content/noi/`. Folosește litere mici ASCII, cifre și cratime, de exemplu `titlul-poeziei`. Numele devine parte din URL-ul permanent al textului.
2. Salvează corpul literar în `text.txt`, ca UTF-8 fără BOM, cu terminatori LF. Scrie versurile, strofele, dedicațiile și notele exact cum le vrei afișate. Spațiile și rândurile sunt păstrate.
3. Adaugă în același subdirector `meta.json` cu aceste câmpuri, completate cu titlul și data textului tău.

   ```json
   {
     "titlu": "Titlul exact",
     "data": "2026-12-01",
     "data_afisata": "1 decembrie 2026"
   }
   ```

4. Rulează `python3 scripts/build.py` și deschide `public/index.html`. Generatorul actualizează automat ambele indexuri, căutarea, navigarea și sitemap-ul.

Adresele postărilor Blogger urmează calea originală, precum `2025/04/slug.html`. Adresele textelor noi folosesc `poezii/titlul-poeziei/`. Păstrează numele subdirectorului și calea fiecărui text după publicare. Pentru schimbări vizuale, modifică `assets/site.css` și rulează din nou generatorul. Generatorul compară fișierele Blogger cu arhiva la fiecare rulare.

## Verifică integritatea

```sh
python3 scripts/verify.py
python3 scripts/verify.py --local-browser verificare.html
```

Deschide `verificare.html` în Safari. După ce testul s-a încheiat, apasă **Salvează rezultatele** și folosește adresa fișierului descărcat.

```sh
python3 scripts/verify.py --browser-result ~/Downloads/audit-site-literar.json --report Raport-integritate.md
```

Auditul eșuează la o diferență în corp, titlu, dată, text DOM, text afișat sau structură de redare. Raportul cere verificarea tuturor postărilor în ambele teme și la toate cele trei lățimi. Amprenta ediției leagă rezultatul de fișierele exacte verificate. Poți revalida o versiune generată pentru publicare cu opțiunea `--site release`.

## Publică pe GitHub Pages după ce aprobi ediția

1. Pune conținutul acestui director în rădăcina unui repository GitHub. Include și `.github/workflows/pages.yml`.
2. În repository, deschide **Settings → Pages** și alege **GitHub Actions** ca sursă de publicare.
3. Când ediția este aprobată, deschide **Actions → Publică ediția verificată → Run workflow** pe ramura principală. Acțiunea preia adresa Pages, generează varianta indexabilă, verifică textele și navigarea în Chromium și publică directorul `release/` doar dacă toate testele trec.
4. Adresa afișată în **Settings → Pages** trebuie să coincidă cu adresa canonică din pagini. Workflow-ul rulează la cerere și pentru actualizările viitoare.

Pentru a construi manual ediția de publicare, folosește adresa HTTPS exactă, inclusiv numele repository-ului dacă site-ul este găzduit într-un subdirector.

```sh
python3 scripts/build.py --release --url https://NUME.github.io/REPO/ --out release
```

Poți salva adresa exactă în `site.json`, în câmpul `url`, pentru rulările locale. Adresa folosită de GitHub Actions vine direct din setările Pages. Ediția locală folosește domeniul rezervat `example.invalid` ca substitut de previzualizare.

## Google Search Console și domeniu propriu

După publicare, adaugă proprietatea URL-prefix pentru adresa site-ului în Search Console. Dacă folosești verificarea prin meta tag, introdu doar valoarea `content` din tag în `google_site_verification`, în `site.json`, apoi publică din nou și confirmă proprietatea. Trimite adresa exactă a fișierului `sitemap.xml` în raportul **Sitemaps**.

Pentru un domeniu personal, configurează domeniul și DNS-ul în GitHub Pages, activează HTTPS și rulează din nou workflow-ul. Căile postărilor se păstrează și metadatele folosesc noul domeniu. Pe un site de proiect GitHub, `robots.txt` din subdirector nu controlează domeniul. Sitemap-ul se poate trimite direct din Search Console. Pe un domeniu propriu la rădăcină, `robots.txt` include adresa acestuia.

[Publicarea prin GitHub Actions](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site) · [Domeniu personal](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site) · [Trimiterea sitemap-ului la Google](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap)
