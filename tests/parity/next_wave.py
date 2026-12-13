"""Catalogue and source assertions for numbered cases 205 through 404."""

import re
from functools import cache

from api_cases import FORMATS, ROOT
from fieldwork_track import check as check_facts
from fixtures import Case

FIRST, LAST = 205, 404
HOLDOUT_FIRST = 397
CHECKLISTS = ROOT / "tests/parity/next-checklists"
ROW = re.compile(r"^\| ([A-Z0-9]+-\d{3}) \|", re.MULTILINE)


def is_holdout(key):
    number = int(key.rsplit("-", 1)[1])
    return 193 <= number <= 200 or HOLDOUT_FIRST <= number <= LAST


@cache
def planned():
    checklists = {p.stem.upper(): p for p in CHECKLISTS.glob("*.md")}
    if set(checklists) != set(FORMATS):
        raise ValueError("The 205–404 checklists do not cover the original formats")
    result = []
    for fmt in FORMATS:
        expected = [f"{fmt}-{number:03}" for number in range(FIRST, LAST + 1)]
        if ROW.findall(checklists[fmt].read_text(encoding="utf-8")) != expected:
            raise ValueError(f"{fmt} checklist must contain each ID from 205 through 404 in order")
        result.extend(expected)
    return tuple(result)


@cache
def recipes():
    from next_wave_biff import RECIPES as biff
    from next_wave_binary_document_holdouts import RECIPES as binary_document_holdouts
    from next_wave_binary_sheet_holdouts import RECIPES as binary_sheet_holdouts
    from next_wave_bitmap_holdouts import RECIPES as bitmap_holdouts
    from next_wave_bmp import RECIPES as bmp
    from next_wave_composite_holdouts import RECIPES as composite_holdouts
    from next_wave_containers import RECIPES as containers
    from next_wave_delimited import RECIPES as delimited
    from next_wave_doc import RECIPES as doc
    from next_wave_documents import RECIPES as documents
    from next_wave_epub import RECIPES as epub
    from next_wave_epub_holdouts import RECIPES as epub_holdouts
    from next_wave_gif import RECIPES as gif
    from next_wave_heic import RECIPES as heic
    from next_wave_holdouts import RECIPES as holdouts
    from next_wave_image_holdouts import RECIPES as image_holdouts
    from next_wave_jpeg import RECIPES as jpeg
    from next_wave_legacy import RECIPES as legacy
    from next_wave_mailroom_holdouts import RECIPES as mailroom_holdouts
    from next_wave_markup import RECIPES as markup
    from next_wave_markup_holdouts import RECIPES as markup_holdouts
    from next_wave_msg import RECIPES as msg
    from next_wave_odf import RECIPES as odf
    from next_wave_odf_holdouts import RECIPES as odf_holdouts
    from next_wave_office import RECIPES as office
    from next_wave_pdf import RECIPES as pdf
    from next_wave_pdf_holdouts import RECIPES as pdf_holdouts
    from next_wave_ppt import RECIPES as ppt
    from next_wave_pptx import RECIPES as pptx
    from next_wave_raster import RECIPES as raster
    from next_wave_scan_holdouts import RECIPES as scan_holdouts
    from next_wave_slide_holdouts import RECIPES as slide_holdouts
    from next_wave_structured import RECIPES as structured
    from next_wave_visual import RECIPES as visual
    from next_wave_webp import RECIPES as webp
    from next_wave_word_holdouts import RECIPES as word_holdouts
    from next_wave_worksheet_holdouts import RECIPES as worksheet_holdouts
    from next_wave_wpd import RECIPES as wpd
    from next_wave_wpd_holdouts import RECIPES as wpd_holdouts

    families = (biff, bmp, containers, delimited, doc, structured, documents, epub, gif, heic, markup, msg,
                visual, raster, jpeg, office, legacy, odf, pdf, ppt, pptx, webp, wpd, holdouts, epub_holdouts,
                binary_document_holdouts, binary_sheet_holdouts, bitmap_holdouts, composite_holdouts, image_holdouts,
                mailroom_holdouts, markup_holdouts,
                odf_holdouts, pdf_holdouts, scan_holdouts, slide_holdouts,
                word_holdouts, worksheet_holdouts, wpd_holdouts)
    result = {key: recipe for family in families for key, recipe in family.items()}
    if len(result) != sum(map(len, families)):
        raise ValueError("New fixture recipes must have distinct planned IDs")
    if set(result) - set(planned()):
        raise ValueError("New fixture recipes must use IDs from 205 through 404")
    return result


def build(key):
    return recipes()[key](key)


def revisions(elements):
    return [[element["text"], run["text"], revision]
            for element in elements for run in element.get("runs", [])
            for revision in run.get("revisions", [])]


def specimen(key, data, subject, producer, *, facts=(), shared=(), absent=(), **expected):
    gold = {"subject": subject, "facts": list(facts), "shared": list(shared),
            "absent": list(absent), **expected}
    return Case(key, data, "next-wave", gold, producer=producer)


def check(case, data, reference=False):
    gold = case.gold
    checks = check_facts(case, data.get("elements", []), reference)
    if reference:
        return checks
    if "matrices" in gold:
        tables = [e["rows"] for e in data.get("elements", []) if e["type"] == "table"]
        checks["exact ordered matrices"] = tables == gold["matrices"]
    if "projection" in gold:
        actual = data.get("elements", [])
        expected = gold["projection"]
        checks["complete ordered source projection"] = len(actual) == len(expected) and all(
            all(element.get(field) == value for field, value in label.items())
            for element, label in zip(actual, expected)
        )
    if "source" in gold:
        checks["source name"] = data.get("source") == gold["source"]
    if "error" in gold:
        checks["HTTP status and error code"] = [data.get("http_status"), data.get("code")] == gold["error"]
    if "warnings" in gold:
        checks["source diagnostic order and ownership"] = data.get("warnings") == gold["warnings"]
    if "revisions" in gold:
        checks["exact revision text, owner and metadata"] = revisions(data.get("elements", [])) == gold["revisions"]
    for owner, expected in gold.get("nested_revisions", []):
        owned = [element for element in data.get("elements", []) if element.get("source_path") == [owner]]
        checks[f"exact revisions under {owner}"] = revisions(owned) == expected
    if "story_facts" in gold:
        from dataclasses import replace

        story = replace(case, gold={"facts": gold["story_facts"], "absent": []})
        checks.update({f"story {name}": value for name, value in check_facts(story, data.get("elements", []), False).items()})
    if "cell_has" in gold:
        wanted = gold["cell_has"]
        checks["cached cell properties at source coordinate"] = any(
            element.get("sheet") == wanted["sheet"] and all(
                cell.get(field) == value for field, value in wanted.items() if field != "sheet")
            for element in data.get("elements", []) for cell in element.get("cells", [])
        )
    if gold.get("cells_include"):
        cells = [dict(cell, sheet=element.get("sheet"), source_path=element.get("source_path"))
                 for element in data.get("elements", []) for cell in element.get("cells", [])]
        checks["labelled cells retain their sheet and nested owner"] = all(
            any(all(cell.get(field) == value for field, value in expected.items()) for cell in cells)
            for expected in gold["cells_include"]
        )
    if "marked_runs" in gold:
        runs = [run for element in data.get("elements", []) for run in element.get("runs", [])]
        checks["source text in its formatting run"] = all(
            any(all(run.get(key) == value for key, value in expected.items()) for run in runs)
            for expected in gold["marked_runs"]
        )
    if "page_text" in gold:
        for page, wanted in gold["page_text"]:
            observed = " ".join(e["text"] for e in data.get("elements", [])
                                if e.get("page") == page and e.get("method") == "ocr")
            checks[f"exact ordered OCR text for page {page}"] = " ".join(observed.split()) == wanted
    if "workspace" in gold:
        from bs4 import BeautifulSoup

        expected = gold["workspace"]
        workspace = data.get("workspace", {})
        preview = workspace.get("preview", {})
        canonical = data.get("elements", [])
        preview_elements = preview.get("elements", [])
        included = expected["preview_count"]
        checks["workspace has the exact canonical preview prefix"] = preview_elements == canonical[:included]
        checks["workspace preview element and total counts"] = (len(preview_elements) == included
            and preview.get("element_count") == len(canonical)
            and len(canonical) == expected.get("element_count", len(canonical)))
        preview_html = BeautifulSoup(preview.get("document_html", ""), "html.parser").get_text()
        full_html = BeautifulSoup(workspace.get("html", ""), "html.parser").get_text()
        checks["workspace selected preview anchors"] = all(x in preview_html for x in expected["included"])
        checks["workspace late anchors appear only in full HTML"] = all(
            x in full_html and x not in preview_html for x in expected["late"]
        )
    if "html_visible" in gold:
        from bs4 import BeautifulSoup

        html = BeautifulSoup(data.get("document_html", ""), "html.parser").get_text()
        checks["HTML preserves source literal"] = all(token in html for token in gold["html_visible"])
    return checks
