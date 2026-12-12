"""Notebook cells, saved outputs and attachment ownership in source order."""

import base64
import json
from io import BytesIO

from api_cases import labelled_image
from fixtures import Case
from interactions import build
from json_cases import boundary, common


def notebook_case(n):
    group, key = (n-1)//8, f"IPYNB-{n:03}"
    def writer(units, alternate=False):
        cells, facts = [], []
        metadata, warning = {}, ""
        def add(kind, source, visible=None, role=None, **attrs):
            i = len(cells)+1
            cid = f"unit-{i}"
            cell = {"cell_type":kind, "id":cid, "metadata":{}, "source":source, **attrs}
            if kind=="code":
                cell.setdefault("execution_count",None)
                cell.setdefault("outputs",[])
            cells.append(cell)
            fact = {"notebook_cell":i,"cell_id":cid,"part":"cell_source","cell_type":kind,
                    "type":role or ("code" if kind=="code" else "paragraph"),
                    "text":source if visible is None else visible}
            if "execution_count" in cell:
                fact["execution_count"]=cell["execution_count"]
            facts.append(fact)
            return cell
        def output(cell, record, visible, **fields):
            cell["outputs"].append(record)
            facts.append({"text":visible,"part":"cell_output","cell_id":cell["id"],
                          "notebook_cell":len(cells),"output_index":len(cell["outputs"]),
                          "output_type":record["output_type"], **fields})
        for target,v in units:
            if not target or group in (8,9):
                add("raw", v)
                if target and group==8:
                    metadata["archive_caption"] = "UNPRINTED DECOY"
            elif group>=10:
                for name, val in common(group,v).items():
                    if isinstance(val,dict):
                        add("raw",f"{name}.label: {val['label']}")
                    else:
                        add("raw",f"{name}: {val}")
            elif group==0:
                add("markdown","## Heading "+v,"Heading "+v,"heading")
                add("raw","Raw "+v)
                add("code","print("+repr(v)+")")
            elif group in (1,2):
                cell=add("code",v)
                value = v if group==1 else [v[:3],v[3:]+"\n","tail"]
                output(cell, {"output_type":"stream","name":"stdout","text":value},
                       v if group==1 else v+"\ntail",stream="stdout")
            elif group==3:
                cell=add("code","calculation "+v)
                stack=["Cell frame "+v, "ValueError: "+v]
                output(cell,{"output_type":"error","ename":"ValueError","evalue":v,"traceback":stack},
                       "\n".join(stack),error_name="ValueError",error_value=v)
            elif group==4:
                cell=add("code","display "+v)
                line = "Value "+v
                output(cell,{"output_type":"display_data","metadata":{},"data":{"text/html":"<p>Value <b>"+v+"</b></p>","text/plain":line}},
                       line,mime_type="text/html",bold=v)
            elif group==5:
                out=BytesIO()
                labelled_image("Ledger").save(out,format="PNG")
                cell=add("markdown",f"![{v}](attachment:panel.png)",v,
                         attachments={"panel.png":{"image/png":base64.b64encode(out.getvalue()).decode()}})
                facts.append({"notebook_cell":len(cells),"cell_id":cell["id"],"part":"cell_attachment",
                              "attachment":"panel.png","text":"Ledger","mime_type":"image/png"})
            elif group==6:
                add("raw","First "+v)
                add("code","")
                add("raw","After "+v)
            else:
                add("code","First "+v,execution_count=91)
                add("code","After "+v,execution_count=12)
        if group==9:
            doc={"nbformat":3,"nbformat_minor":0,"metadata":{},
                 "worksheets":[{"cells":[{"cell_type":"raw","source":c["source"],"metadata":{}} for c in cells],"metadata":{}}]}
            data=json.dumps(doc,indent=2 if alternate else None).encode()
            return Case(key,data,"legacy-notebook",doc)
        if alternate:
            for c in cells:
                c["source"]=c["source"].splitlines(keepends=True)
        doc={"nbformat":4,"nbformat_minor":5,"metadata":metadata,"cells":cells}
        return Case(key,json.dumps(doc,ensure_ascii=not alternate,indent=2 if alternate else None).encode(),
                    "notebook-facts",facts,"partial" if warning else "complete",warning)
    if n<=160:
        return build(key,writer)
    if n in (177,178,180):
        def raw(kind, source, i, **attrs):
            return {"cell_type":kind,"source":source,"id":f"unit-{i}","metadata":{},**attrs}
        if n==177:
            cells=[raw("markdown","Source survives",1,attachments={"scan.png":{"image/png":"invalid!"}})]
        elif n==178:
            cells=[raw("code","total = 47",1,outputs=[],execution_count=1),raw("raw",'{"amount":47}',2)]
        else:
            cells=[raw("raw","",1),raw("raw","Tail",2)]
        doc={"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":cells}
        facts=[{"cell_type":c["cell_type"],"cell_id":c["id"],"notebook_cell":i,"text":c["source"],"part":"cell_source"}
               for i,c in enumerate(cells,1)]
        return Case(key,json.dumps(doc).encode(),"notebook-facts",facts,"partial" if n==177 else "complete",
                    "attachment" if n==177 else "")
    values = ["A: Latin", "Α: Greek"] if n==179 else boundary(n)
    return writer([(False,str(v)) for v in values])


def check(case,elements):
    if case.kind=="legacy-notebook":
        expected = [(index, cell["source"]) for index, sheet in enumerate(case.gold["worksheets"], 1)
                    for cell in sheet["cells"]]
        return {"all v3 worksheets and source": [(e.get("worksheet_index"), e["text"]) for e in elements] == expected}
    def matches(e, fact):
        for k,v in fact.items():
            if k=="bold":
                if not any(r["text"]==v and "bold" in r.get("marks",[]) for r in e.get("runs",[])):
                    return False
            elif k not in e or e[k]!=v:
                return False
        return True
    return {"ordered cell IDs, source and output facts":len(case.gold)==len(elements) and
            all(matches(e,f) for e,f in zip(elements,case.gold))}
