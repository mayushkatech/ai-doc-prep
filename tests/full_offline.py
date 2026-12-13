"""Test a full Linux image with only its loopback interface and read-only fixtures."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

RUN = """
import socket
import subprocess
import sys
import time

with subprocess.Popen([sys.executable, 'app.py', '--container']) as server:
    try:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Workspace failed to start")
            try:
                with socket.create_connection(('127.0.0.1', 8765), timeout=1):
                    break
            except OSError:
                time.sleep(.1)
        for options in [[], ['--anonymous']]:
            subprocess.run([sys.executable, 'tests/verify_corpus.py', *options], check=True)
    finally:
        server.terminate()
"""


def run(image):
    subprocess.run([sys.executable, "tests/fetch_corpus.py", "--check"], cwd=ROOT, check=True)
    command = ["docker", "run", "--rm", "--read-only", "--network=none", "--tmpfs", "/tmp"]
    for path in ("tests/verify_corpus.py", "tests/fetch_corpus.py", "tests/parity/source_facts.py",
                 "tests/corpus_sources.json", "tests/fixtures", ".runtime/corpus/files"):
        command.extend(["-v", f"{ROOT / path}:/opt/aidocprep/{path}:ro"])
    subprocess.run([*command, image, "python", "-c", RUN], check=True)


if __name__ == "__main__":
    run(sys.argv[1])
