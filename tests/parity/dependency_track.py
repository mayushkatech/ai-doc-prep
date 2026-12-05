"""Verify the public error response when the legacy Java reader is unavailable."""

import os
import shutil
import subprocess
import sys

from api_cases import ROOT, native_payload
from fixtures import Case


def ids():
    return {"DOC-177", "PPT-177", "XLS-177", "WPD-177", "MSG-177", "XLSB-178"}


def build(key):
    source = native_payload(key.split("-")[0].lower())
    return Case(key, source, "error", [422, "dependency"], "failed")


def submit_without_java(case, submit):
    path = os.pathsep.join(folder for folder in os.get_exec_path()
                           if folder and not shutil.which("java", path=folder))
    script = """from http.server import HTTPServer
import shutil
from app import Handler
assert shutil.which('java') is None
with HTTPServer(('127.0.0.1', 0), Handler) as server:
    server.timeout = 30
    print(server.server_port, flush=True)
    server.handle_request()
"""
    with subprocess.Popen([sys.executable, "-c", script], cwd=ROOT,
                          env={**os.environ, "PATH": path},
                          stdout=subprocess.PIPE, text=True) as worker:
        try:
            port = int(worker.stdout.readline())
            return submit(f"http://127.0.0.1:{port}/api/document", case)
        finally:
            worker.terminate()
