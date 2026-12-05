"""Held-out native workbook exports with independently labelled coordinates."""

from datetime import date
from io import BytesIO
from struct import pack, unpack_from
from zipfile import ZipFile

from fieldwork_track import fact
from office_track_export import desktop_export
from office_track_sheets import Grid


def biff8_holdout(key, number):
    import olefile
    import xlrd
    import xlwt
    from next_wave import specimen
    from next_wave_legacy import xls
    from next_wave_biff import biff8
    from office_track_sheets import xlsx

    if number==397:
        return xls(key,5,False,'initial reserve 030')
    if number==404:
        return biff8(key,11,6,True,'Fourth dispatch register',heldout_sheets=True)
    grid = Grid()
    name = 'Inspection counters'
    book = xlwt.Workbook()
    sheet = book.add_sheet(name)
    extra = {}

    def write(row,col,value,**style):
        template = xlwt.XFStyle()
        if 'format' in style:
            template.num_format_str = style['format']
        sheet.write(row-1,col-1,value,template)
        grid.cell(name,row,col,value,**style)

    if number==398:
        write(3,4,0.375,format='# ??/??')
        write(3,5,0.375,format='0.000')
        extra['cell_has'] = {'sheet':name,'cell':'D3','number_format':'# ??/??','value':'0.375'}
    elif number==399:
        for first,last,label in [(9,13,'Milestone one'),(31,37,'Milestone two')]:
            sheet.write_merge(5,5,first-1,last-1,label)
            grid.cell(name,6,first,label)
        write(6,61,'Last balance 063')
        grid.merges[name] = ['I6:M6','AE6:AK6']
    elif number==400:
        from xlwt.Cell import FormulaCell

        class BooleanFormula(FormulaCell):
            def get_biff_data(self):
                original = super().get_biff_data()
                return original[:10]+b'\x01\0\x01\0\0\0\xff\xff'+original[18:]

        sheet.row(5).insert_cell(4,BooleanFormula(5,4,0,xlwt.Formula('2=2'),0))
        grid.cell(name,6,5,'TRUE',typed={'XLS':'boolean'},cached='TRUE')
        sheet.write(5,5,True)
        grid.cell(name,6,6,'TRUE',typed={'XLS':'boolean'})
    elif number==401:
        sheet.protect = True
        write(2,4,'Opening balance')
        write(88,17,78)
    elif number==402:
        grid.cell(name,3,5,'Preserved late response')
        grid.cell(name,42,12,'Owned conclusion',note='Preserved late response')
        data = desktop_export(xlsx(grid,False),'xlsx','xls')
        return specimen(key,data,'Preserved workbook comment','Independent Microsoft Excel comment export',grid=grid.facts('XLS'))
    else:
        write(4,6,'Initial local label')
        for title,value in [('Délai','Later typed result 71'),('Delai','Nearby unaffected result 72')]:
            owner = book.add_sheet(title)
            owner.write(4,6,value)
            grid.cell(title,5,7,value)
    output = BytesIO()
    book.save(output)
    data = output.getvalue()
    confirm = xlrd.open_workbook(file_contents=data,formatting_info=True)
    assert confirm.sheet_names()==list(grid.sheets)
    if number==401:
        with olefile.OleFileIO(BytesIO(data)) as file:
            blob = file.openstream('Workbook').read()
        assert b'\x12\x00\x02\x00\x01\x00' in blob
    return specimen(key,data,'Held-out Excel 97 workbook','Independent xlwt workbook and native records',grid=grid.facts('XLS'),**extra)


def biff12_holdout(key, number):
    from openpyxl import load_workbook
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from legacy_grid_track import binary_records,varint
    from next_wave import specimen
    from next_wave_workflows import bundle
    from office_track_sheets import xlsx
    from pilot import stable_package

    grid = Grid()
    name = 'Inspection accounts'
    if number==397:
        grid.cell(name,4,29,'Later sparse receipt')
    elif number==398:
        grid.cell(name,5,5,'Picked &lt; and issued')
        grid.cell(name,5,6,'Ordinary other cell')
    elif number==399:
        grid.cell(name,17,3,'Declared follow-up')
        grid.cell(name,17,4,38)
    elif number==400:
        grid.cell(name,2,2,'First owner')
        grid.cell(name,4,7,'Last owner')
        grid.cell(name,3,5,'Gap owner')
        grid.merges[name] = ['B2:D2','G4:L4']
    elif number==401:
        grid.cell(name,92,7,date(2026,3,18))
        grid.cell(name,92,8,'2026-03-18')
    elif number==402:
        for idx in range(8):
            grid.cell(f'Register {idx+1:02}',3,2,'Period completed')
        grid.cell('Register 08',804,207,'Later cleared account')
    elif number==403:
        grid.cell(name,1,5,0,typed={'XLSB':'number'})
    else:
        grid.cell(name,2,7,'Closed here 🚚')
        grid.cell(name,3,7,'Held in returns')
        grid.cell(name,29,11,'Same register later')
    source = load_workbook(BytesIO(xlsx(grid,False)))
    sheet = source.active
    if number==397:
        sheet['A2'].number_format='00000'
    elif number==398:
        sheet['E5'] = CellRichText(TextBlock(InlineFont(b=True),'Picked '),'&lt; and ',TextBlock(InlineFont(i=True),'issued'))
    elif number==403:
        sheet['A1'].number_format='0000'
    elif number==404:
        sheet.row_dimensions[3].hidden=True
        sheet.row_dimensions[3].outlineLevel=1
    output = BytesIO()
    source.save(output)
    data = desktop_export(stable_package(output.getvalue()),'xlsx','xlsb')
    if number==399:
        def encode_record(kind, body):
            return varint(kind)+varint(len(body))+body

        def insert_uncached(parts):
            path = 'xl/worksheets/sheet1.bin'
            rendered = []
            target = False
            for kind,body in binary_records(parts[path]):
                rendered.append(encode_record(kind,body))
                if kind==0 and unpack_from('<I',body)[0]==16:
                    token = b'\x17\0\0'
                    bare = pack('<IIIHI',0,0,0,0,len(token))+token+bytes(4)
                    rendered.append(encode_record(8,bare))
                    target = True
            assert target
            parts[path]=b''.join(rendered)

        data = stable_package(data,insert_uncached)
    if number in {398,404}:
        with ZipFile(BytesIO(data)) as verify:
            sst = verify.read('xl/sharedStrings.bin')
            if number==398:
                assert any(kind==0x13 and payload[0]&1 and 'Picked &lt; and issued'.encode('utf-16-le') in payload
                           for kind,payload in binary_records(sst))
            else:
                assert 'Closed here 🚚'.encode('utf-16-le') in sst and 'Held in returns'.encode('utf-16-le') in sst
    gold = grid.facts('XLSB')
    if number==399:
        gold['cells'].insert(0,{'sheet':name,'cell':'A17','value':'','cached':''})
    result = specimen(key,data,'Held-out binary inventory','Independent Excel binary workbook source',grid=gold)
    return bundle(key,[('published.xlsb',result)],recover=True) if number==402 else result


def build(key):
    fmt,number=key.split('-')
    return (biff8_holdout if fmt=='XLS' else biff12_holdout)(key,int(number))


RECIPES = {f'{fmt}-{number}':build for fmt in ('XLS','XLSB') for number in range(397,405)}
