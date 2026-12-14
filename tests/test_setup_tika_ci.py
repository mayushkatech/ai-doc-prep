"""Exercise CI retry decisions without contacting the download server."""
from http.client import IncompleteRead
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from ssl import SSLCertVerificationError
import tempfile
import unittest
from unittest.mock import call, patch
from urllib.error import HTTPError, URLError

from tools import setup_tika_ci as tika


def http_error(code, retry_after=""):
    return HTTPError("https://example.invalid", code, "test", {"Retry-After": retry_after}, None)


class TikaCiTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("sys.stderr", new_callable=StringIO))
        self.sleep = self.enterContext(patch.object(tika.time, "sleep"))

    def test_transient_failures_stop_on_success(self):
        failures = [http_error(429, "35"), URLError(TimeoutError()), IncompleteRead(b""), {}]
        with patch.object(tika.runpy, "run_path", side_effect=failures) as install:
            tika.main()
        self.assertEqual(self.sleep.call_args_list, [call(35), call(20), call(40)])
        self.assertEqual(install.call_count, 4)

    def test_retry_after_http_date_and_invalid_header(self):
        failures = [http_error(503, "Thu, 01 Jan 1970 00:01:00 GMT"), http_error(502, "bad"), {}]
        with patch.object(tika.time, "time", return_value=15):
            with patch.object(tika.runpy, "run_path", side_effect=failures):
                tika.main()
        self.assertEqual(self.sleep.call_args_list, [call(45), call(20)])

    def test_attempt_limit_propagates_last_error(self):
        with patch.object(tika.runpy, "run_path", side_effect=ConnectionResetError) as install:
            with self.assertRaises(ConnectionResetError):
                tika.main()
        self.assertEqual(install.call_count, 4)
        self.assertEqual(self.sleep.call_count, 3)

    def test_reject_permanent_errors_and_excessive_wait(self):
        for error in (http_error(404), http_error(429, "600"), URLError(SSLCertVerificationError())):
            with self.subTest(error=error), patch.object(tika.runpy, "run_path", side_effect=error):
                with self.assertRaises(type(error)):
                    tika.main()
        self.sleep.assert_not_called()

    def test_persistent_throttling_uses_only_the_pinned_apache_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            jar = Path(tmp) / "tika-app-3.4.0.jar"
            with (
                patch("setup_tika.JAR", jar),
                patch("setup_tika.DIGEST", sha256(b"pinned").hexdigest()),
                patch.object(tika.runpy, "run_path", side_effect=[http_error(429) for _ in range(4)]),
                patch.object(tika, "urlopen", return_value=BytesIO(b"pinned")) as fetch,
            ):
                tika.main()
            fetch.assert_called_once_with("https://downloads.apache.org/tika/3.4.0/tika-app-3.4.0.jar", timeout=120)
            self.assertEqual(jar.read_bytes(), b"pinned")
            self.assertEqual(self.sleep.call_count, 3)

    def test_apache_digest_mismatch_leaves_existing_file_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            jar = Path(tmp) / "tika-app-3.4.0.jar"
            jar.write_bytes(b"existing")
            with patch("setup_tika.JAR", jar), patch.object(tika, "urlopen", return_value=BytesIO(b"corrupt")):
                with self.assertRaisesRegex(SystemExit, "SHA-256"):
                    tika.apache_download()
            self.assertEqual(jar.read_bytes(), b"existing")

    def test_retried_download_still_checks_original_archive_digest(self):
        with tempfile.TemporaryDirectory() as tmp, patch("aidocprep.parsers.runtime.runtime_directory", return_value=Path(tmp)):
            with patch("urllib.request.urlopen", side_effect=[http_error(429), BytesIO(b"changed")]) as fetch:
                with self.assertRaisesRegex(SystemExit, "SHA-256"):
                    tika.main()
            self.assertEqual(fetch.call_count, 2)
            self.sleep.assert_called_once_with(10)
            self.assertEqual(list(Path(tmp).iterdir()), [])
