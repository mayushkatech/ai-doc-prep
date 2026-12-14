"""Offline checks for the public lean image and the local no-HEVC readers target."""

import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from tools import public_image_check as check


def layer(name: str, data: bytes) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as archive:
        item = tarfile.TarInfo(name)
        item.size = len(data)
        archive.addfile(item, io.BytesIO(data))
    return out.getvalue()


def digest(data: bytes) -> str:
    return "sha256:" + sha256(data).hexdigest()


def info() -> dict:
    return {
        "Id": digest(b"image"), "RootFS": {"Layers": [digest(b"layer")]},
        "Os": "linux", "Architecture": "amd64",
        "Config": {"User": "10001:10001", "WorkingDir": "/opt/aidocprep", "Env": ["HOME=/tmp"],
                   "Cmd": ["python", "app.py", "--container"], "ExposedPorts": {"8765/tcp": {}}},
    }


class PublicImageCheck(unittest.TestCase):
    def test_process_and_platform(self):
        image = info()
        check.check_config(image)
        for overrides in ({"User": "0"}, {"Entrypoint": ["sh"]}, {"WorkingDir": "/tmp"},
                          {"Cmd": ["sh"]}, {"Volumes": {"/opt/aidocprep": {}}},
                          {"Env": ["LD_PRELOAD=x"]}, {"ExposedPorts": {"80/tcp": {}}}):
            with self.subTest(config=overrides), self.assertRaises(ValueError):
                check.check_config(image | {"Config": image["Config"] | overrides})
        for overrides in ({"Architecture": "arm64"}, {"Os": "windows"}, {"Id": "mutable"},
                          {"RootFS": {"Layers": []}}):
            with self.subTest(image=overrides), self.assertRaises(ValueError):
                check.check_config(image | overrides)

    def test_codec_and_link_names(self):
        for name in ("lib/libde265.so.0", "tmp/LibHEIF-old.so", "lib/pyheif", "lib/_pillow_heif.so",
                     "site/pillow-heif-1.dist-info", "bin/ffmpeg", "bin/kvazaar", "lib/libavcodec.so",
                     "usr/local/bin/x265", "usr/lib/h.265", "../outside", "tmp/archive.whl"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check.check_path(tarfile.TarInfo(name))
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE):
            link = tarfile.TarInfo("bin/reader")
            link.type = kind
            link.linkname = "../lib/libde265.so.0"
            with self.assertRaisesRegex(ValueError, "codec"):
                check.check_path(link)

    def test_renamed_native_code_and_hidden_payload(self):
        # Split the library name across the scanner's initial read boundary.
        data = b"\x7fELF" + b"x" * 505 + b"libde265.so"
        with self.assertRaisesRegex(ValueError, "Codec symbol"):
            check.inspect_file(io.BytesIO(data), "tmp/file", {}, [], {})
        hidden = layer("tmp/readme", b"description") + layer("tmp/libheif.so", b"encoder")
        with self.assertRaisesRegex(ValueError, "codec"):
            check.scan_layer(io.BufferedReader(io.BytesIO(hidden)), digest(hidden), {}, [], {})

    def test_application_hashes_and_digest_are_checked_with_both_compressions(self):
        name = "opt/aidocprep/aidocprep/parsers/visual.py"
        text = b"# Optional HEIC support uses libheif"
        raw = layer(name, text)
        for data in (gzip.compress(raw), raw):
            def scan(expected, reference):
                stream = io.BufferedReader(io.BytesIO(data))
                return check.scan_layer(stream, reference, expected, [], {})
            expected = {name: sha256(text).hexdigest()}
            with self.assertRaisesRegex(ValueError, "changed app"):
                scan({name: "bad"}, digest(raw))
            with self.assertRaisesRegex(ValueError, "layer digest"):
                scan(expected.copy(), digest(b"other"))
            self.assertEqual(scan(expected, digest(raw)), {"diff_id": digest(raw), "entries": 1})
            self.assertEqual(expected, {})

    def test_unapproved_binary_and_archive_are_fingerprinted(self):
        for data in (b"\x7fELFnew-reader", b"PK\x03\x04payload", b"JM\x01payload", gzip.compress(b"binary")):
            binaries = []
            check.inspect_file(io.BytesIO(data), "unexpected", {}, binaries, {})
            self.assertEqual(binaries, [f"{sha256(data).hexdigest()}  unexpected\n"])

    @patch("tools.public_image_check.subprocess.run")
    def test_lower_layer_is_rejected_even_if_deleted_later(self, save):
        lower = layer("usr/local/lib/libde265.so.0", b"reader")
        upper = layer("usr/local/lib/.wh.libde265.so.0", b"")
        image = info() | {"RootFS": {"Layers": [digest(lower), digest(upper)]}}

        def export(command, **options):
            self.assertEqual(command[-1], image["Id"])
            self.assertTrue(options["check"])
            manifest = json.dumps([{"Layers": ["lower", "upper"]}]).encode()
            with tarfile.open(command[command.index("-o") + 1], mode="w") as bundle:
                for name, payload in [("manifest.json", manifest), ("lower", lower), ("upper", upper)]:
                    item = tarfile.TarInfo(name)
                    item.size = len(payload)
                    bundle.addfile(item, io.BytesIO(payload))

        save.side_effect = export
        with self.assertRaisesRegex(ValueError, "codec.*libde265"):
            check.check_layers(image, is_lean=True)

    @patch("tools.public_image_check.lean.verify")
    @patch("tools.public_image_check.check_layers", return_value=([{"entries": 20}], {}))
    @patch("tools.public_image_check.subprocess.check_output")
    def test_lean_requires_exact_file_check_and_isolated_runtime(self, command, layers, verify):
        image = info()
        for codecs in (["pillow_heif"], []):
            command.side_effect = [json.dumps([image]), json.dumps({"uid": 10001, "gid": 10001, "codecs": codecs})]
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp)
                if codecs:
                    with self.assertRaisesRegex(ValueError, "codec"):
                        check.verify("mutable", output, is_lean=True)
                    self.assertFalse((output / "image.json").exists())
                else:
                    report = check.verify("mutable", output, is_lean=True)
                    self.assertEqual(report["image_id"], image["Id"])
                    self.assertEqual(report, json.loads((output / "image.json").read_bytes()))
            verify.assert_called_with(image["Id"])
            layers.assert_called_with(image, True)
            runtime = command.call_args.args[0]
            for token in (image["Id"], "--network=none", "--read-only", "--pull=never", "--cap-drop=ALL"):
                self.assertIn(token, runtime)
            self.assertNotIn("mutable", runtime)
