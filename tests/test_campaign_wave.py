"""Offline controls for the numbered campaign and its source comparisons."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from aidocprep.parsers.formatting import html_parts

PARITY = str(Path(__file__).with_name("parity"))
with patch.object(sys, "path", [PARITY, *sys.path]):
    import campaign_export
    import campaign_wave


class CampaignWaveTests(unittest.TestCase):
    def test_planned_ids_and_holdout_boundaries(self):
        inventory = set(campaign_wave.planned())
        self.assertEqual(len(inventory), 35000)
        for start in (1005, 1205, 1405, 1605, 1805):
            wave = set(campaign_wave.planned(start))
            self.assertEqual(len(wave), 7000)
            self.assertTrue(wave <= inventory)
            inventory -= wave
            self.assertFalse(campaign_wave.is_holdout(start + 159))
            self.assertTrue(campaign_wave.is_holdout(start + 160))
            self.assertTrue(campaign_wave.is_holdout(start + 199))
        self.assertFalse(inventory)
        self.assertFalse(campaign_wave.is_holdout(2005))

    def test_native_coordinates_include_the_original_format_and_child_path(self):
        with patch.object(sys, "path", [PARITY, *sys.path]):
            case = campaign_wave.build("CSV-1565").specimens["transport"]
        path = case.gold["sources"][0]["path"]
        direct = {"format": "csv", "elements": [{"id": "e1", "text": "first"},
                  {"id": "e2", "text": "second", "source_path": ["x.txt"], "source_format": "txt"}]}
        actual = {"elements": [{"id": "e4", "text": "first", "source_path": path, "source_format": "csv"},
                  {"id": "e5", "text": "second", "source_path": [*path, "x.txt"], "source_format": "txt"}]}
        self.assertTrue(campaign_wave.native_transport_agrees(case, direct, actual))
        for i, name, value in ((0, "source_format", "txt"), (1, "source_format", "csv"),
                               (1, "source_path", [*path, "other.txt"])):
            with self.subTest(i=i, name=name), patch.dict(actual["elements"][i], {name: value}):
                self.assertFalse(campaign_wave.native_transport_agrees(case, direct, actual))

    def test_export_rejects_incomplete_cell_records_and_lost_run_marks(self):
        elements = [
            {"id": "e1", "type": "paragraph", "text": "AB", "runs": [
                {"text": "A", "marks": ["double_strikethrough", "hidden"]},
                {"text": "B", "marks": ["small_caps", "all_caps"]}]},
            {"id": "e2", "type": "table", "rows": [["7", "8"]],
             "cells": [{"cell": "A1"}, {"cell": "B1"}],
             "formatted_cells": [{"row": 0, "column": 1, "runs": [{"text": "8", "marks": ["bold"]}]}]},
        ]
        doc = {"source": "sample", "status": "complete", "warnings": [], "elements": elements}
        markup = "".join(html_parts("sample", elements, "complete", []))
        self.assertTrue(all(campaign_export.check(doc, markup, 0).values()))
        for dropped in (' data-style="double-strikethrough"', " hidden", ' data-style="small_caps"',
                        ' data-style="all_caps"', "<strong>8</strong>", '<td data-cell="B1"><strong>8</strong></td>'):
            with self.subTest(dropped=dropped):
                self.assertIn(dropped, markup)
                changed = markup.replace(dropped, "8" if dropped.startswith("<strong>") else "")
                self.assertFalse(all(campaign_export.check(doc, changed, 0).values()))

    def test_sparse_cell_metadata_survives_after_the_first_display_row(self):
        doc = {"source": "ledger.xls", "status": "complete", "warnings": [], "elements": [
            {"id": "e1", "type": "table", "rows": [["Header"], ["", "88"]],
             "cells": [{"cell": "A1"}, {"cell": "B8", "raw_value": "88"}]}]}
        markup = ('<title>ledger.xls</title><meta name="aidocprep-status" content="complete">'
                  '<body><table data-id="e1"><tr><td data-cell="A1">Header</td></tr>'
                  '<tr><td></td><td data-cell="B8" data-raw-value="88">88</td></tr></table></body>')
        self.assertTrue(all(campaign_export.check(doc, markup, 0).values()))
        for omitted in (' data-cell="B8"', ' data-raw-value="88"'):
            with self.subTest(omitted=omitted):
                self.assertFalse(all(campaign_export.check(doc, markup.replace(omitted, ""), 0).values()))

    def test_cell_labels_must_be_on_their_own_display_cells(self):
        rows = [["Header", "", "Owner"], ["", "88", ""]]
        records = [{"cell": "A1", "value": "Header"}, {"cell": "C1", "value": "Owner"},
                   {"cell": "B8", "value": "88"}]
        doc = {"source": "ledger.xls", "status": "complete", "warnings": [], "elements": [
            {"id": "e1", "type": "table", "sheet": "Data", "rows": rows, "cells": records}]}

        def matches(addresses):
            cells = iter(addresses)
            def cell(value):
                address = next(cells)
                attr = f' data-cell="{address}"' if address else ""
                return f"<td{attr}>{value}</td>"
            grid = "".join("<tr>" + "".join(cell(value) for value in row) + "</tr>" for row in rows)
            markup = ('<title>ledger.xls</title><meta name="aidocprep-status" content="complete">'
                      f'<body><table data-id="e1">{grid}</table></body>')
            return all(campaign_export.check(doc, markup, 0).values())

        self.assertTrue(matches(["A1", "", "C1", "", "B8", ""]))
        # The native record order and all rendered text remain unchanged.
        self.assertFalse(matches(["A1", "C1", "B8", "", "", ""]))
        self.assertFalse(matches(["A1", "", "C1", "B8", "", ""]))
        self.assertFalse(matches(["A1", "", "C1", "", "", ""]))
        self.assertFalse(matches(["A1", "B1", "C1", "", "B8", ""]))

    def test_cell_labels_distinguish_compact_flat_and_gapped_tables(self):
        for shape in (
            {"row": "5", "rows": [["a", "b"]], "cells": [{"cell": "A5"}, {"cell": "D5"}]},
            {"rows": [["a", "b"]], "cells": [{"cell": "A5", "value": "a"}, {"cell": "D9", "value": "b"}]},
            {"rows": [["a"], [], ["", "b"]], "cells": [
                {"cell": "A5", "value": "a"}, {"cell": "A6", "value": " "}, {"cell": "B9", "value": "b"}]},
        ):
            with self.subTest(shape=shape):
                table = {"id": "e1", "type": "table", "sheet": "Data", **shape}
                doc = {"source": "sample", "status": "complete", "warnings": [], "elements": [table]}
                markup = "".join(html_parts("sample", [table], "complete", []))
                self.assertTrue(all(campaign_export.check(doc, markup, 0).values()))
                replaced = markup.replace('data-cell="A5"', 'data-cell="A6"')
                self.assertFalse(all(campaign_export.check(doc, replaced, 0).values()))
