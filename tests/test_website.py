"""Project website."""

from hashlib import sha256
from pathlib import Path
import re

import pytest

DOCS = Path(__file__).parent.parent / "docs"


@pytest.mark.parametrize("name", ["script.js", "style.css"])
def test_changed_files_get_a_new_address(name):
    """Otherwise browsers mix a new page with an old script or style."""
    used = re.search(rf'"{name}\?v=(\w+)"', (DOCS / "index.html").read_text("utf-8"))
    assert used
    assert used[1] == sha256((DOCS / name).read_bytes()).hexdigest()[:8]
