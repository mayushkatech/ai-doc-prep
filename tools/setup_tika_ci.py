"""Retry transient download failures in CI using the unmodified, pinned Tika installer."""
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
from pathlib import Path
import runpy
import socket
import sys
import time
from urllib.error import HTTPError, URLError

INSTALLER = Path(__file__).resolve().parents[1] / "setup_tika.py"
BACKOFF = (10, 20, 40)
MAX_WAIT = 120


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
