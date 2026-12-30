import base64
import io
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from hashlib import sha256
from http.client import HTTPResponse
from pathlib import Path
from unittest.mock import Mock, patch

import render

URL = "https://example.invalid/meter"
HREF = "{http://www.w3.org/1999/xlink}href"


def reply(wire):
    sock = Mock()
    sock.makefile.return_value = io.BytesIO(b"HTTP/1.1 " + wire)
    response = HTTPResponse(sock)
    response.begin()
    return patch.object(render, "urlopen", return_value=response)


class ReadingTests(unittest.TestCase):
    def test_number_preserves_sign_and_zeros(self):
        for text in ("42", "+001.50", "-007.50", "0", "-0.00"):
            self.assertEqual(render.number(text), text)
        self.assertEqual(render.number("+1.20e0"), "+1.20")

    def test_exponent_limits(self):
        self.assertEqual(render.number("1e255"), "1" + "0" * 255)
        self.assertEqual(render.number("1e-254"), "0." + "0" * 253 + "1")
        for text in ("1e256", "1e-255", "+1e255", "1e10000", "1e-10000"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                render.number(text)

    def test_nested_decimal(self):
        with reply(b'200 OK\r\n\r\n{"data":[{"count":1.23456789012345678900}]}'):
            self.assertEqual(render.fetch(URL, "data.0.count"), "1.23456789012345678900")

    def test_complete_responses(self):
        for wire in (
            b"200 OK\r\nContent-Length: 2\r\n\r\n42",
            b"200 OK\r\n\r\n42",
            b"200 OK\r\nTransfer-Encoding: chunked\r\n\r\n1\r\n4\r\n1\r\n2\r\n0\r\n\r\n",
        ):
            with self.subTest(wire=wire), reply(wire):
                self.assertEqual(render.fetch(URL, None), "42")

    def test_response_limit(self):
        with patch.object(render, "MAX_RESPONSE", 2), reply(b"200 OK\r\n\r\n123"):
            with self.assertRaises(ValueError):
                render.fetch(URL, None)


class RenderFixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.output = root / render.OUTPUT.name
        tubes, layers = root / "zm1082", root / "layers"
        tubes.mkdir()
        layers.mkdir()
        # 使用独立测试素材。
        index = {}
        for key in [*"0123456789", "point", "plus", "minus"]:
            whole, face = f"full:{key}".encode(), f"face:{key}".encode()
            (tubes / f"{key}.png").write_bytes(whole)
            (layers / f"{key}.png").write_bytes(face)
            index[key] = sha256(whole + face).hexdigest()
        (layers / "index.json").write_text(json.dumps(index), encoding="utf-8")
        paths = patch.multiple(render, TUBES=tubes, LAYERS=layers, OUTPUT=self.output)
        paths.start()
        self.addCleanup(paths.stop)


class SvgTests(RenderFixture):
    def displayed(self, text):
        svg = ET.fromstring(render.render(text))
        blobs = {
            "#" + node.get("id"): base64.b64decode(node.get(HREF).split(",", 1)[1])
            for node in svg.findall(".//{*}image")
        }
        return [blobs[u.get(HREF)] for u in svg.findall("{*}use")]

    def test_replacing_whole_digit_works_in_every_position(self):
        (render.TUBES / "8.png").write_bytes(b"edit:8")
        self.assertEqual(self.displayed("18"), [b"full:1", b"edit:8"])
        self.assertEqual(self.displayed("81"), [b"edit:8", b"full:1"])
        self.assertEqual(self.displayed("888"), [b"edit:8"] * 3)
        self.assertEqual(self.displayed("812"), [b"edit:8", b"full:1", b"full:1", b"face:2"])

    def test_missing_or_stale_cache_uses_whole_images(self):
        with patch.object(render, "LAYERS", render.LAYERS / "absent"):
            self.assertEqual(self.displayed("18"), [b"full:1", b"full:8"])
        (render.LAYERS / "8.png").write_bytes(b"stale")
        self.assertEqual(self.displayed("18"), [b"full:1", b"full:8"])

    def test_missing_source_cannot_be_hidden_by_cached_digit(self):
        with patch.object(render, "TUBES", self.output.parent):
            (render.TUBES / "1.png").write_bytes(b"full:1")
            with self.assertRaises(FileNotFoundError):
                render.render("18")

    def test_embeds_one_whole_tube_and_reuses_faces(self):
        svg = ET.fromstring(render.render("+11.0"))
        self.assertEqual(svg.get("viewBox"), "0 0 260 130")
        images = svg.findall(".//{*}image")
        self.assertCountEqual([i.get("id") for i in images], ["tube-plus", "tube-1", "tube-point", "tube-0"])
        for image in images:
            key = image.get("id").removeprefix("tube-")
            folder = render.TUBES if key == "plus" else render.LAYERS
            header, data = image.get(HREF).split(",", 1)
            self.assertEqual(header, "data:image/png;base64")
            png = base64.b64decode(data, validate=True)
            self.assertEqual(png, (folder / f"{key}.png").read_bytes())
        uses = [(int(u.get("x")), u.get(HREF)) for u in svg.findall("{*}use")]
        self.assertEqual(uses, [
            (0, "#tube-plus"),
            (52, "#tube-plus"), (52, "#tube-1"),
            (104, "#tube-plus"), (104, "#tube-1"),
            (156, "#tube-plus"), (156, "#tube-point"),
            (208, "#tube-plus"), (208, "#tube-0"),
        ])

    def test_repeated_digit_needs_no_overlay(self):
        svg = ET.fromstring(render.render("88888888"))
        self.assertEqual(len(svg.findall(".//{*}image")), 1)
        self.assertEqual(len(svg.findall("{*}use")), 8)


class CliTests(RenderFixture):
    def run_cli(self, *args):
        with (
            patch.object(sys, "argv", ["render.py", *args]),
            patch.object(sys, "stdout", io.StringIO()),
        ):
            render.main()

    def test_negative_scientific_number(self):
        self.run_cli("-1e3")
        self.assertEqual(ET.parse(self.output).findtext("{*}title"), "-1000")

    def test_changed_reading_with_same_size_is_written(self):
        self.run_cli("123")
        before = self.output.stat().st_size
        self.run_cli("132")
        self.assertEqual(self.output.stat().st_size, before)
        self.assertEqual(ET.parse(self.output).findtext("{*}title"), "132")

    def test_failed_reading_preserves_output(self):
        for wire, fields in (
            (b'200 OK\r\n\r\n{"data":[]}', ("data.0.count",)),
            (b"200 OK\r\n\r\nnot-json", ()),
            (b"200 OK\r\n\r\nfalse", ()),
            (b"200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\n42", ()),
            (b"206 Partial Content\r\nContent-Length: 2\r\n\r\n42", ()),
            (b"200 OK\r\nContent-Length: 5\r\n\r\n42", ()),
        ):
            with self.subTest(wire=wire), reply(wire), patch.object(sys, "stderr", io.StringIO()):
                self.output.write_bytes(b"old")
                with self.assertRaises(SystemExit) as error:
                    self.run_cli(URL, *fields)
                self.assertEqual(error.exception.code, 1)
                self.assertEqual(self.output.read_bytes(), b"old")

    def test_unchanged_output_not_rewritten(self):
        self.run_cli("42")
        os.utime(self.output, (1_000_000_000, 1_000_000_000))
        before = self.output.stat().st_mtime_ns
        with reply(b"200 OK\r\n\r\n42"):
            self.run_cli(URL)
        self.assertEqual(self.output.stat().st_mtime_ns, before)


if __name__ == "__main__":
    unittest.main()
