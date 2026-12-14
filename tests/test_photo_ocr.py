"""Check OCR model provenance and the optional offline English reader."""

import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

import setup_ocr
from aidocprep.parsers import photo_ocr


class PhotoOCRTests(unittest.TestCase):
    def test_reviews_near_the_threshold_use_measured_photo_scores(self):
        output = SimpleNamespace(txts=("Faint", "Clear"), scores=(.599, .60),
                                 boxes=(((1, 1), (50, 1), (50, 20), (1, 20)),
                                        ((1, 28), (50, 28), (50, 46), (1, 46))))
        with patch.object(photo_ocr, "_engine", return_value=lambda *_args, **_kwargs: output):
            faint, clear = photo_ocr.photo_elements(Image.new("RGB", (100, 60), "white"))
        self.assertAlmostEqual(faint["ocr_review"][0]["confidence"], 59.9)
        self.assertAlmostEqual(faint["ocr_confidence"], 59.9)
        self.assertNotIn("ocr_review", clear)

    def test_model_notice_matches_downloads(self):
        notice = Path(__file__).resolve().parents[1] / "licenses" / "models" / "NOTICE.md"
        text = notice.read_text(encoding="utf-8")
        for value in [setup_ocr.PHOTO_REVISION, setup_ocr.PHOTO_SHA, setup_ocr.PHOTO_CONFIG_SHA,
                      setup_ocr.PHOTO_KEYS_SHA, setup_ocr.PHOTO_MODEL.name, setup_ocr.PHOTO_KEYS.name]:
            self.assertIn(value, text)
        for variant, revision, _ in setup_ocr.MODELS.values():
            self.assertIn(f"tessdata_{variant}/blob/{revision}/LICENSE", text)

    def test_dictionary_install_checks_input_and_output_and_reuses_valid_copy(self):
        config = b"PostProcess:\n  character_dict: ['1', 'X', '!']\n"
        keys = b"1\nX\n!\n"
        digest = hashlib.sha256(keys).hexdigest()
        source = hashlib.sha256(config).hexdigest()
        url = f"{setup_ocr.PHOTO_URL}/inference.yml"
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "keys.txt"
            target.write_bytes(b"previous")
            for data, expected, failed in [(config + b"\n", digest, "inference.yml"), (config, "0" * 64, "keys.txt")]:
                with patch("setup_ocr.urlopen", return_value=io.BytesIO(data)), self.assertRaisesRegex(SystemExit, failed):
                    setup_ocr._install(target, url, expected, config_digest=source)
                self.assertEqual(target.read_bytes(), b"previous")
            with patch("setup_ocr.urlopen", return_value=io.BytesIO(config)) as fetch:
                setup_ocr._install(target, url, digest, config_digest=source)
                setup_ocr._install(target, url, digest, config_digest=source)
                fetch.assert_called_once_with(url, timeout=120)
            self.assertEqual(target.read_bytes(), keys)

    def test_unverified_dictionary_disables_optional_reader(self):
        with tempfile.TemporaryDirectory() as directory, patch("rapidocr.RapidOCR") as reader:
            path = Path(directory) / "bad.txt"
            with patch.object(photo_ocr, "PHOTO_KEYS", path):
                self.assertIsNone(photo_ocr._engine.__wrapped__(True))
                path.write_bytes(b"wrong labels")
                self.assertIsNone(photo_ocr._engine.__wrapped__(True))
            reader.assert_not_called()

    @unittest.skipUnless(setup_ocr.PHOTO_MODEL.is_file(), "Run setup_ocr.py to install photo recognition")
    def test_english_photo_recognition_offline(self):
        font = ImageFont.load_default(size=40)
        with patch("rapidocr.utils.download_file.DownloadFile.run", side_effect=AssertionError("network")):
            engine = photo_ocr._engine.__wrapped__(True)
            self.assertIsNotNone(engine)
            for text in ("Invoice 12345", "RECEIPT TOTAL", "Balance 1234.56"):
                image = Image.new("RGB", (round(font.getlength(text)) + 20, 60), "white")
                ImageDraw.Draw(image).text((10, 3), text, font=font, fill="black")
                result = engine(image, use_det=False, use_cls=False, use_rec=True)
                self.assertEqual(result.txts, (text,))
