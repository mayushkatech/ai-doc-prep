"""Native BIFF8 and BIFF12 data and source-owned workbook coordinates."""

from datetime import date
from io import BytesIO
from struct import pack, unpack_from
from zipfile import ZipFile

from fixtures import PairedCase
from office_track_sheets import Grid


def biff8(key, group, probe, alternate, marker, *, heldout_sheets=False):
    import olefile
    import xlrd
    import xlwt
    from xlwt.Cell import FormulaCell

    from next_wave import specimen

    class BooleanResult(FormulaCell):
        def get_biff_data(self):
            value = super().get_biff_data()
            return value[:10] + bytes([1,0,1,0,0,0,255,255]) + value[18:]

    class ClosedBookResult(FormulaCell):
        def get_biff_data(self):
            original = super().get_biff_data()
            return original[:10] + pack("<d", external_value) + original[18:]

    workbook=xlwt.Workbook()
    expected=Grid()
    main="Dispatch worksheet"
    sheet=workbook.add_sheet(main)
    row=probe+2
    r=row-1

    def set_value(col,value,**attrs):
        style=xlwt.XFStyle()
        if "format" in attrs:
            style.num_format_str=attrs["format"]
        sheet.write(r,col-1,value,style)
        expected.cell(main,row,col,value,**attrs)

    set_value(2,marker)
    checked_cell=None
    external_value = 58 if alternate else 47
    required=set()
    if group==1:
        set_value(4,0.125,format="# ?/?" if not alternate else "# ??/??")
        set_value(6,0.125,format="0.000")
        checked_cell={"sheet":main,"cell":f"D{row}","raw_value":"0.125",
                      "number_format":"# ?/?" if not alternate else "# ??/??"}
    elif group==2:
        for first,last,text in [(3,6,"First band"),(15,19,"Second band")]:
            sheet.write_merge(r,r,first-1,last-1,text)
            expected.cell(main,row,first,text)
        set_value(12,"Populated gap")
        expected.merges[main]=[f"C{row}:F{row}",f"O{row}:S{row}"]
        required.add(0xe5)
    elif group==3:
        for title,state,value in [("Archived",1,"Hidden value"),("Restricted",1 if alternate else 2,"Very hidden value"),
                                  ("Last visible",0,"Last retained value")]:
            owner=workbook.add_sheet(title)
            owner.visibility=state
            owner.write(r,4,value)
            expected.cell(title,row,5,value)
    elif group==4:
        sheet.row(r).set_cell_error(3,"#DIV/0!")
        expected.cell(main,row,4,"#DIV/0!",typed={"XLS":"error"})
        set_value(5,"#DIV/0!",typed={"XLS":"string"})
        required.add(0x205)
    elif group==5:
        sheet.row(r).insert_cell(3,BooleanResult(r,3,0,xlwt.Formula("1=1"),0))
        expected.cell(main,row,4,"TRUE",typed={"XLS":"boolean"})
        sheet.write(r,4,True)
        expected.cell(main,row,5,"TRUE",typed={"XLS":"boolean"})
        required.add(0x06)
    elif group==6:
        sheet.row(r).level=2 if alternate else 1
        sheet.write(r,3,xlwt.Formula("SUM(11,17)"))
        expected.cell(main,row,4,"")
        set_value(5,"Following known cell")
        required.update((0x06,0x208))
    elif group==7:
        fmt='"Filed "0" years"' if not alternate else '"Intake "0" years"'
        set_value(4,47,format=fmt)
        checked_cell={"sheet":main,"cell":f"D{row}","raw_value":"47","number_format":fmt}
    elif group==8:
        sheet.protect=not alternate
        set_value(6,"Protected readable total")
        required.add(0x12)
    elif group==9:
        from office_track_export import desktop_export
        from office_track_sheets import xlsx

        expected.cell(main,row,4,"Marked register",note="Earlier source note "+marker)
        expected.cell(main,row+1,7,"Independent later cell")
        data=desktop_export(xlsx(expected,False),"xlsx","xls")
        return specimen(key,data,"Independent native Excel comment next to ordinary cell",
                        "Excel XLS exporter and a labelled OOXML source",grid=expected.facts("XLS"),shared=[marker])
    elif group == 10:
        for title,value in [("État","Hyphenated year"),("Etat","Unaccented title")]:
            owner=workbook.add_sheet(title)
            owner.write(r,4,value)
            expected.cell(title,row,5,value)
    else:
        linked_sheet = "Archived source"
        peer = workbook.add_sheet(linked_sheet)
        peer.write(1, 1, "Independent local control")
        expected.cell(linked_sheet, 2, 2, "Independent local control")
        if heldout_sheets:
            for index, (name, state) in enumerate((("Hidden review",1),("Restricted draft",2),("Final attachment",0)), 81):
                category = workbook.add_sheet(name)
                category.visibility = state
                category.write(2,4,f"Reviewed amount {index}")
                expected.cell(name,3,5,f"Reviewed amount {index}")
        # Write the native 3D token with xlwt, then attach it to an external book.
        formula = xlwt.Formula("'Archived source'!$B$2")
        workbook.add_sheet_reference(formula)
        sheet.row(r).insert_cell(3, ClosedBookResult(r, 3, 0, formula, 0))
        expected.cell(main, row, 4, external_value)
        checked_cell = {"sheet": main, "cell": f"D{row}", "cached": str(external_value)}
        required.update((0x01AE, 0x0017, 0x0006))
    mem=BytesIO()
    workbook.save(mem)
    blob=mem.getvalue()
    with olefile.OleFileIO(BytesIO(blob)) as native:
        stream=native.openstream("Workbook").read()
    offset=0
    actual=set()
    while offset+4<=len(stream):
        kind,n=unpack_from("<HH",stream,offset)
        actual.add(kind)
        offset+=4+n
    assert required<=actual
    if group == 11:
        from doc_piece_track import replace_streams

        def record(kind, payload):
            return pack("<HH", kind, len(payload)) + payload

        archive_name = b"\x01prior-register.xls"
        name = linked_sheet.encode("ascii")
        support = pack("<HHB", 1, len(archive_name), 0) + archive_name + pack("<HB", len(name), 0) + name
        cached = record(0x0059, pack("<HH", 1, 0)) + record(0x005A, pack("<BBHBd", 1, 1, 1, 1, external_value))
        inserted = record(0x01AE, support) + cached
        amended = []
        cursor = 0
        while cursor + 4 <= len(stream):
            kind, length = unpack_from("<HH", stream, cursor)
            payload = stream[cursor+4:cursor+4+length]
            if kind == 0x0085:
                payload = pack("<I", unpack_from("<I", payload)[0] + len(inserted)) + payload[4:]
            elif kind == 0x0017:
                assert len(payload) == 14
                amended.append(inserted)
                payload = payload[:-6] + pack("<HHH", 1, 0, 0)
            amended.append(record(kind, payload))
            cursor += length + 4
        blob = replace_streams(blob, {"Workbook": b"".join(amended) + stream[cursor:]})
        independent = xlrd.open_workbook(file_contents=blob)
        assert independent.sheet_by_name(main).cell_value(r, 3) == external_value
    labels=expected.facts("XLS")
    if group==3:
        inspection=xlrd.open_workbook(file_contents=blob)
        assert inspection._sheet_visibility==[0,1,1 if alternate else 2,0]
    options={"cell_has":checked_cell} if checked_cell else {}
    return specimen(key,blob,f"BIFF8 source group {group+1}","Verified xlwt and native workbook records",
                    shared=[marker],grid=labels,**options)


def biff12(key,group,probe,alternate,marker):
    from openpyxl import load_workbook
    from openpyxl.chart import BarChart, Reference

    from legacy_grid_track import binary_records, varint
    from next_wave import specimen
    from office_track_export import desktop_export
    from office_track_sheets import legacy_encoder, xlsx
    from pilot import stable_package

    cells=Grid()
    main="Inventory receipts"
    row=probe+2
    cells.cell(main,row,2,marker)
    formula_error=group==7
    if group==1:
        cells.cell(main,row,4,"Status: independently styled")
    elif group==2:
        cells.cell(main,row,4,"#N/A",typed={"XLSB":"error"})
    elif group==3:
        cells.cell(main,row+1,4,"Source row hidden on screen")
        cells.cell(main,row+2,4,"Visible sibling")
    elif group==4:
        cells.cell("Following true sheet",row,8,"After chart workspace")
    elif group==5:
        cells.merges[main]=[f"B{row}:D{row}"]
        cells.cell(main,row,7,"After merge")
    elif group==6:
        fmt='"Posted "0" / units"' if not alternate else '"Posted "0" ; units"'
        cells.cell(main,row,4,47,format=fmt)
    elif group==7:
        cells.cell(main,row,4,"#DIV/0!",typed={"XLSB":"error"})
        cells.cell(main,row,5,"#DIV/0!",typed={"XLSB":"string"})
    elif group==8:
        cells.cell(main,row,4,date(2024,7,9))
        cells.cell(main,row,5,"2024-07-09")
    elif group==9:
        for i in range(1,14):
            cells.cell(f"Data {i:02}",3,2,marker)
        cells.cell("Data 13",962+probe,127,"Deep sparse address")
    elif group==10:
        cells.cell(main,row,9,0,typed={"XLSB":"number"})
    else:
        cells.cell(main,row,4,"Released \U0001f642")
        cells.cell(main,row,5,"Next stored string")

    if group == 7 or group == 11:
        book = load_workbook(BytesIO(xlsx(cells, False)))
        target = book[main]
        if group == 7:
            target.cell(row, 5).data_type = "s"
        serialized = BytesIO()
        book.save(serialized)
        data = desktop_export(stable_package(serialized.getvalue()), "xlsx", "xlsb")
    elif group in {3,4}:
        book=load_workbook(BytesIO(xlsx(cells,False)))
        target=book[main]
        if group==3:
            target.row_dimensions[row+1].hidden=True
            target.row_dimensions[row+1].outlineLevel=2 if alternate else 1
        else:
            display=book.create_chartsheet("Chart dashboard",index=1)
            bar=BarChart()
            target.cell(1,9,47)
            cells.cell(main,1,9,47)
            bar.add_data(Reference(target,min_col=9,min_row=1,max_row=1))
            display.add_chart(bar)
        serialized=BytesIO()
        book.save(serialized)
        data=desktop_export(stable_package(serialized.getvalue()),"xlsx","xlsb")
    else:
        data=legacy_encoder(cells,"XLSB",False)
    if group == 11:
        with ZipFile(BytesIO(data)) as inspection:
            strings = inspection.read("xl/sharedStrings.bin")
            assert "Released \U0001f642".encode("utf-16-le") in strings
            assert "Next stored string".encode("utf-16-le") in strings
    selected={1,2,7,10}
    if group in selected:
        def edit(parts):
            path="xl/worksheets/sheet1.bin"
            if group==1:
                name="xl/sharedStrings.bin"
                if name not in parts:
                    return
                adjusted=[]
                for kind,payload in binary_records(parts[name]):
                    if kind==0x13 and "Status: independently styled".encode("utf-16-le") in payload:
                        # One explicit BIFF12 rich run at character offset zero.
                        payload=bytes([payload[0]|1])+payload[1:]+pack("<IHH",1,0,0)
                    adjusted.append(varint(kind)+varint(len(payload))+payload)
                parts[name]=b"".join(adjusted)
                return
            output=[]
            address=column=-1
            set_slot=False
            for kind,payload in binary_records(parts[path]):
                if kind==0:
                    address=unpack_from("<I",payload)[0]+1
                    column=-1
                if 1<=kind<=18:
                    short=kind>=12
                    column=column+1 if short else unpack_from("<I",payload)[0]
                    if address==row and column==3 and group in {2,7}:
                        head=pack("<I",column)+payload[:4] if short else payload[:8]
                        token=b"\x1c"+(b"\x07" if formula_error else b"\x2a")
                        payload=head+token[1:]+pack("<HI",0,len(token))+token+bytes(4)
                        kind=11
                        set_slot=True
                output.append(varint(kind)+varint(len(payload))+payload)
                if group==10 and kind==0 and address==row:
                    empty=pack("<II",0,1 if alternate else 0)
                    output.append(varint(1)+varint(len(empty))+empty)
                    set_slot=True
            assert set_slot
            parts[path]=b"".join(output)
        data=stable_package(data,edit)
    gold=cells.facts("XLSB")
    if group in {2,7}:
        target=next(cell for cell in gold["cells"] if cell["sheet"]==main and cell["cell"]==f"D{row}")
        target["cached"]=target["value"]
    return specimen(key,data,f"BIFF12 source group {group+1}","Native workbook export and checked BIFF12 records",grid=gold)


def build(key):
    fmt,number=key.split("-")
    group,probe=divmod(int(number)-205,8)
    make=biff8 if fmt=="XLS" else biff12
    if group>=13:
        from next_wave_workflows import execute

        return execute(key,probe,lambda marker:make(key,group-12,0,False,marker),"Archived dispatch 47","Archived dispatch 58")
    first=make(key,group,probe,False,"Archived dispatch 47")
    if probe==3:
        return PairedCase(key,{"original":first,"alternate":make(key,group,probe,True,"Archived dispatch 47")})
    return first


RECIPES={f"{fmt}-{205+group*8+probe}":build for fmt in ("XLS","XLSB")
         for group in [*range(1,12),*range(13,24)] for probe in range(8)}
