"""Rehearse an offline beta-to-candidate upgrade and downgrade using local wheels."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import tomllib
import venv
from http.server import ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

from beta_client import cases, check_document, frozen_json
from contracts import check_custom_reader, check_ocr_provider

SUPPORT = Path(__file__).resolve().parent
CHECKOUT = SUPPORT.parents[1]
BETA_VERSION = "0.3.0"
PYTHON_BIN = "Scripts/python.exe" if os.name == "nt" else "bin/python"
CLI_BIN = "aidocprep.exe" if os.name == "nt" else "aidocprep"


def run(command, **options):
    return subprocess.run(command, timeout=90, **options)


def install(python, wheel):
    run([python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "install",
         "--no-index", "--no-deps", "--force-reinstall", wheel], cwd=python.parent, check=True)


def isolated(python, work, code, *args):
    return run(
        [python, "-I", "-c", "import sys; sys.path.append(sys.argv[1]); " + code, SUPPORT, *args],
        cwd=work, check=True,
    )


def inspect_sdk(work, expected_version, current_stage, previous_stage, with_ocr):
    from importlib.metadata import version

    import aidocprep
    import converter
    from aidocprep import ParseError, convert, saved_elements, write_markdown

    assert version("aidocprep") == expected_version
    for module in (aidocprep, converter):
        assert Path(module.__file__).is_relative_to(Path(sys.prefix)), module.__file__
    assert aidocprep.convert is converter.convert
    check_custom_reader()
    if with_ocr:
        check_ocr_provider()

    for outcome, (name, data) in cases().items():
        expected = frozen_json(outcome + ".json")
        if outcome == "failed":
            try:
                convert(name, data, preview=False)
            except ParseError as error:
                assert (error.code, error.fmt) == (expected["code"], expected["format"]), error
            else:
                raise AssertionError("The SDK accepted a damaged ZIP")
            continue
        check_document(convert(name, data, preview=False), expected)
        for stage in filter(None, (current_stage, previous_stage)):
            stream = BytesIO((work / stage / (outcome + ".json")).read_bytes())
            doc = json.load(stream)
            check_document(doc, expected)
            assert list(saved_elements(stream)) == expected["elements"], (stage, outcome)
            markdown = BytesIO()
            write_markdown(stream, {key: value for key, value in doc.items() if key != "elements"}, markdown)
            export = markdown.getvalue().decode()
            for element in doc["elements"]:
                assert element["text"] in export, (stage, outcome, export)
                for source in element.get("source_path", ()):
                    assert source in export, (stage, outcome, source)
    ocr = " and OCR provider" if with_ocr else ""
    print(f"{current_stage}: SDK {expected_version}, CLI outcomes, saved documents{ocr} passed", flush=True)


def save_cli_outputs(python, work, stage):
    results = work / stage
    results.mkdir()
    for outcome, (name, _) in cases().items():
        result = run(
            [python.with_name(CLI_BIN), "convert", work / name, "--format", "json", "-o", "-", "--ocr", "off"],
            cwd=work, capture_output=True,
        )
        expected = {"complete": 0, "partial": 3, "failed": 1}[outcome]
        assert result.returncode == expected, (stage, outcome, result)
        if outcome == "failed":
            assert not result.stdout and b"damaged" in result.stderr, result
            continue
        if outcome == "partial":
            assert b"empty.txt (empty)" in result.stderr, result
        (results / (outcome + ".json")).write_bytes(result.stdout)

    result = run(
        [python.with_name(CLI_BIN), "convert", work / "notes.txt", "--format", "pdf"],
        cwd=work, capture_output=True,
    )
    assert (result.returncode, result.stdout) == (2, b"") and b"usage:" in result.stderr, result


def inspect_http(work, beta_python):
    from app import Handler

    class QuietHandler(Handler):
        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            isolated(
                beta_python, work,
                "from importlib.metadata import version; import beta_client; "
                "assert version('aidocprep') == '0.3.0'; "
                "beta_client.check_server(('127.0.0.1', int(sys.argv[2])))",
                str(server.server_port),
            )
        finally:
            server.shutdown()
            thread.join()
    print("Reviewed beta client passed against the candidate server, including the old schema URL", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("beta_wheel", type=Path, help="Reviewed aidocprep 0.3.0 wheel.")
    parser.add_argument("candidate_wheel", type=Path, help="Wheel built from this checkout.")
    parser.add_argument("--pillow-wheel", type=Path, help="Local Pillow wheel to exercise the OCR provider.")
    args = parser.parse_args()
    beta, candidate = args.beta_wheel.resolve(), args.candidate_wheel.resolve()
    pillow = args.pillow_wheel.resolve() if args.pillow_wheel else None
    for wheel in (beta, candidate, *((pillow,) if pillow else ())):
        if not wheel.is_file() or wheel.suffix != ".whl":
            parser.error(f"Expected a local wheel file at {wheel}")
    if not beta.name.startswith(f"aidocprep-{BETA_VERSION}-"):
        parser.error(f"The baseline must be the reviewed aidocprep {BETA_VERSION} wheel.")
    with (CHECKOUT / "pyproject.toml").open("rb") as project:
        candidate_version = tomllib.load(project)["project"]["version"]
    if candidate.name != f"aidocprep-{candidate_version}-py3-none-any.whl":
        parser.error(f"Expected the {candidate_version} wheel for this checkout.")

    print(f"{sys.version.split()[0]} on {sys.platform}", flush=True)
    for wheel in (beta, candidate):
        print(f"{wheel.name} SHA-256 {hashlib.sha256(wheel.read_bytes()).hexdigest()}", flush=True)

    with tempfile.TemporaryDirectory(prefix="aidocprep-upgrade-") as folder:
        work = Path(folder).resolve()
        python = work / "install" / PYTHON_BIN
        beta_python = work / "beta-client" / PYTHON_BIN
        for executable in (python, beta_python):
            venv.create(executable.parent.parent, with_pip=True)
        install(beta_python, beta)
        if pillow:
            install(python, pillow)
        else:
            print("OCR provider check skipped. Pass --pillow-wheel for the installed OCR probe.", flush=True)

        for name, data in cases().values():
            (work / name).write_bytes(data)
        # The wheel provides the SDK. The HTTP handler and schemas come from this checkout.
        shutil.copyfile(CHECKOUT / "app.py", work / "app.py")
        shutil.copytree(CHECKOUT / "web" / "schemas", work / "web" / "schemas")

        stages = (
            ("beta", beta, BETA_VERSION, ""),
            ("upgrade", candidate, candidate_version, "beta"),
            ("downgrade", beta, BETA_VERSION, "upgrade"),
        )
        for stage, wheel, version, previous in stages:
            install(python, wheel)
            save_cli_outputs(python, work, stage)
            isolated(
                python, work,
                "from pathlib import Path; from rehearse_upgrade import inspect_sdk; "
                "inspect_sdk(Path.cwd(), *sys.argv[2:5], sys.argv[5] == '1')",
                version, stage, previous, "1" if pillow else "0",
            )
            if stage == "upgrade":
                isolated(
                    python, work,
                    "from pathlib import Path; sys.path.insert(0, str(Path.cwd())); "
                    "from rehearse_upgrade import inspect_http; inspect_http(Path.cwd(), sys.argv[2])",
                    beta_python,
                )
    print("Upgrade and downgrade passed in disposable environments.")


if __name__ == "__main__":
    main()
