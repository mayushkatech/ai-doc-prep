# OCR model notices

These assets are installed separately from the AIDocPrep SDK. In the full
Debian image the [Apache License, Version 2.0](https://www.apache.org/licenses/LICENSE-2.0)
is included at `/usr/share/common-licenses/Apache-2.0`.

## English photographic recognition

PaddlePaddle publishes [en_PP-OCRv5_mobile_rec_onnx](https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec_onnx/tree/3fafbc3b5dcf93dd72add9f48368be8a3a2cd33b)
under [Apache-2.0](https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec_onnx/blob/3fafbc3b5dcf93dd72add9f48368be8a3a2cd33b/README.md).
The upstream weights belong to Baidu and the applicable PaddleOCR rights holders.

- `en_PP-OCRv5_rec_mobile.onnx` is a byte-for-byte copy of `inference.onnx`.
- **Modified by AIDocPrep.** The companion `en_PP-OCRv5_rec_mobile.txt` is an
  extract of `inference.yml`. AIDocPrep converts the 436 entries of
  `PostProcess.character_dict` to one character per line in the original
  order, encoded in UTF-8 with LF line endings. RapidOCR adds the blank and space labels.

| File | SHA-256 |
| --- | --- |
| `inference.onnx` | `b5f833dfc5d0eb71da397b4efa06ebeee9b431b690a47d6af40d77d8eabc557f` |
| `inference.yml` | `27e91d0582f40168aa218303c76e184bc78fa7a5d105aad0cfbad8458b441067` |
| `en_PP-OCRv5_rec_mobile.txt` | `e025a66d31f327ba0c232e03f407ae8d105e1e709e7ccb3f408aa778c24e70d6` |

## RapidOCR detection, classification and recognition

The [RapidOCR 3.10.0](https://pypi.org/project/rapidocr/3.10.0/) wheel contains
three PaddleOCR models converted and packaged by the RapidOCR Authors under
Apache-2.0. Copyright in the original weights belongs to Baidu and the applicable
PaddleOCR rights holders. AIDocPrep uses these files unchanged. Keep the wheel's
`rapidocr-3.10.0.dist-info/licenses/MODEL_LICENSES.md` for attribution, model hashes
and conversion details.

## Tesseract language data

The [Tesseract OCR project](https://github.com/tesseract-ocr) provides the
following unmodified language data under Apache-2.0. The revision and SHA-256
pins for each `.traineddata` file are in `setup_ocr.py`.

- [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast/blob/87416418657359cb625c412a48b6e1d6d41c29bd/LICENSE) supplies English.
- [tessdata_best](https://github.com/tesseract-ocr/tessdata_best/blob/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/LICENSE) supplies Arabic, Hindi, Indonesian and Tamil.
