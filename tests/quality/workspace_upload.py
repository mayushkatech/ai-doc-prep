"""Run python tests/quality/workspace_upload.py with Playwright and local Chrome."""

import io
import json
import os
import sys
import threading
import zipfile
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import app
from aidocprep import __version__


def drop(page, *names):
    page.locator("#drop").evaluate("""(target, names) => {
        const dataTransfer = new DataTransfer();
        for (const name of names) dataTransfer.items.add(new File(["Text for " + name], name));
        target.dispatchEvent(new DragEvent("drop", {dataTransfer, bubbles: true, cancelable: true}));
    }""", names)


def check_selection(page):
    uploads = []
    page.on("request", lambda request: uploads.append(request.url) if request.method == "POST" else None)
    drop(page, "alpha.txt")
    page.locator("#convert").click()
    expect(page.locator(".exports button:enabled")).to_have_count(3)
    page.set_viewport_size(dict(width=320, height=568))
    page.evaluate("window.scrollTo(0, 0)")
    drop(page, "alpha.txt", "beta.txt")
    expect(page.locator("#selectionError")).to_contain_text("2 files")
    expect(page.locator("#selectionError")).to_be_in_viewport(ratio=0.99)
    expect(page.locator("#selectionError")).to_contain_text("aidocprep batch")
    expect(page.locator("#filename")).to_have_text("No file selected")
    expect(page.locator("#convert")).to_be_disabled()
    expect(page.locator(".exports button:disabled")).to_have_count(3)
    expect(page.locator("#status")).to_be_empty()
    expect(page.locator("#results iframe")).to_have_count(0)
    assert len(uploads) == 1
    page.set_viewport_size(dict(width=1280, height=720))

    # Hold the final preview read so the previous upload cannot restore stale results.
    page.evaluate("""() => {
        const read = Blob.prototype.text;
        Blob.prototype.text = async function () {
            Blob.prototype.text = read;
            const text = await read.call(this);
            await new Promise(resolve => window.resumePreview = resolve);
            return text;
        };
    }""")
    drop(page, "second.txt")
    page.locator("#convert").click()
    page.wait_for_function("typeof window.resumePreview === 'function'")
    drop(page, "one.txt", "two.txt", "three.txt")
    page.evaluate("window.resumePreview()")
    expect(page.locator("#selectionError")).to_contain_text("3 files")
    expect(page.locator("#status")).to_be_empty()
    expect(page.locator(".exports button:disabled")).to_have_count(3)
    assert len(uploads) == 2

    drop(page, "beta.txt")
    expect(page.locator("#selectionError")).to_be_empty()
    page.locator("#convert").click()
    expect(page.locator("#download")).to_be_enabled()
    with page.expect_download() as transfer:
        page.locator("#download").click()
    assert json.loads(transfer.value.path().read_bytes())["source"] == "beta.txt"
    print("PASS multi-file rejection, no upload, in-flight replacement and single-file recovery")


def without_image_reader(name, package):
    if name == ".visual":
        raise ModuleNotFoundError(name="PIL")
    return import_module(name, package)


def check_readers(page):
    expect(page.locator("#edition")).to_have_text(f"Lightweight Docker · v{__version__}")
    expect(page.locator("#formats")).to_contain_text("TXT, CSV, TSV, JSON, JSONL, XML, basic DOCX")
    expect(page.locator("#limits")).not_to_contain_text("PDF")
    help_panel = page.locator("#readerHelp")
    page.set_viewport_size(dict(width=390, height=844))
    pdf = b"%PDF-1.7\n"
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("keep.txt", "Kept")
        bundle.writestr("report.pdf", pdf)
    with patch("aidocprep.parsers.registry.import_module", without_image_reader):
        for filename, payload in (("report.pdf", pdf), ("mixed.zip", archive.getvalue())):
            page.locator("#file").set_input_files(dict(name=filename, mimeType="application/octet-stream", buffer=payload))
            expect(help_panel).not_to_have_attribute("open", "")
            page.locator("#convert").click()
            expect(help_panel.locator("pre").first).to_have_text("docker buildx bake -f container/readers.json")
            expect(help_panel.locator("pre").last).to_contain_text("aidocprep:readers-" + __version__)
            expect(help_panel.locator("pre").last).to_be_visible()
            expect(page.locator("#status")).to_be_in_viewport()
            expect(page.locator("#status")).not_to_contain_text("aidocprep[")
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
            if filename == "mixed.zip":
                expect(page.locator("#status")).to_contain_text("Partial extraction")
                expect(page.locator("#status")).to_contain_text("report.pdf")
                expect(page.locator("#download")).to_be_enabled()
            else:
                expect(page.locator("#download")).to_be_disabled()
    with patch.dict(os.environ, AIDOCPREP_EDITION="readers"):
        page.reload()
        expect(page.locator("#edition")).to_contain_text("Local Docker readers")
        expect(page.locator("#formats")).to_contain_text("PDF")
        expect(page.locator("#formats")).not_to_contain_text("HEIC")
        expect(help_panel).to_be_hidden()
    print("PASS lean and local reader lists, PDF and mixed ZIP guidance, narrow screen")


if __name__ == "__main__":
    with app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler) as server, \
            patch.dict(os.environ, AIDOCPREP_EDITION="lean"), sync_playwright() as pw:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            check_selection(page)
            check_readers(page)
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()
            thread.join()
