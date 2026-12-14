"""Run the PyPI examples without checkout files in the working directory."""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from importlib.resources import files
from pathlib import Path

import jsonschema

from aidocprep.tokenizer import _cache_path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def example(heading, language):
    section = README.split(f"\n{heading}\n", 1)[1].split("\n#", 1)[0]
    return section.split(f"```{language}\n", 1)[1].split("\n```", 1)[0]


class QuickStartTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def python(self, *args):
        proc = subprocess.run(
            [sys.executable, *args], cwd=self.work, capture_output=True, timeout=60,
            env=dict(os.environ, PYTHONPATH=str(ROOT)),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        return proc.stdout.decode("utf-8").strip()

    def run_commands(self, lines, *flags):
        for command in lines:
            name, *args = shlex.split(command)
            self.assertEqual(name, "python")
            output = self.python(*flags, *args)
        return output

    def test_minimal_sdk_and_cli_without_site_packages(self):
        snippet = example("### Python SDK", "python")
        self.assertEqual(self.python("-S", "-c", snippet), "complete e1 First paragraph.")
        commands = example("### Command line", "sh").splitlines()
        markdown = self.run_commands(commands, "-S")
        self.assertIn("# note.txt", markdown)
        self.assertIn("Delivery is due on Tuesday.", markdown)

    def test_chunks_from_text_with_staged_vocabulary(self):
        install, stage, *commands = example("#### Create retrieval chunks from text", "sh").splitlines()
        self.assertEqual(shlex.split(install), ["python", "-m", "pip", "install", "aidocprep[chunks]"])
        self.assertEqual(stage, "python -m aidocprep.tokenizer o200k_base")
        if not _cache_path("o200k_base").is_file():
            self.skipTest("Run python -m aidocprep.tokenizer to stage the test vocabulary.")
        self.run_commands(commands)
        chunk = json.loads((self.work / "passage.jsonl").read_bytes())
        schema = files("aidocprep") / "schemas" / "aidocprep-chunks-v1.json"
        jsonschema.Draft202012Validator(json.loads(schema.read_bytes())).validate(chunk)
        self.assertEqual(chunk["text"], "Delivery is due on Tuesday.")

    def test_schema_links_and_offline_copies(self):
        for kind in ("document", "chunks"):
            name = f"aidocprep-{kind}-v1.json"
            local = files("aidocprep") / "schemas" / name
            self.assertEqual(local.read_bytes(), (ROOT / "web/schemas" / name).read_bytes())
            links = re.findall(r"\]\(([^)]*" + re.escape(name) + r")\)", README)
            self.assertTrue(links, name)
            for link in links:
                self.assertTrue(link.startswith("https://raw.githubusercontent.com/mayushkatech/ai-doc-prep/"), link)
