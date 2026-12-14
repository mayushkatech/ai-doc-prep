"""Offline checks for the Office JAR and the Maven input inventory."""
import hashlib
from io import BytesIO
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import call, patch
from urllib.error import HTTPError

from container.tika import build
from setup_tika import DIGEST


class OfficeBuildTests(unittest.TestCase):
    def test_throttled_central_uses_the_same_pins_for_all_maven_downloads(self):
        name, url, _ = build.artifact(build.COMPONENTS[0])
        mirror = url.replace(build.CENTRAL, build.MIRROR)
        throttled = HTTPError(url, 429, "busy", {}, None)
        pin = hashlib.sha256(b"verified").hexdigest()
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(build, "_central_limited", Event()),
            patch.object(build, "urlopen", side_effect=[
                throttled, BytesIO(b"verified"), BytesIO(b"changed"), BytesIO(b"verified")
            ]) as request,
        ):
            cache = Path(temp)
            self.assertEqual(build.download(name, url, pin, cache, False).read_bytes(), b"verified")
            with self.assertRaisesRegex(ValueError, "Invalid download"):
                build.download("other.jar", build.CENTRAL + "other.jar", pin, cache, False)
            self.assertFalse((cache / "other.jar").exists())
            notice = build.LOCK["icu_notice"]["url"]
            build.download("license.txt", notice, pin, cache, False)
            self.assertEqual(request.call_args_list, [
                call(url, timeout=90), call(mirror, timeout=90),
                call(build.MIRROR + "other.jar", timeout=90), call(notice, timeout=90),
            ])

    def test_transient_retries_have_a_limit_and_permanent_errors_stop(self):
        def http_error(code, wait=""):
            return HTTPError("https://example.invalid", code, "failed", {"Retry-After": wait}, None)

        with patch.object(build, "sleep") as delay, patch.object(build, "urlopen") as fetch:
            fetch.side_effect = [http_error(503, "12"), TimeoutError(), BytesIO(b"ok")]
            self.assertEqual(build._retrieve("https://example.invalid"), b"ok")
            self.assertEqual(delay.call_args_list, [call(12), call(4)])
            for error in (http_error(404), http_error(503, "300")):
                delay.reset_mock()
                fetch.side_effect = error
                with self.assertRaises(HTTPError):
                    build._retrieve("https://example.invalid")
                delay.assert_not_called()
            fetch.side_effect = ConnectionResetError()
            with self.assertRaises(ConnectionResetError):
                build._retrieve("https://example.invalid")
            self.assertEqual(delay.call_count, 3)

    def test_inventory_covers_approved_components_and_sources(self):
        self.assertEqual(build.APP["sha256"], DIGEST)
        self.assertRegex(build.LOCK["output_sha256"], r"^[0-9a-f]{64}$")
        coordinates = [item["coordinate"] for item in build.COMPONENTS]
        self.assertEqual(coordinates, sorted(set(coordinates)))
        artifacts = {coord.split(":")[1] for coord in coordinates}
        self.assertTrue({"tika-parser-microsoft-module", "tika-parser-miscoffice-module",
                         "poi", "poi-scratchpad", "poi-ooxml-full"} <= artifacts)
        self.assertFalse({"junrar", "jhighlight", "juniversalchardet",
                          "tika-parser-pkg-module", "tika-parser-code-module"} & artifacts)
        for item in build.COMPONENTS:
            with self.subTest(component=item["coordinate"]):
                self.assertIn(item["license"], {"Apache-2.0", "MIT", "BSD-3-Clause",
                                                "BSD-3-Clause-No-Nuclear-Warranty"})
                self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
                if item["sources_sha256"] is None:
                    self.assertEqual(item["coordinate"], "com.adobe.xmp:xmpcore:6.1.11")
                    self.assertEqual(item["license"], "BSD-3-Clause")
                else:
                    self.assertRegex(item["sources_sha256"], r"^[0-9a-f]{64}$")

    def test_service_filter_leaves_only_available_providers_and_marks_changes(self):
        original = b"# Apache header\na.Office\nb.Archive\nc.Text # comment\n"
        kept = {"a/Office.class", "c/Text.class"}
        filtered = build.service(original, kept)
        self.assertTrue(filtered.startswith(b"# AIDocPrep"))
        self.assertTrue(filtered.endswith(b"# Apache header\na.Office\nc.Text # comment\n"))
        self.assertEqual(build.service(filtered, kept), filtered)
        self.assertIsNone(build.service(original, set()))
        self.assertEqual(build.service(original, kept | {"b/Archive.class"}), original)

    def test_offline_cache_and_unverified_inputs_fail_before_network_or_replacement(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(build, "urlopen") as network:
            cache = Path(temp)
            source = cache / build.artifact(build.APP)[0]
            target = cache / "office.jar"
            with self.assertRaises(FileNotFoundError):
                build.fetch(build.APP, cache, False, offline=True)
            source.write_bytes(b"wrong input")
            target.write_bytes(b"existing output")
            with self.assertRaisesRegex(ValueError, "Invalid cached artifact"):
                build.fetch(build.APP, cache, False, offline=True)
            with self.assertRaisesRegex(ValueError, "application digest"):
                build.build(source, target, cache)
            with self.assertRaisesRegex(ValueError, "Office JAR digest"):
                build.verify(source)
            network.assert_not_called()
            self.assertEqual(target.read_bytes(), b"existing output")
