"""Rehearse an offline upgrade and rollback from a reviewed local wheel."""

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
BASELINES = {
    "0.3.0": "5d1edc7d32e2db581860aa9f5926ed053680aab331662635163b03491537c390",
    "1.0.0": "77fefb33c871c80eb7be743b41062e3c77198bc5ca3c4fb9762bd503b49af7d8",
    "1.0.1": "405690814c1b0ab835182c756e16b82817d46dee59787ace9eb3ecab338cf942",
}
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
    # Console entry points don't receive -I. Keep inherited checkout paths out of the CLI.
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env["PYTHONNOUSERSITE"] = "1"
    for outcome, (name, _) in cases().items():
        result = run(
            [python.with_name(CLI_BIN), "convert", work / name, "--format", "json", "-o", "-", "--ocr", "off"],
            cwd=work, capture_output=True, env=env,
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
        cwd=work, capture_output=True, env=env,
    )
    assert (result.returncode, result.stdout) == (2, b"") and b"usage:" in result.stderr, result


def inspect_http(work, client_python, baseline_version):
    from app import Handler

    class QuietHandler(Handler):
        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            isolated(
                client_python, work,
                "from importlib.metadata import version; import beta_client; "
                "assert version('aidocprep') == sys.argv[3]; "
                "beta_client.check_server(('127.0.0.1', int(sys.argv[2])))",
                str(server.server_port), baseline_version,
            )
        finally:
            server.shutdown()
            thread.join()
    print(f"Frozen HTTP client on {baseline_version} passed against the candidate, including the old schema URL",
          flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    reviewed = ", ".join(BASELINES)
    parser.add_argument("baseline_wheel", type=Path, help=f"Reviewed aidocprep wheel ({reviewed}).")
    parser.add_argument("candidate_wheel", type=Path, help="Wheel built from this checkout.")
    parser.add_argument("--pillow-wheel", type=Path, help="Local Pillow wheel to exercise the OCR provider.")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without Python optimization to enable the compatibility assertions.")
    baseline, candidate = args.baseline_wheel.resolve(), args.candidate_wheel.resolve()
    pillow = args.pillow_wheel.resolve() if args.pillow_wheel else None
    for wheel in (baseline, candidate, *((pillow,) if pillow else ())):
        if not wheel.is_file() or wheel.suffix != ".whl":
            parser.error(f"Expected a local wheel file at {wheel}")
    for baseline_version, expected in BASELINES.items():
        if baseline.name == f"aidocprep-{baseline_version}-py3-none-any.whl":
            if hashlib.sha256(baseline.read_bytes()).hexdigest() != expected:
                parser.error("Baseline SHA-256 differs from the reviewed wheel.")
            break
    else:
        parser.error(f"Expected a reviewed baseline wheel ({reviewed}).")
    with (CHECKOUT / "pyproject.toml").open("rb") as project:
        candidate_version = tomllib.load(project)["project"]["version"]
    if candidate.name != f"aidocprep-{candidate_version}-py3-none-any.whl":
        parser.error(f"Expected the {candidate_version} wheel for this checkout.")

    print(f"{sys.version.split()[0]} on {sys.platform}", flush=True)
    for wheel in (baseline, candidate):
        print(f"{wheel.name} SHA-256 {hashlib.sha256(wheel.read_bytes()).hexdigest()}", flush=True)

    with tempfile.TemporaryDirectory(prefix="aidocprep-upgrade-") as folder:
        work = Path(folder).resolve()
        python = work / "install" / PYTHON_BIN
        client_python = work / "baseline-client" / PYTHON_BIN
        for executable in (python, client_python):
            venv.create(executable.parent.parent, with_pip=True)
        install(client_python, baseline)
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
            ("baseline", baseline, baseline_version, ""),
            ("upgrade", candidate, candidate_version, "baseline"),
            ("rollback", baseline, baseline_version, "upgrade"),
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
                    "from rehearse_upgrade import inspect_http; inspect_http(Path.cwd(), *sys.argv[2:])",
                    client_python, baseline_version,
                )
    print("Upgrade and downgrade passed in disposable environments.")


if __name__ == "__main__":
    main()
