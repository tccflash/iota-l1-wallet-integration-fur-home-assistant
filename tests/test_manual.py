"""Tests that the manuals name everything as the integration does."""

import json
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).parent.parent
TRANSLATIONS = ROOT / "custom_components" / "wallet2home" / "translations"
MANUALS = [("de", "HANDBUCH.md"), ("en", "MANUAL.en.md")]


def _anchors(path: Path) -> set[str]:
    """Return the anchors GitHub makes of the headings."""
    text = re.sub(r"```.*?```", "", path.read_text("utf-8"), flags=re.S)
    return {
        re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        for heading in re.findall(r"^#+ (.+)$", text, flags=re.M)
    }


@pytest.mark.parametrize(("language", "file"), MANUALS)
def test_manual_names_everything(language: str, file: str) -> None:
    """Every setting, field and entity is in the manual, with the name on the screen."""
    text = (ROOT / file).read_text("utf-8")
    texts = json.loads((TRANSLATIONS / f"{language}.json").read_text("utf-8"))
    item = texts["config_subentries"]["item"]["step"]["user"]
    options = texts["options"]["step"]["init"]
    names = [
        *texts["config"]["step"]["user"]["data"].values(),
        *options["data"].values(),
        options["sections"]["timer_names"]["name"],
        *item["data"].values(),
        *(
            entity["name"]
            .replace("{coin}", "IOTA")
            .replace("{token}", "USDC")
            .replace("{timer}", "Timer 1")
            .replace("{item}", "Kaffee" if language == "de" else "Coffee")
            for entities in texts["entity"].values()
            for entity in entities.values()
        ),
    ]
    assert [name for name in names if name not in text] == []


@pytest.mark.parametrize(
    "file", [*(file for _, file in MANUALS), "README.md", "README.en.md"]
)
def test_links_lead_somewhere(file: str) -> None:
    """Links between the guides point to existing files and headings."""
    text = (ROOT / file).read_text("utf-8")
    links = re.findall(r"\]\((?!https?:)([^)#]*)(?:#([^)]*))?\)", text)
    assert links
    for path, anchor in links:
        target = ROOT / (path or file)
        assert target.is_file(), path
        assert not anchor or anchor in _anchors(target), f"{path}#{anchor}"
