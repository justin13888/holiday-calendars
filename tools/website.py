#!/usr/bin/env python3
"""Write the site: one page that says which calendar to subscribe to, and the files it links. Standard library only.

  python3 -I tools/website.py TAG ASSETS DIR    ASSETS: what tools/release.py assets made for TAG; DIR: the new site

The addresses are for good: <BASE><calendar>.ics never moves, so whoever subscribes once stays up to date. The page
has no script and loads nothing from anywhere else.
"""
import html, importlib, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "sources")]
import build, release  # noqa: E402

HOST = "justin13888.github.io/holiday-calendars/"
REPO = "https://github.com/justin13888/holiday-calendars"
LANGUAGES = {"en": "English", "fr": "français", "zh-Hant": "繁體中文", "zh-Hans": "简体中文"}
STYLE = """:root{color-scheme:light dark}body{font:1rem/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem}
h2{margin:2rem 0 0;font-size:1.15rem}p{margin:.4rem 0}code{overflow-wrap:anywhere}"""


def page(tag, folder):
    e = html.escape
    items = []
    for f in sorted(n for n in os.listdir(folder) if n.endswith(".tsv")):
        meta, _ = build.read(os.path.join(folder, f))
        sources = importlib.import_module(f[:-4]).SOURCES
        for cal in meta["calendars"]:
            name = f"{f[:-4]}-{cal['column'].lower()}.ics"
            with open(os.path.join(folder, name), encoding="utf-8", newline="") as fh:
                years = [x[0].year for x in release.event_map(fh.read()).values()]
            links = ", ".join(f'<a href="{e(url)}">{e(label)}</a>' for label, url in sources)
            items.append(f"""<section>
<h2 lang="{e(cal['lang'])}">{e(cal['name'])}</h2>
<p>{e(LANGUAGES[cal['column']])}, {min(years)} to {max(years)}. <a href="webcal://{HOST}{name}">Subscribe</a> or <a href="{name}" download>download</a></p>
<p><code>https://{HOST}{name}</code></p>
<p>From: {links}</p>
</section>""")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Holiday calendars</title>
<style>{STYLE}</style>
</head>
<body>
<h1>Holiday calendars</h1>
<p>Public holidays from official sources, each release read and signed by a person. Subscribe and your calendar app
picks up new years and corrections by itself; a download never changes. If your app has no Subscribe button that
works, paste the address into its "add calendar from URL".</p>
<p>In Canada, take your province's calendar, or the federal one if your employer is federally regulated (banks,
airlines, telecoms). They overlap, so take one.</p>
{chr(10).join(items)}
<hr>
<p>Release <a href="{REPO}/releases/tag/{e(tag)}">{e(tag)}</a>. <a href="{REPO}#verify-it-yourself">Verify it
yourself</a>, or <a href="{REPO}/issues/new/choose">report a wrong date</a>. Public domain (CC0 1.0).</p>
</body>
</html>
"""


if __name__ == "__main__":
    if len(sys.argv) != 4 or not release.TAG.fullmatch(sys.argv[1]):
        sys.exit(__doc__)
    tag, assets, out = sys.argv[1:]
    shutil.copytree(assets, out)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="") as f:
        f.write(page(tag, assets))
