"""Project website."""

import json
from pathlib import Path
import re
import runpy

import pytest

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
SITE = runpy.run_path(str(ROOT / "website" / "build.py"))
PAGES = SITE["build"]()  # fails if a language lacks a text


@pytest.mark.parametrize("path", PAGES)
def test_pages_are_up_to_date(path):
    assert (DOCS / path).read_text("utf-8") == PAGES[path], (
        "Run: python website/build.py"
    )


@pytest.mark.parametrize("path", PAGES)
def test_links_within_the_site(path):
    """Pictures, scripts, other languages and sections exist."""
    html = PAGES[path]
    ids = set(re.findall(r'id="([^"]+)"', html))
    for link in re.findall(r'(?:href|src)="([^"]*)"', html):
        if link.startswith("#"):
            assert link[1:] in ids
        elif not link.startswith("https://"):
            target = (DOCS / path).parent / link.partition("?")[0]
            assert (target / "index.html" if target.is_dir() else target).is_file()
    assert ((DOCS / path).parent / "preview.png").is_file()


def test_same_placeholders_and_markup_in_all_languages():
    """A lost {time} would show up as a gap, a lost tag would break the page."""
    first, *others = SITE["read_texts"]().values()
    for texts in others:
        for key, text in first["demo"].items():
            assert sorted(re.findall(r"{\w+}", text)) == sorted(
                re.findall(r"{\w+}", texts["demo"][key])
            ), key
        for key, text in first.items():
            if key != "demo":
                assert re.findall(r"</?\w+", text) == re.findall(
                    r"</?\w+", texts[key]
                ), key


def test_script_uses_the_texts():
    script = (DOCS / "script.js").read_text("utf-8")
    known = json.loads(re.search(r'id="texts">(.*?)</script>', PAGES["index.html"])[1])
    assert all(f'"{key}"' in script for key in known)
