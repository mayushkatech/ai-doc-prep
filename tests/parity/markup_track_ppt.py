"""Binary PowerPoint fixtures written with Apache POI HSLF."""
import atexit
import base64
import hashlib
import os
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

from fixtures import Case, PairedCase
from interactions import build as interact
from literals import FIELDS
from office_track_slides import check as slide_checks
from office_track_slides import feature

ROOT=Path(__file__).resolve().parents[2]
WRITER=Path(__file__).with_name("BinaryDeck.java")
CACHE=ROOT/".runtime/parity/ppt-writer"
JAR=ROOT/".runtime/tika-app-3.4.0.jar"
process=None
GROUPS=(1,4,6,7,9,10,11,12,13,14,15,16,19)


def ids():
    numbers=set(range(161,177))|{178,179,181,182,184,191,192}
    for g in GROUPS:
        numbers.update(range(g*8+1,g*8+9))
    return {f"PPT-{n:03}" for n in numbers}


def close():
    if process and process.poll() is None:
        process.stdin.close()
        process.wait(timeout=20)


def b64(s):
    return base64.b64encode(str(s).encode()).decode("ascii")


def encode(recipe):
    global process
    digest=hashlib.sha256(WRITER.read_bytes()).hexdigest()
    folder=CACHE/digest[:16]
    folder.mkdir(parents=True,exist_ok=True)
    key=hashlib.sha256(recipe.encode()).hexdigest()
    dest=folder/(key+".ppt")
    if dest.exists():
        return dest.read_bytes()
    if process is None:
        subprocess.run(["javac","-cp",str(JAR),"-d",str(folder),str(WRITER)],check=True)
        process=subprocess.Popen(["java","-Xmx512m","-Djava.awt.headless=true","-cp",str(folder)+os.pathsep+str(JAR),"BinaryDeck"],
                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf-8")
        atexit.register(close)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False, suffix=".ppt") as tmp:
        source = Path(tmp.name)
    try:
        process.stdin.write(b64(str(source))+"\t"+b64(recipe)+"\n")
        process.stdin.flush()
        message=process.stdout.readline().strip()
        if message!="OK":raise RuntimeError("HSLF writer failed: "+message)
        source.replace(dest)
        return dest.read_bytes()
    finally:
        source.unlink(missing_ok=True)


def item(kind,text,**fields):
    return {"kind":kind,"text":text,**fields}


def deck(key,slides,g,alternate=False):
    recipe=["alternate"] if alternate else []
    if g==7 or g==180:
        recipe.append("footer\t"+b64("Ledger footer"))
    arranged=list(slides)
    if g==19 and len(arranged)>1:
        # HSLFSlideShow.reorderSlide swaps two positions in the slide list.
        arranged[0], arranged[-1] = arranged[-1], arranged[0]
    for body in arranged:
        recipe.append("slide")
        for e in body:
            kind,s=e["kind"],e["text"]
            if kind=="footer":continue
            if kind=="overlay":
                recipe.append("picture\t")
                kind="p"
            if kind=="table":s="\t".join(e["rows"][0])
            if kind=="backdrop":
                kind="master-title"
            recipe.append(kind+"\t"+b64(s.replace("\n","\v") if kind=="bullet" else s))
    if g==19:recipe.append("reorder")
    return Case(key,encode("\n".join(recipe)),"markup-ppt",slides)


def build(key,n):
    g=(n-1)//8
    def writer(units,alternate=False):
        if g>=10:
            slides=feature(g,units)
        else:
            slides=[]
            for target,v in units:
                if not target: slides.append([item("p",v)])
                elif g==1: slides.append([item("p","ASCII "+v),item("p","Résumé 東 "+v)])
                elif g==4: slides.append([item("group","West "+v+"\nEast "+v)])
                elif g==6: slides.append([item("backdrop","Master guide"),item("title","Actual "+v)])
                elif g==7: slides.extend([[item("p","West "+v)],[item("p","East "+v)]])
                elif g==9: slides.append([item("p","Upper "+v+"\vLower "+v)])
        if g==7:
            slides=[body+[item("footer","Ledger footer")] for body in slides]
        return deck(key,slides,g,alternate)
    if n<161:return interact(key,writer)
    if n<=176:return deck(key,[[item("p",label+": "+value)] for label,value in FIELDS[n]],-1)
    if n in (178,192):
        slides=[[item("p",f"Passage {i:03}")] for i in range(1,131)]
        doc=deck(key,slides,-1)
        if n==178:return doc
        doc=replace(doc,filename="ledger.ppt")
        return PairedCase(key,{"canonical":doc,"preview":replace(doc,endpoint="convert")})
    if n==179:return deck(key,[[item("picture","Ledger North")]],-1)
    if n==181:return deck(key,[[item("p","West 47"),item("footer","Ledger footer")],[item("p","East 58"),item("footer","Ledger footer")]],180)
    if n==182:return deck(key,[[item("vertical","Vertical North"),item("p","Horizontal South")]],-1)
    if n==184:return deck(key,[[item("table","",rows=[["Left","","Right 47"]])]],-1)
    if n==191:return PairedCase(key,{k:replace(deck(key,[[item("p",s)]],-1),filename="ledger.ppt") for k,s in [("first","West 47"),("second","East 58")]})
    raise ValueError(key)


def check(case,elements,reference):
    slides=[]
    for body in case.gold:
        items=[]
        for entry in body:
            if entry["kind"]=="group":
                items.extend(item("p",s) for s in entry["text"].splitlines())
            elif entry["kind"]!="backdrop":
                items.append(dict(entry,text=entry["text"].replace("\v","\n")))
        slides.append(items)
    return slide_checks(replace(case,gold=slides),elements,reference)
