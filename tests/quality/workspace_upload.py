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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import app
from aidocprep import __version__, write_document


def drop(page, *names):
    page.locator("#drop").evaluate("""(target, names) => {
        const dataTransfer = new DataTransfer();
        for (const name of names) dataTransfer.items.add(new File(["Text for " + name], name));
        target.dispatchEvent(new DragEvent("drop", {dataTransfer, bubbles: true, cancelable: true}));
    }""", names)


def pause_next_read(page):
    page.evaluate("""() => {
        window.resumeRead = null;
        const read = Blob.prototype.text;
        Blob.prototype.text = async function () {
            Blob.prototype.text = read;
            const text = await read.call(this);
            await new Promise(resolve => window.resumeRead = resolve);
            return text;
        };
    }""")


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
    pause_next_read(page)
    drop(page, "second.txt")
    page.locator("#convert").click()
    page.wait_for_function("typeof window.resumeRead === 'function'")
    drop(page, "one.txt", "two.txt", "three.txt")
    page.evaluate("window.resumeRead()")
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


def check_keyboard(page):
    title = page.locator("#outputTitle")
    status = page.locator("#status[role=status]")
    outcomes = (
        ("note.txt", b"Hello", "Complete"),
        ("broken.csv", b'id,x\n1,"unfinished', "Partial extraction"),
        ("empty.txt", b"", "The file is empty."),
    )
    for width, height in ((320, 568), (390, 844), (1280, 720)):
        page.set_viewport_size(dict(width=width, height=height))
        for name, payload, message in outcomes:
            picker = page.locator("#file")
            picker.focus()
            expect(page.locator("#drop")).to_have_css("outline-style", "solid")
            picker.set_input_files(dict(name=name, mimeType="application/octet-stream", buffer=payload))
            page.keyboard.press("Tab")
            expect(page.locator("#convert")).to_be_focused()
            page.keyboard.press("Enter")
            expect(status).to_contain_text(message)
            expect(status).to_be_in_viewport(ratio=0.99)
            expect(title).to_be_focused()
            expect(title).to_be_in_viewport(ratio=0.99)
            if payload:
                page.keyboard.press("Tab")
                expect(page.locator("#download")).to_be_focused()
            else:
                expect(page.locator(".exports button:disabled")).to_have_count(3)
    print("PASS keyboard submission, focus and complete, partial and failed results at three sizes")


def check_accessible_recovery(page):
    """Check Chrome's accessibility tree. Human speech review is a separate check."""
    session = page.context.new_cdp_session(page)
    session.send("Accessibility.enable")
    picker = page.locator("#file")
    status = page.locator("#status[role=status]")
    expect(picker).to_have_accessible_name("Choose a document or drop one file here")
    download = page.get_by_role("button", name="Download AI-ready JSON")
    for name, data, text in (
        ("broken.json", b'{\n"private":\n}', "Invalid JSON at line 3, column 1."),
        ("partial.jsonl", b'{"id":1}\nbroken\n{"id":3}', "Skipped invalid JSON on source line 2."),
        ("fixed.json", b'{"id":1}', "Complete"),
    ):
        picker.focus()
        picker.set_input_files(dict(name=name, mimeType="application/octet-stream", buffer=data))
        page.keyboard.press("Tab")
        expect(page.get_by_role("button", name="Convert document")).to_be_focused()
        page.keyboard.press("Enter")
        expect(status).to_contain_text(text)
        expect(status).not_to_contain_text("private")
        expect(page.get_by_role("heading", name="Conversion output")).to_be_focused()
        tree = session.send("Accessibility.getFullAXTree")["nodes"]
        region, = (node for node in tree if node["role"]["value"] == "status" and node["childIds"])
        props = {p["name"]: p["value"].get("value") for p in region["properties"]}
        assert props["live"] == "polite" and props["atomic"] is True
        assert any(text in node.get("name", {}).get("value", "") for node in tree
                   if node.get("parentId") == region["nodeId"])
        if name == "broken.json":
            expect(download).to_be_disabled()
            continue
        page.keyboard.press("Tab")
        expect(download).to_be_focused()
        with page.expect_download() as pending:
            page.keyboard.press("Enter")
        doc = json.loads(pending.value.path().read_bytes())
        assert doc["status"] == ("partial" if name == "partial.jsonl" else "complete")
    session.detach()
    print("PASS accessible controls, live regions, failed then partial then complete keyboard downloads")


def check_entry_focus(page):
    entries = page.get_by_role("article")
    more = page.get_by_role("button", name="Show more")
    load = page.get_by_role("button", name="Load full element")
    download = page.locator("#download")

    def convert(name, payload):
        page.locator("#file").set_input_files(dict(name=name, mimeType="application/octet-stream", buffer=payload))
        page.locator("#convert").press("Enter")
        expect(download).to_be_enabled()
        page.locator("[data-view=elements]").press("Enter")

    def delay(button):
        pause_next_read(page)
        button.press("Enter")
        page.wait_for_function("typeof window.resumeRead === 'function'")
        expect(button).to_be_focused()
        expect(button).to_be_disabled()
        page.keyboard.press("Enter")  # A repeated key must not start a second read.

    rows = b"\n".join(json.dumps({"n": n}).encode() for n in range(130))
    convert("rows.jsonl", rows)
    details = entries.first.locator("summary")
    details.press("Enter")
    for index in (40, 80):
        more.press("Enter")
        expect(entries.nth(index)).to_be_focused()
        expect(entries.nth(index)).to_have_accessible_name(f"Element {index + 1} of 130 · e{index + 1} · record")
        expect(entries.nth(index)).to_be_in_viewport()
    delay(more)
    details.focus()
    page.evaluate("window.resumeRead()")
    expect(entries).to_have_count(130)
    expect(more).to_have_count(0)
    expect(details).to_be_focused()
    expect(entries.first.locator("details")).to_have_attribute("open", "")
    expect(entries.last).to_contain_text('"n": 129')

    # A read started in an old view must neither move focus nor skip a row.
    convert("again.jsonl", rows)
    more.press("Enter")
    more.press("Enter")
    delay(more)
    page.locator("[data-view=json]").press("Enter")
    elements = page.locator("[data-view=elements]")
    elements.press("Enter")
    page.evaluate("window.resumeRead()")
    expect(elements).to_be_focused()
    expect(entries).to_have_count(40)
    for total in (80, 120, 130):
        more.press("Enter")
        expect(entries).to_have_count(total)
    expect(entries.nth(120)).to_be_focused()
    assert [json.loads(s)["n"] for s in page.locator("article p.record").all_text_contents()] == list(range(130))

    large = b"x" * 300_000 + b" final"
    convert("large.txt", large)
    load.press("Space")
    expect(entries.first).to_be_focused()
    expect(entries.first).to_have_accessible_name("Element 1 of 1 · e1 · paragraph")
    expect(entries.first.locator(".meta")).to_be_in_viewport()
    expect(entries.first).to_contain_text("final")
    convert("large.txt", large)
    delay(load)
    download.focus()
    page.evaluate("window.resumeRead()")
    expect(load).to_have_count(0)
    expect(download).to_be_focused()
    expect(entries.first).to_contain_text("final")
    print("PASS keyboard paging, full element expansion and retained focus during delayed reads")


def check_json_preview(page):
    # Put a partial UTF-8 character at the 50,000-byte boundary of the real JSON export.
    probe = io.BytesIO()
    write_document("prices.txt", b"marker", probe)
    prefix = b"x" * (50_000 - probe.getvalue().index(b"marker") - 1)
    for symbol in ("é", "₹", "🌏"):
        payload = prefix + symbol.encode() + b" tail"
        page.locator("#file").set_input_files(dict(name="prices.txt", mimeType="text/plain", buffer=payload))
        page.locator("#convert").click()
        expect(page.locator("#download")).to_be_enabled()
        page.locator("[data-view=json]").click()
        notice = page.locator("#jsonLimit")
        expect(notice).to_contain_text("Preview truncated")
        expect(notice).to_be_in_viewport()
        expected = probe.getvalue().split(b"marker")[0] + prefix
        expect(page.locator("#results pre")).to_have_text(expected.decode())
        page.locator("#results").evaluate("el => el.scrollTop = el.scrollHeight")
        expect(notice).to_be_in_viewport()
        with page.expect_download() as pending:
            page.locator("#download").click()
        document = pending.value.path().read_bytes()
        assert document[:50_000] == expected + symbol.encode()[:1]
        assert json.loads(document)["elements"][0]["text"] == payload.decode()
        page.locator("[data-view=document]").click()
        expect(notice).to_be_hidden()
    drop(page, "small.txt")
    page.locator("#convert").click()
    expect(page.locator("#download")).to_be_enabled()
    page.locator("[data-view=json]").click()
    expect(page.locator("#results pre")).to_contain_text("Text for small.txt")
    expect(page.locator("#jsonLimit")).to_be_hidden()
    page.locator("[data-view=document]").click()
    print("PASS JSON preview at 2-, 3- and 4-byte UTF-8 boundaries, visible notice and intact downloads")


def check_readers(page):
    expect(page.locator("#edition")).to_have_text(f"Lightweight Docker · v{__version__}")
    expect(page.locator("#formats")).to_contain_text("TXT, CSV, TSV, JSON, JSONL, XML, basic DOCX")
    expect(page.locator("#limits")).not_to_contain_text("PDF")
    help_panel = page.locator("#readerHelp")
    repo = "https://github.com/mayushkatech/ai-doc-prep"
    tag = "docker-v" + __version__
    guide = "/container/README.md#additional-readers-without-hevc"
    expect(page.locator("#readerSource")).to_have_attribute("href", f"{repo}/archive/refs/tags/{tag}.zip")
    expect(page.locator("#readerGuide")).to_have_attribute("href", f"{repo}/blob/{tag}{guide}")
    revision = "a" * 40
    with patch.dict(os.environ, AIDOCPREP_REVISION=revision):
        page.reload()
        expect(page.locator("#readerSource")).to_have_attribute("href", f"{repo}/archive/{revision}.zip")
        expect(page.locator("#readerGuide")).to_have_attribute("href", f"{repo}/blob/{revision}{guide}")
    recipe = json.loads((ROOT / "container/readers.json").read_bytes())
    assert recipe["target"]["readers"]["tags"] == [f"aidocprep:readers-{__version__}"]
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
            page.locator("#convert").press("Enter")
            expect(help_panel.locator("pre").first).to_have_text("docker buildx bake -f container/readers.json")
            expect(help_panel.locator("pre").last).to_contain_text("aidocprep:readers-" + __version__)
            expect(help_panel.locator("pre").last).to_be_visible()
            expect(page.locator("#outputTitle")).to_be_focused()
            expect(page.locator("#status")).to_be_in_viewport(ratio=0.99)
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
            patch.dict(os.environ, AIDOCPREP_EDITION="lean", AIDOCPREP_REVISION=""), sync_playwright() as pw:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            origin = f"http://127.0.0.1:{server.server_port}/"
            page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin) else route.abort())
            page.goto(origin)
            check_selection(page)
            check_keyboard(page)
            check_accessible_recovery(page)
            check_entry_focus(page)
            check_json_preview(page)
            check_readers(page)
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()
            thread.join()
