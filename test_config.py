import base64
import io
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import render
from test_render import HREF, URL, reply


class ConfigTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.output = self.root / "output"
        tubes = self.root / "zm1082"
        for theme in (tubes, self.root / "assets" / "blue"):
            theme.mkdir(parents=True)
            for key in ("1", "2", "minus", "point"):
                (theme / f"{key}.png").write_bytes(f"{theme.name}:{key}".encode())

        for mock in (
            patch.multiple(render, ROOT=self.root, TUBES=tubes, LAYERS=self.root / "layers",
                           OUTPUT=self.root / "nixie.svg"),
            patch.multiple(sys, argv=["render.py"], stdout=io.StringIO(), stderr=io.StringIO()),
            patch.object(render, "urlopen", side_effect=AssertionError("意外的网络请求")),
        ):
            mock.start()
            self.addCleanup(mock.stop)

    def configure(self, entries):
        (self.root / "config.json").write_text(json.dumps(entries), encoding="utf-8")

    def assert_svg(self, name, reading, theme="zm1082"):
        svg = ET.parse(self.output / f"{name}.svg")
        self.assertEqual(svg.findtext("{*}title"), reading)
        images = [base64.b64decode(node.get(HREF).split(",", 1)[1])
                  for node in svg.findall(".//{*}image")]
        keys = {render.MARKS.get(char, char) for char in reading}
        self.assertCountEqual(images, [f"{theme}:{key}".encode() for key in keys])

    def assert_batch_fails(self):
        with self.assertRaises(SystemExit) as error:
            render.main()
        self.assertNotIn(error.exception.code, (None, 0))

    def test_fixed_reading_uses_each_theme_without_rewriting(self):
        self.configure({
            "custom": {"source": "-1.2", "theme": "blue"},
            "classic": {"source": "-1.2"},
        })
        render.main()
        self.assert_svg("custom", "-1.2", "blue")
        self.assert_svg("classic", "-1.2")
        before = {}
        for path in self.output.glob("*.svg"):
            os.utime(path, (1_000_000_000, 1_000_000_000))
            before[path] = path.stat().st_mtime_ns
        render.main()
        for path, timestamp in before.items():
            self.assertEqual(path.stat().st_mtime_ns, timestamp)

    def test_one_request_for_different_fields(self):
        self.configure({
            "low": {"source": URL, "field": "data.0"},
            "high": {"source": URL, "field": "data.1", "theme": "zm1082"},
        })
        with reply(b'200 OK\r\n\r\n{"data":[1,2]}') as request:
            self.addCleanup(request.return_value.close)
            render.main()
        request.assert_called_once()
        self.assert_svg("low", "1")
        self.assert_svg("high", "2")

    def test_bad_field_does_not_consume_shared_response(self):
        self.configure({
            "bad": {"source": URL, "field": "missing"},
            "good": {"source": URL, "field": "count"},
        })
        for count in ("1", "2"):
            body = json.dumps({"count": count}).encode()
            with reply(b"200 OK\r\n\r\n" + body) as request:
                self.assert_batch_fails()
                request.assert_called_once()
            self.assert_svg("good", count)

    def test_ambiguous_config_does_not_write(self):
        for names in (("a", "a"), ("Score", "score")):
            text = '{"%s":{"source":1},"%s":{"source":2}}' % names
            (self.root / "config.json").write_text(text, encoding="utf-8")
            self.assert_batch_fails()
            self.assertFalse(self.output.exists())

    def test_explicit_cli_ignores_config(self):
        self.configure({"unused": {"source": URL}})
        with patch.object(sys, "argv", ["render.py", "-1.2"]):
            render.main()
        self.assertEqual(ET.parse(render.OUTPUT).findtext("{*}title"), "-1.2")
        self.assertFalse(self.output.exists())

    def test_failure_preserves_old_image_and_continues(self):
        self.output.mkdir()
        old = self.output / "broken.svg"
        old.write_bytes(b"old")
        self.configure({
            "broken": {"source": "1", "theme": "missing"},
            "good": {"source": "2"},
        })
        self.assert_batch_fails()
        self.assertEqual(old.read_bytes(), b"old")
        self.assert_svg("good", "2")

    def test_names_and_themes_cannot_escape_their_directories(self):
        private = self.root / "private"
        private.mkdir()
        (private / "1.png").write_bytes(b"private")
        self.configure({
            "../escaped": {"source": "1"},
            "probe": {"source": "1", "theme": "../private"},
            "good": {"source": "2"},
        })
        opened = []
        original_open = Path.open

        def track_open(path, *args, **kwargs):
            opened.append(path.resolve())
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", track_open):
            self.assert_batch_fails()
        self.assertNotIn(private / "1.png", opened)
        self.assertFalse((self.root / "escaped.svg").exists())
        self.assertEqual(list(self.output.glob("*.svg")), [self.output / "good.svg"])


if __name__ == "__main__":
    unittest.main()
