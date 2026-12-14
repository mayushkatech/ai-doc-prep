"""Set AIDOCPREP_TEST_INSTALL=1 after python -m build to exercise fresh installs."""

import os
import subprocess
import tempfile
import textwrap
import tomllib
import unittest
import venv
import zipfile
from pathlib import Path
from unittest.mock import patch

import aidocprep
import converter
from aidocprep.parsers.runtime import runtime_directory
from setup_tika import JAR

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
DIST = Path(os.environ.get("AIDOCPREP_TEST_DIST", ROOT / "dist"))
NAME = f"aidocprep-{PROJECT['version']}"
WHEEL = DIST / f"{NAME}-py3-none-any.whl"
SDIST = DIST / f"{NAME}.tar.gz"


class SDKTests(unittest.TestCase):
    def test_existing_converter_api(self):
        self.assertEqual(aidocprep.__version__, PROJECT["version"])
        for name in ("Converter", "ParseError", "ParserSpec", "convert", "create_converter",
                     "document_html", "saved_elements", "write_document"):
            self.assertIs(getattr(aidocprep, name), getattr(converter, name))

    def test_checkout_runtime_and_override(self):
        with patch("aidocprep.parsers.runtime.os", environ={}) as runtime_os:
            self.assertEqual(runtime_directory(), ROOT / ".runtime")
            runtime_os.environ["AIDOCPREP_RUNTIME"] = "other runtime"
            self.assertEqual(runtime_directory(), Path("other runtime").resolve())

    def test_profiles_match_checkout_dependencies(self):
        full = (ROOT / "requirements.txt").read_text().splitlines()
        pdf = (ROOT / "requirements-pdf.txt").read_text().splitlines()
        self.assertEqual(pdf[0], "-c requirements.txt")
        pins = {requirement.split("==")[0]: requirement for requirement in full}
        self.assertEqual(PROJECT["dependencies"], [])
        extras = PROJECT["optional-dependencies"]
        self.assertEqual(extras["chunks"], ["tiktoken==0.14.0"])
        self.assertCountEqual(extras["full"], full)
        self.assertCountEqual(extras["pdf"], [pins[name] for name in pdf[1:]])


@unittest.skipUnless(os.environ.get("AIDOCPREP_TEST_INSTALL") == "1",
                     "Set AIDOCPREP_TEST_INSTALL=1 to install distributions from dist/")
class PackageInstallTests(unittest.TestCase):
    def test_wheel_sources_and_notices(self):
        sources = ["converter.py", "setup_ocr.py", "setup_tika.py"]
        for pattern in ("aidocprep/*.py", "aidocprep/parsers/*.py", "aidocprep/parsers/*.java",
                        "aidocprep/schemas/aidocprep-*-v1.json"):
            sources.extend(p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern))
        with zipfile.ZipFile(WHEEL) as archive:
            for name in sources:
                self.assertEqual(archive.read(name), (ROOT / name).read_bytes(), name)
            for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
                packaged = archive.read(f"{NAME}.dist-info/licenses/{name}")
                self.assertEqual(packaged, (ROOT / name).read_bytes(), name)

    def invoke(self, *args, data=b"", runtime=None):
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env.pop("AIDOCPREP_RUNTIME", None)
        if runtime is not None:
            env["AIDOCPREP_RUNTIME"] = str(runtime)
        result = subprocess.run(
            [self.python, "-I", *args], cwd=self.work, env=env,
            input=data, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        self.assertEqual(result.returncode, 0, result.stdout.decode("utf-8", "replace"))

    def install(self, archive, extra=""):
        self.assertTrue(archive.is_file(), f"Run python -m build first. Missing {archive.name}")
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        env = self.work / "venv"
        venv.create(env, with_pip=True)
        self.python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        self.invoke("-m", "pip", "install", "--disable-pip-version-check", "--no-input", f"{archive}{extra}")
        self.invoke("-m", "pip", "check")

    def check_txt(self):
        self.invoke("-c", textwrap.dedent("""
            import csv, io, sys
            from email.message import EmailMessage
            from pathlib import Path
            before = set(sys.modules)
            import aidocprep, converter
            assert Path(aidocprep.__file__).is_relative_to(sys.prefix)
            assert aidocprep.create_converter is converter.create_converter
            reader = aidocprep.create_converter("txt")
            csv.field_size_limit(500)
            note = reader.convert("notes.txt", b"Hi, team.\\n\\nThanks, Alex.")
            assert [e["text"] for e in note["elements"]] == ["Hi, team.", "Thanks, Alex."]
            assert csv.field_size_limit() == 500
            doc = reader.convert("note.txt", b"hello")
            assert doc["status"] == "complete" and doc["elements"][0]["text"] == "hello"
            out = io.BytesIO()
            reader.write_document("note.txt", b"hello", out)
            assert list(aidocprep.saved_elements(out)) == doc["elements"]
            rows = aidocprep.convert("rows.csv", b"<_order>,message\\nA100,<b>paid</b>")
            assert rows["elements"][0]["rows"] == [["<_order>", "message"], ["A100", "<b>paid</b>"]]
            records = aidocprep.convert("events.jsonl", b'<_error>busy</_error>\\n{"ok":42}\\n<_error>busy</_error>')
            assert records["status"] == "partial"
            assert [(e["line"], e["text"]) for e in records["elements"]] == [(2, '{"ok":42}')]
            for plain in (True, False):
                mail = EmailMessage()
                mail["Subject"] = "Report"
                if plain:
                    mail.set_content("Summary")
                    mail.add_alternative("<p>Summary</p>", subtype="html")
                else:
                    mail.set_content("<p>Summary</p>", subtype="html")
                mail.add_attachment("Note", filename="note.txt")
                mail.add_attachment("ID,Qty\\n001,3", subtype="csv", filename="items.csv")
                result = aidocprep.convert("report.eml", mail.as_bytes())
                assert result["status"] == ("complete" if plain else "partial")
                assert "aidocprep[full]" in result["warnings"][0]
                body = result["elements"][1:-2]
                assert [e["text"] for e in body] == (["Summary"] if plain else [])
                note, table = result["elements"][-2:]
                assert (note["source_path"], note["text"]) == (["note.txt"], "Note")
                assert (table["source_path"], table["rows"][1]) == (["items.csv"], ["001", "3"])
            loaded = {m.partition(".")[0] for m in set(sys.modules) - before}
            assert loaded - sys.stdlib_module_names == {"aidocprep", "converter"}
            import setup_ocr, setup_tika
            runtime = Path.home() / ".aidocprep" / "runtime"
            assert setup_tika.JAR.parent == runtime
            assert setup_ocr.DIRECTORY == runtime / "tessdata"
            assert setup_ocr.PHOTO_MODEL.parent == runtime / "photo-ocr"
        """))
        # Unlike -I, a normal script puts the application directory first.
        # A real converter.py script would recursively import itself with 1.0.1.
        src = textwrap.dedent("""
            from importlib.resources import files
            from pathlib import Path
            import json, sys
            import aidocprep
            assert Path(aidocprep.__file__).is_relative_to(sys.prefix)
            doc = aidocprep.convert("note.txt", b"hello", preview=False)
            assert doc["status"] == "complete" and doc["elements"][0]["text"] == "hello"
            for kind in ("document", "chunks"):
                path = files("aidocprep") / "schemas" / f"aidocprep-{kind}-v1.json"
                assert json.loads(path.read_bytes())["type"] == "object"
            assert not {"converter", "parsers"} & sys.modules.keys()
        """)
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONSAFEPATH", None)
        env["PYTHONNOUSERSITE"] = "1"
        for script in ("converter.py", "main.py"):
            with self.subTest(application=script):
                project = self.work / Path(script).stem
                project.mkdir()
                if script == "main.py":
                    (project / "parsers").mkdir()
                    (project / "parsers/__init__.py").write_text("raise AssertionError('local parsers imported')")
                (project / script).write_text(src, encoding="utf8")
                subprocess.run([self.python, script], env=env, cwd=project, check=True, timeout=30)
                (project / "note.txt").write_bytes(b"hello")
                output = subprocess.check_output([self.python, "-m", "aidocprep", "convert", "note.txt",
                                                  "--format", "md"], env=env, cwd=project, timeout=30)
                self.assertIn(b"hello", output)

    def test_wheel_txt(self):
        self.install(WHEEL)
        self.check_txt()
        self.assertEqual(self.console("--version").decode().strip(), f"aidocprep {PROJECT['version']}")
        source = self.work / "sample note.txt"
        source.write_bytes(b"hello")
        self.assertIn(b"hello", self.console("convert", source, "--format", "md"))

    def test_source_distribution(self):
        self.install(SDIST)
        self.check_txt()

    def test_wheel_pdf_without_ocr(self):
        from test_formats import pdf_bytes

        self.install(WHEEL, "[pdf]")
        native = pdf_bytes(lambda c: c.drawString(20, 350, "native"))
        self.invoke("-c", textwrap.dedent("""
            import sys
            from importlib.util import find_spec
            from aidocprep import create_converter
            reader = create_converter("pdf", ocr="off")
            doc = reader.convert("note.pdf", sys.stdin.buffer.read())
            assert doc["status"] == "complete" and doc["elements"][0]["text"] == "native"
            assert "aidocprep.parsers.pdf_ocr" not in sys.modules
            assert all(find_spec(m) is None for m in ("zxingcpp", "rapidocr", "onnxruntime", "openpyxl"))
        """), data=native)

    def console(self, *args):
        executable = self.python.with_name("aidocprep.exe" if os.name == "nt" else "aidocprep")
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        proc = subprocess.run([executable, *args], cwd=self.work, env=env, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        return proc.stdout

    def test_wheel_full_docx_and_java(self):
        self.assertTrue(JAR.is_file(), "Run python -m setup_tika before the full install test.")
        self.install(WHEEL, "[full]")
        data = self.console("convert", ROOT / "web/samples/payment-terms.docx", "--format", "md")
        self.assertIn(b"30 days", data)
        self.assertIn(b"15 days", data)
        self.assertIn(b"Approved", data)
        self.invoke("-c", textwrap.dedent("""
            import sys
            from aidocprep import convert
            doc = convert("terms.docx", sys.stdin.buffer.read())
            assert doc["status"] == "complete"
            assert doc["elements"][0]["text"] == "Payment due in 30 days 15 days."
        """), data=(ROOT / "web/samples/payment-terms.docx").read_bytes())
        legacy = (ROOT / "tests/fixtures/tika/testWORD.doc").read_bytes()
        self.invoke("-c", textwrap.dedent("""
            import sys
            from aidocprep import ParseError, convert
            try:
                convert("old.doc", sys.stdin.buffer.read())
            except ParseError as exc:
                assert exc.code == "dependency" and "python -m setup_tika" in str(exc), exc
            else:
                raise AssertionError("Missing Tika JAR should be reported")
        """), data=legacy, runtime=self.work / "missing")
        self.invoke("-c", textwrap.dedent("""
            import os, sys
            from pathlib import Path
            from aidocprep import convert
            from aidocprep.parsers.ocr_language import MODEL_DIR
            from aidocprep.parsers.photo_ocr import PHOTO_MODEL
            runtime = Path(os.environ["AIDOCPREP_RUNTIME"])
            assert MODEL_DIR == runtime / "tessdata"
            assert PHOTO_MODEL.parent == runtime / "photo-ocr"
            doc = convert("old.doc", sys.stdin.buffer.read())
            assert doc["parser"] == "apache-tika" and doc["status"] == "complete"
            # Section ownership comes from the packaged WordStories.java helper.
            header = doc["elements"][0]
            assert header["part"] == "header" and header["section"] == 1
        """), data=legacy, runtime=JAR.parent)
