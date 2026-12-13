"""Source-labelled spreadsheet fixtures built from explicit workbook coordinates."""

from collections import defaultdict
from datetime import date, datetime
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import xlsxwriter
from bs4 import BeautifulSoup
from fixtures import Case, archive
from interactions import build as interact
from office_track_export import convert as office_export
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.utils.cell import coordinate_to_tuple, get_column_letter
from pilot import CTYPE, MAIN, OFFICE, PKG, stable_package

PREFIX = "urn:oasis:names:tc:opendocument:xmlns:"
NS = {k: PREFIX + v + ":1.0" for k,v in
      {"office":"office","text":"text","table":"table","style":"style","manifest":"manifest","number":"datastyle","form":"form"}.items()}
NS.update(dc="http://purl.org/dc/elements/1.1/", fo=PREFIX+"xsl-fo-compatible:1.0")
ODS_MIME = "application/vnd.oasis.opendocument.spreadsheet"
ACCOUNT = '#,##0;(#,##0)'


def node(parent, name, **attrs):
    def qn(s):
        p, local = s.split(":")
        return f"{{{NS[p]}}}{local}"
    return ET.SubElement(parent,qn(name),{qn(k):str(v) for k,v in attrs.items()})


class Grid:
    def __init__(self):
        self.sheets = {}
        self.merges = defaultdict(list)

    def cell(self, sheet, row, column, value, **props):
        address = get_column_letter(column) + str(row)
        self.sheets.setdefault(sheet, {})[address] = {"value": value, **props}

    def facts(self, fmt):
        facts, notes = [], []
        for sheet, cells in self.sheets.items():
            for addr, props in sorted(cells.items(), key=lambda kv:coordinate_to_tuple(kv[0])):
                value = props["value"]
                if value is not None:
                    display = props.get("display", str(value)) if fmt == "ODS" else str(value)
                    expected = {"sheet":sheet,"cell":addr,"value":display}
                    if isinstance(value,date):
                        expected["value"] = value.isoformat() if fmt=="ODS" else datetime.combine(value,datetime.min.time()).isoformat()
                    if "typed" in props:
                        expected["value_type"] = props["typed"].get(fmt, props["typed"].get("XLSX"))
                    if "display" in props and isinstance(value,int):
                        if fmt == "ODS":
                            expected["cached"] = str(value)
                        else:
                            expected["number_format"] = props["format"]
                    facts.append(expected)
                if "note" in props:
                    notes.append([sheet,addr,"Ledger editor",props["note"]])
        return {"cells": facts, "merges": dict(self.merges), "notes": notes}


def xlsx(grid, alternate):
    out = BytesIO()
    if alternate:
        wb = xlsxwriter.Workbook(out, {"in_memory":True, "strings_to_numbers":False})
        formats = {}
        for title, data in grid.sheets.items():
            ws = wb.add_worksheet(title)
            for region in grid.merges.get(title,[]):
                ws.merge_range(region,"")
            for addr, p in data.items():
                value = p["value"]
                numfmt = p.get("format","yyyy-mm-dd" if isinstance(value,date) else "General")
                if numfmt not in formats:
                    formats[numfmt] = wb.add_format({"num_format":numfmt})
                ws.write(addr, value, formats[numfmt])
                if "note" in p:
                    ws.write_comment(addr,p["note"],{"author":"Ledger editor"})
        wb.close()
    else:
        wb = Workbook()
        wb.remove(wb.active)
        for title, data in grid.sheets.items():
            ws = wb.create_sheet(title)
            for addr,p in data.items():
                cell = ws[addr]
                cell.value = p["value"]
                if "format" in p:
                    cell.number_format = p["format"]
                if "note" in p:
                    cell.comment = Comment(p["note"],"Ledger editor")
            for region in grid.merges.get(title,[]):
                ws.merge_cells(region)
        wb.save(out)
    return stable_package(out.getvalue())


def ods(grid, alternate):
    from odf.opendocument import load
    root = ET.Element("{{{}}}document-content".format(NS["office"]), {"{{{}}}version".format(NS["office"]):"1.3"})
    book = node(node(root,"office:body"),"office:spreadsheet")
    for title,data in grid.sheets.items():
        sheet = node(book,"table:table", **{"table:name":title})
        rows = defaultdict(dict)
        for addr,p in data.items():
            r,c = coordinate_to_tuple(addr)
            rows[r][c] = p
        for span in grid.merges.get(title,[]):
            first,last = span.split(":")
            r,c = coordinate_to_tuple(first)
            rr,cc = coordinate_to_tuple(last)
            rows[r][c] = dict(rows[r][c], span=(rr-r+1,cc-c+1))
            for i in range(r,rr+1):
                for j in range(c,cc+1):
                    if (i,j)!=(r,c):
                        rows[i][j] = {"covered":True}
        prior = 0
        for r, values in sorted(rows.items()):
            if r > prior+1:
                node(sheet,"table:table-row", **{"table:number-rows-repeated":r-prior-1})
            row = node(sheet,"table:table-row")
            prior,prev = r,0
            for col, p in sorted(values.items()):
                if col > prev+1:
                    node(row,"table:table-cell", **{"table:number-columns-repeated":col-prev-1})
                prev = col
                if "covered" in p:
                    node(row,"table:covered-table-cell")
                    continue
                value = p["value"]
                attrs = {}
                if value is not None:
                    if isinstance(value,date):
                        attrs = {"office:value-type":"date","office:date-value":value.isoformat()}
                    elif isinstance(value,int):
                        attrs = {"office:value-type":"float","office:value":str(value)}
                    else:
                        attrs = {"office:value-type":"string"}
                if "span" in p:
                    nr,nc = p["span"]
                    attrs.update({"table:number-rows-spanned":nr,"table:number-columns-spanned":nc})
                cell = node(row,"table:table-cell", **attrs)
                if value is not None:
                    body = node(cell,"text:p")
                    lines = p.get("display",str(value)).split("\n")
                    body.text = lines[0]
                    for line in lines[1:]:
                        node(body,"text:line-break").tail = line
                if "note" in p:
                    note = node(cell,"office:annotation")
                    node(note,"dc:creator").text = "Ledger editor"
                    node(note,"dc:date").text = "2020-01-01T00:00:00"
                    node(note,"text:p").text = p["note"]
    manifest = ET.Element("{{{}}}manifest".format(NS["manifest"]))
    for path,mime in [("/",ODS_MIME),("content.xml","text/xml")]:
        node(manifest,"manifest:file-entry",**{"manifest:full-path":path,"manifest:media-type":mime})
    data = archive([("mimetype",ODS_MIME.encode(),ZIP_STORED),("content.xml",ET.tostring(root,encoding="utf-8",xml_declaration=True),ZIP_DEFLATED),
                    ("META-INF/manifest.xml",ET.tostring(manifest),ZIP_DEFLATED)])
    if alternate:
        doc, out = load(BytesIO(data)), BytesIO()
        doc.save(out)
        with ZipFile(BytesIO(out.getvalue())) as z:
            data = archive([(n,z.read(n),z.getinfo(n).compress_type) for n in z.namelist()])
    return data


def structural(group, units):
    grid = Grid()
    n = 1
    for ix,(feature,label) in enumerate(units,1):
        page = "Ledger"
        if group in {11,17}:
            page = f"Z{ix:03}"
        if not feature:
            if group in {11,17}:
                # Keep long anchor sequences in one tab immediately before the target.
                page = "Anchors" + str(ix) if not label.startswith("Anchor ") else "Anchors"
            grid.cell(page, n, 1,label)
            n += 1
        elif group == 10:
            grid.cell(page, n, 1,"Left " + label); grid.cell(page, n, 4,"Right " + label); n+=1
        elif group in {11,17}:
            for base,amount in [("Z",int(label[-2:])),("A",int(label[-2:])+3)]:
                page = f"{base}{ix:03}"
                grid.cell(page,1,1,"Total"); grid.cell(page,1,2,amount)
            n+=1
        elif group == 12:
            grid.cell(page, n, 1,label); grid.cell(page, n, 2,"0007",typed={"XLSX":"string","ODS":"string"}); grid.cell(page, n, 3,7,typed={"XLSX":"number","ODS":"float"}); n+=1
        elif group == 13:
            grid.cell(page, n, 1,label); grid.merges[page].append(f"A{n}:C{n}")
            for j,value in enumerate(("West","Middle","East"),1): grid.cell(page, n + 1, j,value)
            n+=2
        elif group == 14:
            grid.cell(page, n, 1,label); grid.cell(page, n, 3,0,typed={"XLSX":"number","ODS":"float"}); grid.cell(page, n, 4,"-"); n+=1
        elif group == 15:
            grid.cell(page, n, 1,label); grid.cell(page, n + 3, 1,label); n+=4
        elif group == 16:
            amount=int(label[-2:]); grid.cell(page, n, 1,label); grid.cell(page, n, 2,-amount,display=f"({amount})",format=ACCOUNT); n+=1
        elif group == 18:
            grid.cell(page, n, 1,"First " + label + "\nSecond " + label); n+=1
        else:
            grid.cell(page, n, 1,"North " + label); grid.cell(page, n, 2,17); grid.cell(page, n + 3, 3,"South " + label); grid.cell(page, n + 3, 4,28); grid.cell(page, n + 5, 1,"Note " + label); n+=6
    return grid


def ids():
    current = {f"{fmt}-{n:03}" for fmt in ("ODS","XLSX") for n in (*range(1,161),*range(177,185))
            if not (fmt=="XLSX" and n in (1,9,17,25,33,81,89,177))}
    return current | {f"{fmt}-{n:03}" for fmt in ("XLS","XLSB") for n in (*range(81,177),*range(179,185),191,192)} | {"XLS-178", "XLSB-177"}


def legacy_encoder(grid, fmt, alternate):
    if fmt=="XLS" and alternate:
        import xlwt
        book=xlwt.Workbook()
        for title,cells in grid.sheets.items():
            sheet=book.add_sheet(title)
            for addr,p in cells.items():
                r,c=coordinate_to_tuple(addr)
                style=xlwt.XFStyle()
                style.num_format_str=p.get("format","YYYY-MM-DD" if isinstance(p["value"],date) else "General")
                sheet.write(r-1,c-1,p["value"],style)
            for span in grid.merges.get(title,[]):
                a,b=span.split(":");r,c=coordinate_to_tuple(a);rr,cc=coordinate_to_tuple(b)
                sheet.merge(r-1,rr-1,c-1,cc-1)
        out=BytesIO(); book.save(out)
        return out.getvalue()
    return office_export(xlsx(grid,alternate),"xlsx",fmt.lower(),shared_strings=alternate)


def build(key):
    fmt,num=key.split("-"); n=int(num)
    encoder = (lambda g,alt:legacy_encoder(g,fmt,alt)) if fmt in {"XLS","XLSB"} else ods if fmt=="ODS" else xlsx
    def writer(units,alternate=False):
        if n <= 80:
            return native(key,units,alternate)
        grid = structural((n-1)//8,units)
        return Case(key,encoder(grid,alternate),"office-grid",grid.facts(fmt))
    if n<=160:
        return interact(key,writer)
    if 161<=n<=176 or n in (191,192):
        from dataclasses import replace

        from fixtures import PairedCase
        from literals import FIELDS
        def labelled(rows):
            g=Grid()
            for i, (a,b) in enumerate(rows,1):
                g.cell("Ledger",i,1,a); g.cell("Ledger",i,2,b)
            return Case(key,encoder(g,False),"office-grid",g.facts(fmt))
        if n==191:
            return PairedCase(key,{t:replace(labelled([("Entry",s)]),filename="ledger."+fmt.lower()) for t,s in [("first","North 47"),("second","South 58")]})
        if n==192:
            doc=labelled([(f"Key-{i:03}",f"Value-{i:03}") for i in range(1,126)])
            return PairedCase(key,{"canonical":doc,"preview":replace(doc,endpoint="convert")})
        return labelled(FIELDS[n])
    if n==177:
        if fmt == "XLSB":
            from api_cases import native_payload
            with ZipFile(BytesIO(native_payload("xlsb"))) as package:
                entries = [(p.filename, package.read(p), p.compress_type) for p in package.infolist()
                           if p.filename != "xl/workbook.bin"]
            return Case(key, archive(entries), "error", [422, "damaged"], "failed")
        m = f'<manifest:manifest xmlns:manifest="{NS["manifest"]}"><manifest:file-entry manifest:full-path="content.xml"><manifest:encryption-data/></manifest:file-entry></manifest:manifest>'.encode()
        return Case(key,archive([("mimetype",ODS_MIME.encode(),0),("META-INF/manifest.xml",m,8)]),"error",[422,"encrypted"],"failed")
    g = Grid()
    def c(r,col,val,**p): g.cell("Ledger",r,col,val,**p)
    if n==178:
        if fmt=="ODS": c(1,1,"Left"); c(1,28,"Beyond Z")
        elif fmt=="XLS": g.cell("North",1,1,0); g.cell("South",1,1,0)
        else: c(99999,1,"Below"); c(100001,2,"Above")
    elif n==179: c(10001,1,"Last")
    elif n==180:
        for j,s in enumerate(("Last","Next","End"),26): c(1,j,s)
    elif n==181: c(1,1,date(2020,1,1)); c(1,2,"43831",typed={"XLSX":"string","ODS":"string"})
    elif n==182: c(1,1,"'0047"); c(1,2,47)
    elif n==183: c(1,1,"Title"); g.merges["Ledger"].append("A1:C1"); c(2,3,"East"); c(4,1,"West")
    elif n==184: c(1,1,"Before"); c(2,3,None,note="Keep this note")
    return Case(key,encoder(g,False),"office-grid",g.facts(fmt))


def check(case,elements,reference):
    g=case.gold
    wanted = [[c["sheet"],c["cell"],c["value"]] for c in g["cells"]]
    if reference:
        got = []
        for e in elements:
            meta = e.get("metadata",{})
            dom = BeautifulSoup(meta.get("text_as_html") or "","html.parser")
            for r,tr in enumerate(dom.find_all("tr"),1):
                for col,td in enumerate(tr.find_all(["td","th"],recursive=False),1):
                    if td.get_text():
                        got.append([meta.get("page_name"),get_column_letter(col)+str(r),td.get_text()])
        res={"exact ordered sheet, address and value":got==wanted}
        if g["notes"]: res["note ownership and author"] = False if not any(e.get("type")=="Comment" for e in elements) else [[e["metadata"].get("page_name"),e["metadata"].get("cell"),e["metadata"].get("author"),e["text"]] for e in elements if e["type"]=="Comment"] == g["notes"]
        return res
    cells = [dict(c,sheet=e.get("sheet")) for e in elements for c in e.get("cells",[])]
    if case.id.split("-")[0] in {"XLS","XLSB"} and not cells:
        sheet=None
        for el in elements:
            if el["type"]=="heading":
                sheet=el["text"]
            if el["type"]=="table":
                for r,row in enumerate(el.get("rows",[]),1):
                    for j,val in enumerate(row,1):
                        if val:
                            cells.append({"sheet":sheet,"cell":get_column_letter(j)+str(r),"value":val})
    res = {"exact ordered sheet, address and value": [[c.get("sheet"),c.get("cell"),c.get("value")] for c in cells]==wanted,
           "typed cell properties":len(cells)==len(g["cells"]) and all(all(c.get(k)==v for k,v in expected.items()) for c,expected in zip(cells,g["cells"]))}
    if g["notes"]:
        notes = [[e.get("sheet"),e.get("cell"),e.get("author"),e["text"]] for e in elements if e["type"]=="comment"]
        res["note ownership and author"] = notes==g["notes"]
    if g["merges"]:
        merged = defaultdict(list)
        for e in elements:
            if e["type"]=="merged_ranges": merged[e["sheet"]].extend(e["ranges"])
            for cell in e.get("cells",[]):
                if "number-columns-spanned" in cell:
                    r,c = coordinate_to_tuple(cell["cell"])
                    end = get_column_letter(c+cell["number-columns-spanned"]-1)+str(r+cell.get("number-rows-spanned",1)-1)
                    merged[e["sheet"]].append(cell["cell"]+":"+end)
        res["merged grid coordinates"] = {k:sorted(v) for k,v in merged.items()}=={k:sorted(v) for k,v in g["merges"].items()}
    if "states" in g:
        observed = {e["sheet"]:e.get("sheet_state") for e in elements if "sheet_state" in e}
        res["worksheet visibility"] = observed == g["states"]
    if "styles" in g:
        observed = []
        for e in elements:
            for info in e.get("formatted_cells",[]):
                addr=e["cells"][info["column"]]["cell"]
                observed.append([e["sheet"],addr,[[r["text"],r.get("marks",[])] for r in info["runs"]]])
        res["rich text at cell locations"] = observed==g["styles"]
    if "controls" in g:
        res["form labels on original worksheet"] = [[e.get("sheet"),e["text"]] for e in elements if e["type"]=="form_control"]==g["controls"]
    return res


def native(key, units, alternate):
    fmt,num=key.split("-")
    g=(int(num)-1)//8
    grid=Grid()
    targets=[]
    states={}
    controls=[]
    row=1
    for seq,(target,value) in enumerate(units,1):
        sheet="Ledger"
        if not target:
            if fmt=="XLSX" and g==7:
                sheet="Anchors" if value.startswith("Anchor ") else f"Context{seq}"
            grid.cell(sheet,row,1,value)
            states[sheet]="visible"
            row+=1
            continue
        if fmt=="XLSX" and g==7:
            for place in ["First","Hidden","Last"]:
                title=f"{place}{seq}"
                grid.cell(title,1,1,value+" "+place)
                states[title]="hidden" if place=="Hidden" else "visible"
            continue
        if fmt=="XLSX" and g==8: row+=1024
        if fmt=="XLSX" and g==6: row+=6
        targets.append((row,value))
        if fmt=="XLSX":
            if g==0:
                grid.cell(sheet,row,1,"Inline "+value); grid.cell(sheet,row,2,"Shared "+value)
            elif g in {1,2}:
                grid.cell(sheet,row,1,value); grid.cell(sheet,row,2,99)
            elif g==3:
                grid.cell(sheet,row,1,value); grid.cell(sheet,row,2,date(2020,2,int(value[-1])+10),format="yyyy-mm-dd")
            elif g==4:
                grid.cell(sheet,row,1,value); grid.cell(sheet,row,2,2.125,format="[h]:mm")
            elif g==5: grid.cell(sheet,row,1,"First"+value+"Last")
            elif g==6: grid.cell(sheet,row,3,value,note="Check "+value)
            elif g==8: grid.cell(sheet,row,27,value)
            else:
                grid.cell(sheet,row,1,value); grid.cell(sheet,row,2,2); grid.cell(sheet,row,3,3)
        else:
            if g==0: grid.cell(sheet,row,1,value); grid.cell(sheet,row,8,"Right "+value)
            elif g==1: grid.cell(sheet,row,1,value); row+=5; grid.cell(sheet,row,1,"Last "+value)
            elif g==2: grid.cell(sheet,row,1,value); grid.cell(sheet,row,2,17,display="17.00",format="0.00")
            elif g==3: grid.cell(sheet,row,1,value); grid.cell(sheet,row,2,47)
            elif g==4: grid.cell(sheet,row,1,value); grid.cell(sheet,row,2,"51:00")
            elif g==5: grid.cell(sheet,row,1,value,note="Check "+value)
            elif g==6: grid.cell(sheet,row,1,"First "+value+"\nLast "+value)
            elif g==7: grid.cell(sheet,row,1,"First"+value+"Last")
            elif g==8:
                grid.cell(sheet,row,1,value); controls.append([sheet,"Action "+value])
            else:
                grid.cell(sheet,row,1,value); grid.merges[sheet].append(f"A{row}:A{row+1}")
                grid.cell(sheet,row,2,"Top "+value); row+=1; grid.cell(sheet,row,2,"Bottom "+value)
        row+=1
    gold=grid.facts(fmt)
    byaddr={c["cell"]:c for c in gold["cells"] if c["sheet"]=="Ledger"}
    if fmt=="XLSX":
        def edit(parts):
            def tag(local): return f"{{{MAIN}}}{local}"
            book=ET.fromstring(parts["xl/workbook.xml"])
            if g==7:
                for s in book.findall(".//{*}sheet"): s.set("state",states[s.get("name")])
                gold["states"]=states
            if g==3:
                prop=book.find("{*}workbookPr")
                if prop is None: prop=ET.SubElement(book,tag("workbookPr"))
                prop.set("date1904","1")
            parts["xl/workbook.xml"]=ET.tostring(book)
            ws=ET.fromstring(parts["xl/worksheets/sheet1.xml"])
            cells={c.get("r"):c for c in ws.findall(".//{*}c")}
            if g==0:
                sst=ET.fromstring(parts["xl/sharedStrings.xml"]) if "xl/sharedStrings.xml" in parts else ET.Element(tag("sst"))
                rel=ET.fromstring(parts["xl/_rels/workbook.xml.rels"])
                ct=ET.fromstring(parts["[Content_Types].xml"])
                if not any(r.get("Type","").endswith("sharedStrings") for r in rel):
                    ET.SubElement(rel,f"{{{PKG}}}Relationship",Id="rIdBenchShared",Type=OFFICE+"/sharedStrings",Target="sharedStrings.xml")
                    ET.SubElement(ct,f"{{{CTYPE}}}Override",PartName="/xl/sharedStrings.xml",ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml")
                parts["xl/_rels/workbook.xml.rels"]=ET.tostring(rel); parts["[Content_Types].xml"]=ET.tostring(ct)
            for ri,val in targets:
                a,b="A"+str(ri),"B"+str(ri)
                if g==0:
                    for addr in (a,b):
                        cell=cells[addr]
                        for old in list(cell):cell.remove(old)
                    cells[a].set("t","inlineStr"); ET.SubElement(ET.SubElement(cells[a],tag("is")),tag("t")).text="Inline "+val
                    cells[b].set("t","s"); ET.SubElement(cells[b],tag("v")).text=str(len(sst))
                    ET.SubElement(ET.SubElement(sst,tag("si")),tag("t")).text="Shared "+val
                elif g in {1,2,9}:
                    cols=["B","C"] if g==9 else ["B"]
                    for j,col in enumerate(cols):
                        addr=f"{col}{ri}"; cell=cells[addr]
                        for old in list(cell):cell.remove(old)
                        formula=ET.SubElement(cell,tag("f"))
                        formula.text=f"1+{val[-2:]}" if g!=9 else (f"A{ri}+1" if j==0 else None)
                        if g==9:
                            formula.set("t","shared"); formula.set("si",str(ri))
                            if j==0: formula.set("ref",f"B{ri}:C{ri}")
                        raw=None if g==2 else (str(j+2) if g==9 else "99")
                        if raw is not None: ET.SubElement(cell,tag("v")).text=raw
                        byaddr[addr].update(value=raw,formula=formula.text,cached=raw,formula_attributes=dict(formula.attrib))
                elif g==3:
                    nodeval=cells[b].find("{*}v"); nodeval.text=str(int(nodeval.text)-1462)
                elif g==4: byaddr[b].update(value="2 days, 3:00:00",duration_seconds=183600)
                elif g==5:
                    cell=cells[a]
                    for old in list(cell):cell.remove(old)
                    cell.set("t","inlineStr"); s=ET.SubElement(cell,tag("is"))
                    for text_,strike in [("First",False),(val,True),("Last",False)]:
                        r=ET.SubElement(s,tag("r"))
                        if strike: ET.SubElement(ET.SubElement(r,tag("rPr")),tag("strike"))
                        ET.SubElement(r,tag("t")).text=text_
                    gold.setdefault("styles",[]).append(["Ledger",a,[["First",[]],[val,["strikethrough"]],["Last",[]]]])
                elif g==8: ws.find("{*}dimension").set("ref","A1:A1")
            if g==0:
                sst.set("uniqueCount",str(len(sst))); sst.attrib.pop("count",None)
                parts["xl/sharedStrings.xml"]=ET.tostring(sst)
            parts["xl/worksheets/sheet1.xml"]=ET.tostring(ws)
        data=stable_package(xlsx(grid,alternate),edit)
    else:
        data=ods(grid,False)
        with ZipFile(BytesIO(data)) as z: parts={s:z.read(s) for s in z.namelist()}
        root=ET.fromstring(parts["content.xml"])
        tab=root.find(".//{*}table")
        expanded={}
        r=1
        for tr in tab.findall("{*}table-row"):
            expanded[r]=tr
            r+=int(tr.get("{{{}}}number-rows-repeated".format(NS["table"]),1))
        if g==7:
            styles=node(root,"office:automatic-styles")
            style=node(styles,"style:style",**{"style:name":"Marked","style:family":"text"})
            node(style,"style:text-properties",**{"fo:font-weight":"bold"})
        for ri,val in targets:
            row=expanded[ri]; cells=list(row)
            if g==2:
                byaddr[f"B{ri}"].pop("number_format",None)
            elif g==3:
                cells[1].set("{{{}}}formula".format(NS["table"]),"of:=40+7")
                byaddr[f"B{ri}"].update(formula="of:=40+7",cached="47")
            elif g==4:
                cells[1].set("{{{}}}value-type".format(NS["office"]),"time")
                cells[1].set("{{{}}}time-value".format(NS["office"]),"PT51H")
                byaddr[f"B{ri}"].update(value_type="time",cached="PT51H")
            elif g==6:
                cell=cells[0]
                for p in list(cell):cell.remove(p)
                node(cell,"text:p").text="First "+val; node(cell,"text:p").text="Last "+val
            elif g==7:
                para=cells[0].find("{*}p"); para.text="First"
                span=node(para,"text:span",**{"text:style-name":"Marked"}); span.text=val; span.tail="Last"
                gold.setdefault("styles",[]).append(["Ledger",f"A{ri}",[["First",[]],[val,["bold"]],["Last",[]]]])
            elif g==8:
                forms=tab.find("{*}forms")
                if forms is None: forms=node(tab,"office:forms")
                form=node(forms,"form:form",**{"form:name":val}); node(form,"form:button",**{"form:label":"Action "+val,"form:name":val})
                gold["controls"]=controls
        parts["content.xml"]=ET.tostring(root,encoding="utf-8",xml_declaration=True)
        data=archive([(s,v,0 if s=="mimetype" else 8) for s,v in parts.items()])
        if alternate:
            from odf.opendocument import load
            doc=load(BytesIO(data)); out=BytesIO();doc.save(out)
            with ZipFile(BytesIO(out.getvalue())) as z: data=archive([(s,z.read(s),z.getinfo(s).compress_type) for s in z.namelist()])
    return Case(key,data,"office-grid",gold)
