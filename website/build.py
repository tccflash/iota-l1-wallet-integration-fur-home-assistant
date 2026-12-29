"""Build the website in docs/ from page.html and one text file per language.

Run it after every change: python website/build.py

Another language needs a text file here, its address below and its own pictures
(preview.png, qr-iota.png and qr-sui.png) next to the page.
"""

from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import tomllib

SOURCE = Path(__file__).parent
DOCS = SOURCE.parent / "docs"
SITE = "https://tccflash.github.io/iota-l1-wallet-integration-fur-home-assistant/"
# Folder of each language. The first one stays at the address the site always had.
LANGUAGES = {"de": "", "en": "en/"}
FALLBACK = "en"  # for visitors with any other language


def read_texts() -> dict[str, dict]:
    """Return the texts of all languages, which must all have the same keys."""
    texts = {
        lang: tomllib.loads((SOURCE / f"{lang}.toml").read_text("utf-8"))
        for lang in LANGUAGES
    }
    first = next(iter(LANGUAGES))
    for lang, own in texts.items():
        for name, a, b in (
            ("", texts[first], own),
            ("demo.", texts[first]["demo"], own["demo"]),
        ):
            if different := sorted(a.keys() ^ b.keys()):
                raise ValueError(
                    f"Only in {first}.toml or {lang}.toml: "
                    + ", ".join(name + key for key in different)
                )
    return texts


def build() -> dict[str, str]:
    """Return the finished pages: {path in docs: HTML}."""
    texts = read_texts()
    template = (SOURCE / "page.html").read_text("utf-8")
    # A changed file gets a new address. Otherwise browsers mix a new page with an old
    # script or style.
    files = {
        name: f"{name}?v={sha256((DOCS / name).read_bytes()).hexdigest()[:8]}"
        for name in ("script.js", "style.css")
    }
    alternates = "\n".join(
        f'<link rel="alternate" hreflang="{code}" href="{SITE}{LANGUAGES[lang]}">'
        for code, lang in [
            *((lang, lang) for lang in LANGUAGES),
            ("x-default", FALLBACK),
        ]
    )
    pages = {}
    for lang, folder in LANGUAGES.items():
        root = "../" * folder.count("/")
        links = {other: f"{root}{path}" or "./" for other, path in LANGUAGES.items()}
        values = {
            **{key: text for key, text in texts[lang].items() if key != "demo"},
            **{f"demo.{key}": text for key, text in texts[lang]["demo"].items()},
            **files,
            "lang": lang,
            "root": root,
            "address": SITE + folder,
            "alternates": alternates,
            # "<" must not end the script element early.
            "demo": json.dumps(texts[lang]["demo"], ensure_ascii=False).replace(
                "<", "\\u003c"
            ),
            "languages": "".join(
                f'<a href="{links[other]}" lang="{other}" hreflang="{other}" '
                f'aria-label="{escape(texts[other]["language"])}"'
                f"{' aria-current="page"' if other == lang else ''}>{other.upper()}</a>"
                for other in LANGUAGES
            ),
            "hints": "\n".join(
                f'<p class="hint" lang="{other}" hidden>'
                f'<a href="{links[other]}" hreflang="{other}">{texts[other]["hint"]}</a>'
                f'<button type="button" aria-label="{escape(texts[other]["close"])}">'
                "×</button></p>"
                for other in LANGUAGES
                if other != lang
            ),
        }
        used = set(re.findall(r"{{([\w.]+)}}", template))
        if unused := texts[lang].keys() - used - {"demo", "language", "hint", "close"}:
            raise ValueError(f"Not used in page.html: {', '.join(sorted(unused))}")
        # Split once, so the braces of the YAML examples stay as they are.
        parts = re.split(r"{{([\w.]+)}}", template)
        parts[1::2] = [values[key] for key in parts[1::2]]
        pages[f"{folder}index.html"] = "".join(parts)
    return pages


if __name__ == "__main__":
    for path, html in build().items():
        (DOCS / path).parent.mkdir(exist_ok=True)
        (DOCS / path).write_text(html, "utf-8")
        print(f"docs/{path}")
