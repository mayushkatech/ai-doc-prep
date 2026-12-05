"""Read BIFF cell coordinates and typed values alongside Tika's rendered worksheet."""

import io
import posixpath
import struct
from zipfile import ZipFile

from defusedxml import ElementTree as ET
from openpyxl.styles.numbers import BUILTIN_FORMATS, is_date_format
from openpyxl.utils.cell import get_column_letter
from openpyxl.utils.datetime import from_excel, MAC_EPOCH, WINDOWS_EPOCH
import xlrd


def address(r,c):
    return get_column_letter(c+1)+str(r+1)


def number(value):
    return str(int(value)) if isinstance(value,float) and value.is_integer() else str(value)


def biff8_formula_cells(book, sheet_index):
    """Read FORMULA record coordinates while xlrd supplies their stored values."""
    if book.biff_version != 80:
        return set()
    found = set()
    pos = book._sh_abs_posn[sheet_index]
    limit = book.base + book.stream_len
    depth = 0
    while pos + 4 <= limit:
        kind, length = struct.unpack_from("<HH", book.mem, pos)
        pos += 4
        if pos + length > limit:
            break
        if kind == 0x0809:
            depth += 1
        elif kind == 0x000a:
            depth -= 1
            if depth <= 0:
                break
        elif depth == 1 and kind == 0x0006 and length >= 22:
            found.add(struct.unpack_from("<HH", book.mem, pos))
        pos += length
    return found


def biff8(data):
    book=xlrd.open_workbook(file_contents=data,on_demand=True,formatting_info=True,ragged_rows=True)
    try:
        for index, title in enumerate(book.sheet_names()):
            ws=book.sheet_by_name(title); cells=[]; meta=[]
            formula_cells = biff8_formula_cells(book, index)
            for r in range(ws.nrows):
                for c,cell in enumerate(ws.row(r)):
                    if cell.ctype in (xlrd.XL_CELL_EMPTY,xlrd.XL_CELL_BLANK):
                        continue
                    kind={1:"string",2:"number",3:"date",4:"boolean",5:"error"}[cell.ctype]
                    value=cell.value
                    code=book.format_map[book.xf_list[cell.xf_index].format_key].format_str
                    record={"cell":address(r,c),"value_type":kind}
                    if kind=="date":
                        record["raw_value"]=number(value)
                        value=xlrd.xldate_as_datetime(value,book.datemode).isoformat()
                    elif kind=="boolean":
                        value="TRUE" if value else "FALSE"
                    elif kind=="error":
                        value=xlrd.error_text_from_code.get(value,str(value))
                    elif kind=="number":
                        record["raw_value"]=number(value);value=number(value)
                    record["value"]=str(value)
                    if (r,c) in formula_cells:
                        record["cached"] = record["value"]
                    if kind in {"date","number"} and code:
                        record["number_format"]=code
                    cells.append(record)
            merges=[address(r1,c1)+":"+address(r2-1,c2-1) for r1,r2,c1,c2 in ws.merged_cells]
            if merges:meta.append({"type":"merged_ranges","sheet":title,"ranges":merges,"text":", ".join(merges)})
            for (r,c),note in ws.cell_note_map.items():
                meta.append({"type":"comment","sheet":title,"cell":address(r,c),"text":note.text,"author":note.author})
            yield title,cells,meta
    finally:
        book.release_resources()


def records(raw):
    """Yield MS-XLSB variable-length record IDs and their bounded payloads."""
    stream=io.BytesIO(raw)
    while first:=stream.read(1):
        kind=first[0]
        if kind&0x80:kind=(kind&0x7f)|(stream.read(1)[0]<<7)
        size=0
        for shift in (0,7,14,21):
            byte=stream.read(1)[0]
            size|=(byte&127)<<shift
            if byte<128:break
        else:raise ValueError("Invalid binary worksheet record size.")
        if size>len(raw)-stream.tell():raise ValueError("Truncated binary worksheet record.")
        yield kind,stream.read(size)


def wstr(raw,pos):
    n,=struct.unpack_from("<I",raw,pos)
    end=pos+4+n*2
    if end>len(raw):raise ValueError("Truncated binary worksheet string.")
    return raw[pos+4:end].decode("utf-16-le"),end


def relationships(z,path):
    part=posixpath.join(posixpath.dirname(path),"_rels",posixpath.basename(path)+".rels")
    if part not in z.namelist():return {}
    return {rel.get("Id"):(rel.get("Type","").split("/")[-1],posixpath.normpath(posixpath.join(posixpath.dirname(path),rel.attrib["Target"])).lstrip("/"))
            for rel in ET.fromstring(z.read(part)) if rel.get("TargetMode")!="External"}


def binary_sheet(raw,title,shared,style_formats,epoch):
    cells,meta,merges=[],[],[]
    row=column=0
    for kind,p in records(raw):
        if kind==0:
            row,=struct.unpack_from("<I",p);column=-1
        elif kind==0xb0:
            r1,r2,c1,c2=struct.unpack_from("<IIII",p)
            merges.append(address(r1,c1)+":"+address(r2,c2))
        elif 1<=kind<=18:
            if kind>=12:
                column+=1; off=0;kind-=11
            else:
                column,=struct.unpack_from("<I",p);off=4
            style=int.from_bytes(p[off:off+3],"little")
            payload=p[off+4:]
            if kind==1:continue
            if kind in (2,5,9):
                if kind==2:
                    rk,=struct.unpack_from("<i",payload)
                    val=(rk>>2) if rk&2 else struct.unpack("<d",b"\0"*4+struct.pack("<I",(rk&0xffffffff)&~3))[0]
                    if rk&1:val/=100
                else:val,=struct.unpack_from("<d",payload)
                typ="number";value=number(val)
            elif kind in (3,11):
                typ="error";value=xlrd.error_text_from_code.get(payload[0],str(payload[0]))
            elif kind in (4,10):
                typ="boolean";value="TRUE" if payload[0] else "FALSE"
            elif kind in (6,8):
                typ="string";value,_=wstr(payload,0)
            elif kind==7:
                typ="string";value=shared[struct.unpack_from("<I",payload)[0]]
            rec={"cell":address(row,column),"value_type":typ,"value":value}
            if typ=="number":
                rec["raw_value"]=value
                fmt=style_formats[style] if style<len(style_formats) else ""
                if fmt:
                    rec["number_format"]=fmt
                    if is_date_format(fmt):
                        rec["value"]=from_excel(float(value),epoch).isoformat()
            if 8<=kind<=11:
                rec["cached"]=rec["value"]
            cells.append(rec)
    if merges:meta.append({"type":"merged_ranges","sheet":title,"ranges":merges,"text":", ".join(merges)})
    return cells,meta


def biff12(data):
    with ZipFile(io.BytesIO(data)) as z:
        path="xl/workbook.bin";rels=relationships(z,path)
        book=list(records(z.read(path)))
        epoch=MAC_EPOCH if any(k==0x99 and p[0]&1 for k,p in book) else WINDOWS_EPOCH
        shared=[];style_formats=[]
        for role,part in rels.values():
            if role=="sharedStrings":
                shared=[wstr(p,1)[0] for k,p in records(z.read(part)) if k==0x13]
            elif role=="styles":
                formats=dict(BUILTIN_FORMATS);inside=False
                for k,p in records(z.read(part)):
                    if k==0x2c:formats[struct.unpack_from("<H",p)[0]]=wstr(p,2)[0]
                    if k in (0x269,0x26a):inside=k==0x269
                    if inside and k==0x2f:style_formats.append(formats.get(struct.unpack_from("<H",p,2)[0],""))
        for k,p in book:
            if k!=0x9c:continue
            rid,end=wstr(p,8);title,_=wstr(p,end)
            if rid not in rels or rels[rid][0]!="worksheet":continue
            ws=rels[rid][1];cells,meta=binary_sheet(z.read(ws),title,shared,style_formats,epoch)
            for role,part in relationships(z,ws).values():
                if role!="comments":continue
                authors=[]
                for typ,raw in records(z.read(part)):
                    if typ==0x278:authors.append(wstr(raw,0)[0])
                    if typ==0x27b:author,r,_,c,_=struct.unpack_from("<IIIII",raw)
                    if typ==0x27d:
                        meta.append({"type":"comment","sheet":title,"cell":address(r,c),"author":authors[author],"text":wstr(raw,1)[0]})
            yield title,cells,meta
