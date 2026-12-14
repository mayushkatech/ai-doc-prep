"""Run python tests/quality/workspace_ocr.py with Playwright and local Chrome."""

import json
import sys
import threading
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import app
from aidocprep.parsers.common import table


def synthetic_elements(name, data, report, **kwargs):
    """Use the real spool, excerpt, multipart response and browser downloads."""
    report.format = name.split(".")[-1]
    report.parser = "synthetic"
    if name == "clean.txt":
        yield dict(type="paragraph", text='No flags here, even with the literal "ocr_review".')
    elif name == "repeated.pdf":
        yield dict(type="paragraph", text="Account 0015\nInvoice 0015", method="ocr", page=2, ocr_review=[
            dict(text="0015", bbox=[100, 30, 130, 50], confidence=0),
            dict(text="0015", bbox=[90, 70, 120, 90], reason="revised_reading"),
        ])
        for n in range(2, 123):
            yield dict(type="paragraph", text=f"தமிழ் 🧾 {n}")
        rows = [[""] * 33 for _ in range(54)]
        rows[52][31] = "-0.51"
        yield table(rows, page=8, method="ocr", ocr_review=[
            dict(text="-0.51", row=52, column=31, bbox=[420, 610, 452, 620],
                 reason="conflicting_readings", confidence=94, field="Amount",
                 field_issue="format_mismatch", alternative="<img>", suggestion="0.51",
                 recognition_evidence=[{"model": "rapidocr-english", "text": "<img>"}]),
        ])
    else:
        word = dict(text="<img>", bbox=[0, 2, 8, 9], confidence=59)
        run = dict(text=word["text"], image="word/media/item.png", frame=3, ocr_review=[word])
        yield table([["x" * 270000, run["text"]]], formatted_cells=[dict(row=0, column=1, runs=[run])])
        # A projected copy of run evidence must not count as a second flag.
        projected = [dict(word, text="A", image="photo.png")]
        yield dict(type="paragraph", text="A A", runs=[dict(text="A A", ocr_review=projected)],
                   ocr_review=projected)


def select(page, name):
    page.locator("#file").set_input_files(dict(name=name, mimeType="application/octet-stream", buffer=b"data"))
    expect(page.locator("#review")).to_be_hidden()
    expect(page.locator("mark")).to_have_count(0)
    expect(page.locator(".exports button:disabled")).to_have_count(3)


def downloads(page):
    data = []
    for button in page.locator(".exports button").all():
        with page.expect_download() as pending:
            button.click()
        data.append(pending.value.path().read_bytes())
    return data


def check_review(page):
    select(page, "repeated.pdf")
    # Force both the field name and multibyte text across small chunks.
    page.evaluate("""() => {
        const original = Blob.prototype.stream;
        Blob.prototype.stream = function () {
            Blob.prototype.stream = original;
            return original.call(this).pipeThrough(new TransformStream({
                transform(chunk, controller) {
                    for (let i = 0; i < chunk.length; i += 7) controller.enqueue(chunk.subarray(i, i + 7));
                }
            }));
        };
    }""")
    page.locator("#convert").click()
    expect(page.locator("#reviewCount")).to_have_text("3 flagged words")
    before = downloads(page)
    assert len(json.loads(before[0])["elements"]) == 123
    assert b"-0.51" in before[2]
    page.locator("#reviewStart").press("Enter")
    expect(page.locator("[data-view=elements]")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#reviewPrevious")).to_be_disabled()
    expect(page.locator("#reviewSource")).to_contain_text("e1 · paragraph · Page 2")
    expect(page.locator("#reviewEvidence")).to_contain_text("Low confidence · Confidence 0/100 · Box [100, 30, 130, 50]")
    mark = page.locator("article p mark")
    expect(mark).to_be_focused()
    assert mark.evaluate("m => m.previousSibling.textContent") == "Account "
    page.keyboard.press("ArrowRight")
    expect(page.locator("#reviewCount")).to_have_text("2 of 3")
    expect(page.locator("#reviewEvidence")).to_have_text("Revised reading · Box [90, 70, 120, 90] pt")
    expect(mark).to_be_focused()
    assert mark.evaluate("m => m.previousSibling.textContent") == "Account 0015\nInvoice "
    page.locator("#reviewNext").press("Space")
    expect(page.locator("#reviewCount")).to_have_text("3 of 3")
    expect(page.locator("#reviewNext")).to_be_disabled()
    expect(page.locator("#reviewSource")).to_contain_text("e123 · table · Page 8")
    expect(page.locator("#reviewEvidence")).to_contain_text("Conflicting readings · Row 52, column 31 (zero-based)")
    expect(page.locator("#reviewEvidence")).to_contain_text("Field Amount · format mismatch · Alternative reading “<img>”")
    expect(page.locator("#reviewEvidence")).to_contain_text("Unconfirmed suggestion “0.51” · rapidocr-english “<img>”")
    expect(page.locator("#reviewEvidence img")).to_have_count(0)
    expect(page.locator("td mark")).to_have_text("-0.51")
    expect(page.locator("td mark")).to_be_focused()
    expect(page.locator("article")).to_have_count(1)
    page.locator("#reviewPrevious").press("Enter")
    expect(page.locator("#reviewCount")).to_have_text("2 of 3")
    expect(mark).to_be_focused()
    assert before == downloads(page)
    print("PASS three flags, repeated words, keyboard focus, late cell and", len(before), "unchanged downloads")

    page.locator("#reviewClose").click()
    expect(page.locator("article")).to_have_count(40)
    for total in (80, 120, 123):
        page.get_by_role("button", name="Show more").click()
        expect(page.locator("article")).to_have_count(total)
    expect(page.locator("article").nth(121)).to_contain_text("தமிழ் 🧾 122")
    print("PASS ordinary paging continues independently")

    page.set_viewport_size(dict(width=375, height=740))
    select(page, "embedded.docx")
    page.locator("#convert").click()
    expect(page.locator("#reviewCount")).to_have_text("2 flagged words")
    page.get_by_role("button", name="Expand table preview").press("Enter")
    expanded = page.get_by_role("article").first
    expect(expanded).to_be_focused()
    expect(expanded.locator(".meta")).to_be_in_viewport()
    page.locator("#reviewStart").click()
    expect(page.locator("#reviewEvidence")).to_contain_text("Image word/media/item.png · Frame 3")
    expect(page.locator("td mark")).to_have_text("<img>")
    expect(page.locator("td mark")).to_be_focused()
    expect(page.locator("#reviewEvidence")).to_be_in_viewport()
    expect(page.locator("td img")).to_have_count(0)
    page.keyboard.press("ArrowRight")
    expect(page.locator("#reviewEvidence mark")).to_be_focused()
    expect(page.locator("article p mark")).to_have_count(0)
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    print("PASS oversized excerpt, nested flags, ambiguous word, literal markup and narrow layout")

    # Replace the source while the previous flag is still being loaded.
    page.evaluate("""() => {
        const original = Blob.prototype.text;
        Blob.prototype.text = async function () {
            Blob.prototype.text = original;
            const data = await original.call(this);
            await new Promise(resolve => window.resumeRead = resolve);
            return data;
        };
    }""")
    page.keyboard.press("ArrowLeft")
    page.wait_for_function("typeof window.resumeRead === 'function'")
    select(page, "clean.txt")
    page.evaluate("window.resumeRead()")
    page.locator("#convert").click()
    expect(page.locator("#download")).to_be_enabled()
    assert json.loads(downloads(page)[0])["source"] == "clean.txt"
    expect(page.locator("#review")).to_be_hidden()
    expect(page.locator("article")).to_have_count(1)
    expect(page.locator("mark")).to_have_count(0)
    print("PASS replacement during a delayed read clears flags, clean file has no review controls")


if __name__ == "__main__":
    with app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler) as server, \
            patch("aidocprep.converter.iter_elements", synthetic_elements), sync_playwright() as pw:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            print("Chrome", browser.version)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            origin = f"http://127.0.0.1:{server.server_port}/"
            page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin) else route.abort())
            page.goto(origin)
            check_review(page)
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()
            thread.join()
