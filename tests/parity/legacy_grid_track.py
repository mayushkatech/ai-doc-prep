"""Native BIFF8 and BIFF12 cell fixtures with independent source coordinates."""

from datetime import date
from io import BytesIO
import struct

import olefile
from openpyxl.utils.cell import coordinate_to_tuple
import xlwt
from xlwt.Cell import FormulaCell

from fixtures import Case
from interactions import build as interact
from office_track_sheets import Grid, legacy_encoder, xlsx
from office_track_export import convert, desktop_export
from pilot import stable_package


def ids():
    return {f"{fmt}-{n:03}" for fmt in ("XLS","XLSB") for n in range(1, 81)}


def varint(value):
    data = bytearray()
    while value >= 128:
        data.append((value & 127) | 128)
        value >>= 7
    data.append(value)
    return bytes(data)


def binary_records(raw):
    stream = BytesIO(raw)
    def read_int():
        value = shift = 0
        while True:
            octet = stream.read(1)[0]
            value |= (octet & 127) << shift
            if octet < 128:
                return value
            shift += 7
    while stream.tell() < len(raw):
        kind, size = read_int(), read_int()
        yield kind, stream.read(size)


def binary_special(data, grid, group):
    def edit(parts):
        sheet = "xl/worksheets/sheet1.bin"
        path = "xl/workbook.bin" if group == 4 else sheet
        changed = 0
        result = bytearray()
        row = col = -1
        for kind, payload in binary_records(parts[path]):
            if group == 4 and kind == 0x99:
                payload = bytes([payload[0] | 1]) + payload[1:]
                changed += 1
            if path == sheet:
                if kind == 0:
                    row = struct.unpack_from("<I", payload)[0] + 1
                    col = -1
                elif 1 <= kind <= 18:
                    short = kind >= 12
                    col = col + 1 if short else struct.unpack_from("<I", payload)[0]
                    prefix = struct.pack("<I", col) + payload[:4] if short else payload[:8]
                    if col == 1 and group == 0:
                        value = grid.sheets["Ledger"][f"B{row}"]["value"]
                        kind = 6
                        payload = prefix + struct.pack("<I", len(value)) + value.encode("utf-16-le")
                        changed += 1
                    elif col in (1,2) and group == 3:
                        value = grid.sheets["Ledger"][f"C{row}"]["value"]
                        if col == 1:
                            kind, cached, token = 10, b"\x01", b"\x1d\x01"
                        else:
                            kind = 8
                            encoded = value.encode("utf-16-le")
                            cached = struct.pack("<I", len(value)) + encoded
                            token = b"\x17" + struct.pack("<H", len(value)) + encoded
                        payload = prefix + cached + struct.pack("<HI",0,len(token)) + token + bytes(4)
                        changed += 1
            result.extend(varint(kind) + varint(len(payload)) + payload)
        if not changed:
            raise ValueError("Binary workbook lacks the target feature")
        parts[path] = bytes(result)
    return stable_package(data, edit)


class CachedStringFormula(FormulaCell):
    def __init__(self, row, column, value):
        super().__init__(row, column, 0, xlwt.Formula('"' + value + '"'), 0)
        self.value = value

    def get_biff_data(self):
        record = super().get_biff_data()
        # BIFF8 stores a string result in a STRING record immediately after FORMULA.
        string = struct.pack("<HB", len(self.value), 1) + self.value.encode("utf-16-le")
        return (record[:10] + b"\x00" * 6 + b"\xff\xff" + record[18:]
                + struct.pack("<HH", 0x207, len(string)) + string)


def encode_biff8(grid, group):
    if group == 8:
        return legacy_encoder(grid, "XLS", False)
    book = xlwt.Workbook()
    book.dates_1904 = group == 3
    for title, cells in grid.sheets.items():
        sheet = book.add_sheet(title)
        for address, props in cells.items():
            row, col = coordinate_to_tuple(address)
            row, col = row - 1, col - 1
            value = props["value"]
            if props.get("formula"):
                sheet.row(row).insert_cell(col, CachedStringFormula(row, col, value))
            elif props.get("error"):
                sheet.row(row).set_cell_error(col, value)
            else:
                style = xlwt.XFStyle()
                style.num_format_str = props.get("format", "General")
                sheet.write(row, col, value, style)
    out = BytesIO()
    book.save(out)
    data = out.getvalue()
    with olefile.OleFileIO(BytesIO(data)) as compound:
        stream = compound.openstream("Workbook").read()
    offset = 0
    records = set()
    while offset + 4 <= len(stream):
        kind, length = struct.unpack_from("<HH", stream, offset)
        records.add(kind)
        offset += 4 + length
    required = {0: {0xfc, 0x3c}, 1: {0x27e}, 2: {0xfd, 0x27e}, 3: {0x22},
                4: {0x06, 0x207}, 5: {0xbd}, 6: {0x205, 0xfd}}
    if not required.get(group, set()) <= records:
        raise ValueError(f"BIFF8 writer omitted the native records for group {group}")
    return data


def build(key):
    fmt, number = key.split("-")
    group = (int(number) - 1) // 8

    def writer(units, alternate=False):
        grid = Grid()
        for row, (target, label) in enumerate(units, 1):
            sheet = "Ledger"
            suffix = int(label[-2:]) if target else 0
            if target and (fmt, group) in {("XLS", 7), ("XLSB", 6)}:
                sheet = "台帳"
            def cell(column, value, **props):
                grid.cell(sheet, row, column, value, **props)
            if not target:
                cell(1, label)
                continue
            if fmt == "XLS":
                if group == 0:
                    cell(1, label + " ledger" * 1500 + " " + label)
                elif group == 1:
                    cell(1, label)
                    cell(2, -suffix - 0.25)
                elif group == 2:
                    cell(1, label)
                    cell(2, suffix)
                    cell(3, "End " + label)
                elif group == 3:
                    cell(1, label)
                    cell(2, date(2020, 3, suffix - 39), format="yyyy-mm-dd")
                elif group == 4:
                    cell(1, label)
                    cell(2, "Result " + label, formula=True)
                elif group == 5:
                    cell(1, suffix)
                    cell(2, suffix + 1)
                    cell(5, suffix + 2)
                    cell(6, label)
                elif group == 6:
                    cell(1, label)
                    cell(2, "#DIV/0!", error=True, typed={"XLS": "error"})
                    cell(3, "#DIV/0!", typed={"XLS": "string"})
                elif group == 7:
                    cell(1, label)
                elif group == 8:
                    cell(1, label)
                    cell(2, suffix, note="Review " + label)
                elif group == 9:
                    cell(1, label)
                    cell(2, suffix / 1000, format="0.0%")
            elif group == 0:
                cell(1, "Shared " + label)
                cell(2, "Inline " + label)
            elif group == 1:
                cell(1, label)
                cell(2, -suffix)
            elif group == 2:
                cell(2, label)
                cell(27, "Right " + label)
            elif group == 3:
                cell(1, label)
                cell(2, True)
                cell(3, "Cached " + label)
            elif group == 4:
                cell(1, label)
                cell(2, (date(2020, 3, suffix - 39) - date(1904, 1, 1)).days, format="yyyy-mm-dd")
            elif group == 5:
                cell(1, label)
                cell(2, "#DIV/0!", typed={"XLSB": "error"})
                cell(3, 0, typed={"XLSB": "number"})
            elif group == 6:
                cell(1, label)
            elif group == 7:
                cell(1, "Starting " + label + " line of text" * 20 + "\nEnding " + label)
            elif group == 8:
                for prior in ("Index", "Summary"):
                    grid.cell(prior, row, 1, prior + " " + label)
                grid.cell("Appendix", row * 3, 1, "First " + label)
                grid.cell("Appendix", row * 3 + 1, 1, "Last " + label)
            else:
                cell(1, label)
                cell(2, -suffix, format='0" INR"')
        gold = grid.facts(fmt)
        if fmt == "XLS":
            data = encode_biff8(grid, group)
            if alternate:
                data = (desktop_export(xlsx(grid, False), "xlsx", "xls") if group == 8
                        else desktop_export(data, "xls", "xls"))
            if group == 9:
                for expected in gold["cells"]:
                    if expected["cell"].startswith("B"):
                        expected["number_format"] = "0.0%"
        else:
            # Excel receives a typed error in the input before it writes BIFF12.
            source = xlsx(grid, alternate and group != 5)
            data = (desktop_export(source, "xlsx", "xlsb") if alternate else
                    convert(source, "xlsx", "xlsb", shared_strings=group in (0, 7)))
            if group in (0,3,4):
                data = binary_special(data, grid, group)
            if group in (3,4):
                from datetime import timedelta
                for expected in gold["cells"]:
                    addr = expected["cell"]
                    if addr.startswith("B"):
                        if group == 3:
                            expected.update(value="TRUE", cached="TRUE", value_type="boolean")
                        else:
                            expected["value"] = (date(1904,1,1) + timedelta(days=int(expected["value"]))).isoformat() + "T00:00:00"
                    elif group == 3 and addr.startswith("C"):
                        expected.update(cached=expected["value"], value_type="string")
            if group == 9:
                for expected in gold["cells"]:
                    if expected["cell"].startswith("B"):
                        expected["number_format"] = '0" INR"'
        return Case(key, data, "office-grid", gold)

    return interact(key, writer)
