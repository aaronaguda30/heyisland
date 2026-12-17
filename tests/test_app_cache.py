"""The app's settings cache follows changes to config.toml. Needs GTK (system Python), so it skips elsewhere."""
import os
import time

import pytest

gi = pytest.importorskip("gi")


def test_cfg_cache_follows_the_file(tmp_path, monkeypatch):
    try:
        gi.require_version("Gtk", "3.0")
        gi.require_version("XApp", "1.0")
        import app
    except (ValueError, ImportError):
        pytest.skip("GTK or XApp not available")
    conf = tmp_path / "config.toml"
    conf.write_text('[phone]\ninbox = "~/A"\n')
    monkeypatch.setattr(app.settings, "CONFIG", conf)
    monkeypatch.setattr(app.HeyIslandApp, "_cfg_cache", (None, {}))
    assert app.HeyIslandApp.cfg()["phone"]["inbox"] == "~/A"
    conf.write_text('[phone]\ninbox = "~/B"\n')
    later = time.time() + 5
    os.utime(conf, (later, later))
    assert app.HeyIslandApp.cfg()["phone"]["inbox"] == "~/B"
