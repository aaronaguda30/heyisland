import subprocess
import sys
from pathlib import Path

import catalog

ROOT = Path(__file__).resolve().parent.parent


def test_every_feature_is_complete():
    ids = [f["id"] for f in catalog.FEATURES]
    assert len(ids) == len(set(ids))
    for f in catalog.FEATURES:
        assert f["name"] and f["what"] and f["icon"] and len(f["say"]) >= 2, f["id"]
        assert f["needs"] in catalog.NEEDS, f["id"]


def test_setup_links_point_somewhere_real():
    import tomllib
    sections = set(tomllib.loads((ROOT / "config.example.toml").read_text()))
    for f in catalog.FEATURES:
        assert f["setup"] in (None, "phone", "ai") or f["setup"] in sections, f"{f['id']}: {f['setup']}"


def test_search():
    assert {f["id"] for f in catalog.search("screenshot")} >= {"screen", "tophone"}
    assert catalog.search("needs phone") and all(f["needs"] == "phone" for f in catalog.search("needs phone"))
    assert catalog.search("") == catalog.FEATURES
    assert catalog.search("zzzz") == []


def test_home_suggestions_are_real_examples():
    phrases = {s for f in catalog.FEATURES for s in f["say"]}
    assert all(t in phrases for t in catalog.TRY)


def test_readme_feature_table_matches_the_app():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "readme_features.py"), "--check"])
    assert r.returncode == 0, "Run: python3 tools/readme_features.py"


def test_one_version_number():
    import re
    import tomllib
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    assert 'VERSION = "' not in (ROOT / "app.py").read_text(), "app.py must read the version from pyproject.toml"
