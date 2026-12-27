import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

# Ensure project root is importable when running tests directly.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Provide lightweight stubs so core logic can be imported without optional deps.
for mod_name in ("requests", "bs4", "rich", "rich.console"):
    if mod_name not in sys.modules:
        sys.modules[mod_name] = types.ModuleType(mod_name)
if "bs4" in sys.modules and not hasattr(sys.modules["bs4"], "BeautifulSoup"):
    class _DummySoup:
        def __init__(self, *a, **k):
            pass
    sys.modules["bs4"].BeautifulSoup = _DummySoup
if "rich.console" in sys.modules and not hasattr(sys.modules["rich.console"], "Console"):
    class _DummyConsole:
        def print(self, *a, **k):
            pass
    sys.modules["rich.console"].Console = _DummyConsole

import config
import core
from downloader import parse_aria2c_progress
from searchers.base import TorrentResult


class ParseProgressTests(unittest.TestCase):
    def test_parse_aria2c_progress_line(self):
        line = "[#a1b2c3  42.3% 512MiB/1.2GiB(12) DL:3.4MiB ETA:3m20s]"
        p = parse_aria2c_progress(line)
        self.assertIsNotNone(p)
        assert p is not None
        self.assertAlmostEqual(p.percent, 42.3)
        self.assertEqual(p.downloaded, "512MiB")
        self.assertEqual(p.total, "1.2GiB")
        self.assertEqual(p.speed, "3.4MiB")
        self.assertEqual(p.eta, "3m20s")
        self.assertEqual(p.peers, "12")
        self.assertEqual(p.status, "downloading")

    def test_parse_aria2c_progress_returns_none_for_noise(self):
        self.assertIsNone(parse_aria2c_progress("Download complete: /tmp/file"))


class ResolveMagnetTests(unittest.TestCase):
    def test_resolve_magnet_returns_existing(self):
        r = TorrentResult("t", "1080p", "1GB", 1, 0, "magnet:?xt=urn:btih:abc", "YTS")
        magnet, choices = core.resolve_magnet(r)
        self.assertEqual(magnet, "magnet:?xt=urn:btih:abc")
        self.assertEqual(choices, [])

    def test_resolve_magnet_fitgirl_multiple_choices(self):
        r = TorrentResult("Game", "Repack", "10GB", 0, 0, "", "FitGirl", detail_url="https://fitgirl.test/x")
        magnets = [("Magnet A", "magnet:?a"), ("Magnet B", "magnet:?b")]
        with mock.patch("core.fitgirl.get_all_magnets", return_value=magnets):
            magnet, choices = core.resolve_magnet(r)
        self.assertIsNone(magnet)
        self.assertEqual(choices, magnets)

    def test_resolve_magnet_1337x_fetches_detail(self):
        r = TorrentResult("Movie", "1080p", "2GB", 10, 1, "", "1337x", detail_url="https://1337x.test/x")
        with mock.patch("core.l337x.get_magnet", return_value="magnet:?xt=urn:btih:def"):
            magnet, choices = core.resolve_magnet(r)
        self.assertEqual(magnet, "magnet:?xt=urn:btih:def")
        self.assertEqual(choices, [])
        self.assertEqual(r.magnet, "magnet:?xt=urn:btih:def")


class DownloadDirTests(unittest.TestCase):
    def test_set_download_dir_persists_and_updates_config(self):
        old = config.DOWNLOAD_DIR
        try:
            with tempfile.TemporaryDirectory() as td:
                target = str(Path(td) / "movies")
                with mock.patch("core.settings.save") as save_mock:
                    result = core.set_download_dir("filme", target)
                self.assertEqual(result, target)
                self.assertEqual(config.DOWNLOAD_DIR, target)
                save_mock.assert_called_once_with("download_dir", target)
                self.assertTrue(Path(target).exists())
        finally:
            config.DOWNLOAD_DIR = old


if __name__ == "__main__":
    unittest.main()
