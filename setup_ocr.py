"""Install pinned Tesseract and photographic OCR data in the local runtime."""
import hashlib
import tempfile
from pathlib import Path
from urllib.request import urlopen

from parsers.runtime import runtime_directory

DIRECTORY = runtime_directory() / "tessdata"
PHOTO_MODEL = DIRECTORY.parent / "photo-ocr" / "en_PP-OCRv5_rec_mobile.onnx"
PHOTO_KEYS = PHOTO_MODEL.with_suffix(".txt")
PHOTO_REVISION = "3fafbc3b5dcf93dd72add9f48368be8a3a2cd33b"
PHOTO_URL = f"https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec_onnx/resolve/{PHOTO_REVISION}"
PHOTO_SHA = "b5f833dfc5d0eb71da397b4efa06ebeee9b431b690a47d6af40d77d8eabc557f"
PHOTO_CONFIG_SHA = "27e91d0582f40168aa218303c76e184bc78fa7a5d105aad0cfbad8458b441067"
PHOTO_KEYS_SHA = "e025a66d31f327ba0c232e03f407ae8d105e1e709e7ccb3f408aa778c24e70d6"
MODELS = {
    "eng": ("fast", "87416418657359cb625c412a48b6e1d6d41c29bd", "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"),
    "tam": ("best", "e12c65a915945e4c28e237a9b52bc4a8f39a0cec", "4b9ce85987f629dd31eaf87443a1646452a43cdf91fcf05e017382ad595dcb9e"),
    "hin": ("best", "e12c65a915945e4c28e237a9b52bc4a8f39a0cec", "bd2e65a2184af08a167b0be2439e91fa5edbc4394399ca2f692b843ae26e78d6"),
    "ara": ("best", "e12c65a915945e4c28e237a9b52bc4a8f39a0cec", "ab9d157d8e38ca00e7e39c7d5363a5239e053f5b0dbdb3167dde9d8124335896"),
    "ind": ("best", "e12c65a915945e4c28e237a9b52bc4a8f39a0cec", "1f6596041ffb4cd5094e5f98764db43cfde04edb8f02b988f90ebc1353ac73b8"),
}


def verified(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def _install(target, url, digest, *, config_digest=None):
    if verified(target, digest):
        return
    with urlopen(url, timeout=120) as response:
        data = response.read()
    if config_digest is not None:
        # The official ONNX file has no embedded vocabulary. Extract the CTC
        # labels in upstream order. RapidOCR supplies blank and space itself.
        if hashlib.sha256(data).hexdigest() != config_digest:
            raise SystemExit("Checksum mismatch for inference.yml")
        import yaml

        labels = yaml.safe_load(data)["PostProcess"]["character_dict"]
        data = ("\n".join(labels) + "\n").encode("utf-8")
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"Checksum mismatch for {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(target)


def install_models():
    for lang, (variant, revision, digest) in MODELS.items():
        target = DIRECTORY / (lang + ".traineddata")
        url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_{variant}/{revision}/{target.name}"
        _install(target, url, digest)
    _install(PHOTO_KEYS, f"{PHOTO_URL}/inference.yml", PHOTO_KEYS_SHA, config_digest=PHOTO_CONFIG_SHA)
    _install(PHOTO_MODEL, f"{PHOTO_URL}/inference.onnx", PHOTO_SHA)


if __name__ == "__main__":
    install_models()
    print("English, Tamil, Hindi, Arabic, Indonesian and photographic OCR models are ready.")
