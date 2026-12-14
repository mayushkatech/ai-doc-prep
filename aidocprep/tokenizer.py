"""Load a verified local vocabulary without invoking tiktoken's download fallback."""

import base64
import hashlib
import os
import tempfile
from functools import lru_cache
from pathlib import Path

# Segmentation patterns and vocabulary checksums from tiktoken 0.14.0,
# tiktoken_ext/openai_public.py. See THIRD_PARTY_NOTICES.md for the MIT notice.
_ENCODINGS = {
    "o200k_base": (
        "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d",
        r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?"
        r"|[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?"
        r"|\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n/]*|\s*[\r\n]+|\s+(?!\S)|\s+",
    ),
    "cl100k_base": (
        "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
        r"'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}++|\p{N}{1,3}+| ?[^\s\p{L}\p{N}]++[\r\n]*+"
        r"|\s++$|\s*[\r\n]|\s+(?!\S)|\s",
    ),
}


def _cache_path(name):
    root = os.environ.get("TIKTOKEN_CACHE_DIR", os.environ.get("DATA_GYM_CACHE_DIR"))
    if root == "":
        raise RuntimeError("Set TIKTOKEN_CACHE_DIR to a local directory to enable offline tokenization.")
    directory = Path(root) if root else Path(tempfile.gettempdir()) / "data-gym-cache"
    url = f"https://openaipublic.blob.core.windows.net/encodings/{name}.tiktoken"
    return directory / hashlib.sha1(url.encode(), usedforsecurity=False).hexdigest()


@lru_cache(maxsize=2)
def _encoding(name, data):
    import tiktoken

    # Parse the exact bytes checked by the caller. Special markers in sources
    # are ordinary text and never carry model instructions.
    ranks = {}
    for line in data.splitlines():
        key, rank = line.split()
        ranks[base64.b64decode(key)] = int(rank)
    return tiktoken.Encoding(name=name, pat_str=_ENCODINGS[name][1],
                             mergeable_ranks=ranks, special_tokens={})


def _setup_hint(name):
    return ('Install the chunks extra if needed with python -m pip install "aidocprep[chunks]", '
            f"then run python -m aidocprep.tokenizer {name}.")


def load_tokenizer(name="o200k_base"):
    """Return a local ordinary-text encoder. Conversion never downloads data."""
    if not isinstance(name, str) or name not in _ENCODINGS:
        raise ValueError(f"Choose a tokenizer from {', '.join(_ENCODINGS)}.")
    try:
        data = _cache_path(name).read_bytes()
    except OSError as exc:
        raise RuntimeError(f"Missing {name} data. {_setup_hint(name)}") from exc
    digest, _ = _ENCODINGS[name]
    if hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError(f"Invalid {name} checksum. Run python -m aidocprep.tokenizer {name} again.")
    try:
        return _encoding(name, data)
    except ImportError as exc:
        raise RuntimeError(f"Missing tokenizer package. {_setup_hint(name)}") from exc


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Download and verify a tokenizer vocabulary for local use.")
    parser.add_argument("name", nargs="?", choices=_ENCODINGS, default="o200k_base")
    args = parser.parse_args()
    try:
        import tiktoken
    except ImportError:
        parser.error(f"Missing tokenizer package. {_setup_hint(args.name)}")
    try:
        _cache_path(args.name)
        tiktoken.get_encoding(args.name)
        load_tokenizer(args.name)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"{args.name} is ready for offline use.")
