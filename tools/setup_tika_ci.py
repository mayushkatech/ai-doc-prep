"""Retry transient download failures in CI using the unmodified, pinned Tika installer."""
from email.utils import parsedate_to_datetime
import hashlib
from http.client import IncompleteRead
from pathlib import Path
import runpy
import socket
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

INSTALLER = Path(__file__).resolve().parents[1] / "setup_tika.py"
BACKOFF = (10, 20, 40)
MAX_WAIT = 120


def apache_download() -> None:
    """Use the official Apache distribution after persistent Maven throttling."""
    from setup_tika import DIGEST, JAR

    print("Maven Central rate limited the download. Checking Apache's release.", file=sys.stderr)
    with urlopen(f"https://downloads.apache.org/tika/3.4.0/{JAR.name}", timeout=120) as response:
        data = response.read(64 * 1024**2)
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise SystemExit("Apache Tika distribution failed the pinned SHA-256 check.")
    JAR.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=JAR.parent) as directory:
        temp = Path(directory) / JAR.name
        temp.write_bytes(data)
        temp.replace(JAR)


def retry_after(value: str) -> float:
    """Retry-After can be a delay in seconds or an HTTP date."""
    value = value.strip()
    if value.isascii() and value.isdecimal():
        return float(value)
    if value:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is not None:
                return max(0, date.timestamp() - time.time())
        except (ValueError, OverflowError, OSError):
            pass
    return 0


def main() -> None:
    for attempt in range(len(BACKOFF) + 1):
        try:
            runpy.run_path(str(INSTALLER), run_name="__main__")
            return
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if attempt == len(BACKOFF):
                if isinstance(error, HTTPError) and error.code == 429:
                    error.close()
                    apache_download()
                    return
                raise
            wait = BACKOFF[attempt]
            if isinstance(error, HTTPError):
                if error.code not in (408, 429, 500, 502, 503, 504):
                    raise
                wait = max(wait, retry_after((error.headers or {}).get("Retry-After", "")))
                if wait > MAX_WAIT:
                    # Fail rather than retrying before the server permits it.
                    raise
                error.close()
            elif isinstance(error, URLError):
                reason = error.reason
                if not (isinstance(reason, (TimeoutError, ConnectionError))
                        or isinstance(reason, socket.gaierror) and reason.errno == socket.EAI_AGAIN):
                    raise
            cause = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
            print(f"Tika download failed ({cause}). Retrying in {wait:.0f}s.", file=sys.stderr, flush=True)
        time.sleep(wait)


if __name__ == "__main__":
    main()
