"""Frozen external specimens. Labels are read from source before either benchmark parser."""
import hashlib
import json
import re
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from bs4 import BeautifulSoup
from fixtures import Case

ROOT=Path(__file__).resolve().parents[2]
MANIFEST=Path(__file__).with_name("markup_holdout_sources.json")


def a(text,role=None,**fields):
    return {"text":text,**({"type":role} if role else {}),**fields}


# Position is always measured against the original source or an authored
# ordered list, including when the source embeds a second order in an example.
LABELS={
 "HTML-193":[a("Button Pattern","heading",level=1,first=True)],
 "HTML-194":[a("WAI-ARIA Roles, States, and Properties","heading"),a("The widget has a role of alert.","paragraph",last=True)],
 "HTML-195":[a("Keyboard Interaction","heading"),a("Note","heading",level=3),
             a("WAI-ARIA Roles, States, and Properties","heading"),a("Note","heading",level=3)],
 "HTML-196":[a("CSS: slider-temperature.css","list_item",href="css/slider-temperature.css")],
 "HTML-197":[a(t,"list_item",contains=True) for t in ["Understanding fundamental principles of focus movement conventions","Maintaining visible focus, predictable focus movement","Managing movement of keyboard focus between components","Managing movement of keyboard focus inside components","Determining when to make disabled interactive elements focusable."]],
 "HTML-198":[a("Grouped Carousel Elements","heading"),a('The group containing the picker controls has an accessible label provided by the value of aria-label that identifies the purpose of the controls, e.g., "Choose slide to display."', "list_item")],
 "HTML-199":[a('aria-valuemax="10"',"table",cell=True),a('aria-valuemin="0"',"table",cell=True)],
 "HTML-200":[a("When checked, the checkbox element has state aria-checked set to true.","list_item",
               href="#aria-checked",inline_code="true")],
 "MD-193":[a("Summary","heading",level=1),a("Pandoc provides an interface for users to write programs (known as filters) which act on pandoc’s AST.","paragraph")],
 "MD-194":[a("Library of babel","heading"),a("The library of babel translates between various programming languages. This is out-of-scope for pandoc. Use Emacs to run code, then feed the resulting org file to pandoc.","paragraph",last=True)],
 "MD-195":[a("Use the --webtex option, which will use a web service to convert the TeX to an image.","list_item"),a("Use the --gladtex option to convert maths into SVG images on your local machine.","list_item")],
 "MD-196":[a('local doc = pandoc.read(readable, "html", PANDOC_READER_OPTIONS)',"code",contains=True)],
 "MD-197":[a("Step 1: Install pandoc","heading"),a("Step 2: Open a terminal","heading"),a("Step 3: Changing directories","heading"),a("Step 4: Using pandoc as a filter","heading"),a("Step 5: Text editor basics","heading")],
 "MD-198":[a("Contributing","heading"),a("detailed contributing documentation","paragraph",contains=True,href="https://palletsprojects.com/contributing/")],
 "MD-199":[a("This interface was introduced in pandoc 2.17.2, with ByteString writers becoming available in pandoc 3.0.","paragraph",contains=True)],
 "MD-200":[a("if ! has nix_direnv_version || ! nix_direnv_version 2.2.1; then","code",contains=True),a("This uses nix-direnv for caching. See its web page for further help.","paragraph",href="https://github.com/nix-community/nix-direnv")],
 "RST-193":[a("Abstract","heading"),a("Long time Pythoneer Tim Peters succinctly channels the BDFL's guiding principles for Python's design into 20 aphorisms, only 19 of which have been written down.","paragraph")],
 "RST-194":[a("Copyright","heading"),a("This document has been placed in the public domain.","paragraph",last=True)],
 "RST-195":[a("Naming Conventions","heading"),a("Descriptive: Naming Styles","heading"),a("Prescriptive: Naming Conventions","heading")],
 "RST-196":[a("Created: 22-Aug-2001",contains=True)],
 "RST-197":[a(t,"list_item",contains=True) for t in ["You should have excellent unit tests with close to full coverage.","Port your project to Python 2.6.","Turn on the Py3k warnings mode.","Test and edit until no warnings remain.","Use the 2to3 tool to convert this source code to 3.0 syntax."]],
 "RST-198":[a("documented in",contains=True),a("http://docs.python.org/reference/expressions.html#list-displays",contains=True)],
 "RST-199":[a(">>> value = decimal.Decimal('12.34567')","code",contains=True),a("'result: 12.35'","code",contains=True)],
 "RST-200":[a("Abstract","heading"),a("This is a proposal for creating a way to assign to variables within an expression using the notation NAME := expr.","paragraph",inline_code="NAME := expr")],
 "ORG-193":[a("This is a distribution of Org Mode, a major mode for keeping notes, authoring documents, computational notebooks, literate programming, maintaining to-do lists, planning projects, and more — in a fast and effective plain text system.","paragraph",first=True)],
 "ORG-194":[a("Just send an email to the list explaining which file and your motivations.","paragraph"),a("See what is the role of a maintainer.","paragraph",last=True)],
 "ORG-195":[a("concept index, for general concepts",contains=True),a("function index, for function and function-like names",contains=True)],
 "ORG-196":[a("overwriting a file-wide property","heading",property=["header-args",":var foo=7"])],
 "ORG-197":[a(t,"list_item",contains=True) for t in ["Make sure that no profiler is currently active:","Start a new CPU profiler session:","Use Emacs as usual, performing the actions that are deemed slow.","Display and examine the recorded performance statistics:","If you need further help, you can share the statistics data."]],
 "ORG-198":[a("H3.1","heading",property=["id","abcd12345"])],
 "ORG-199":[a("Test Agenda","heading"),a("<2017-03-10 Fri>"),a("test agenda","heading"),a("SCHEDULED: <2017-07-19 Wed>")],
 "ORG-200":[a("Plain links","heading"),a("Org mode website","list_item",href="https://orgmode.org")],
 "RTF-193":[a("Duck: cat:","paragraph",first=True,part="body")],
 "RTF-194":[a("three","paragraph"),a("four","paragraph",last=True)],
 "RTF-195":[a("bold italic","paragraph"),a("italic bold","paragraph")],
 "RTF-196":[a("Blackening Spice.doc","paragraph",contains=True)],
 "RTF-197":[a(s,"list_item",contains=True) for s in ("one","two","three","first","second","third")],
 "RTF-198":[a("Here is some text.","paragraph"),a("Here is a comment",part="annotation",contains=True)],
 "RTF-199":[a("1. one",contains=True),a("2. two",contains=True)],
 "RTF-200":[a("Microsoft® Office Outlook® 2003!",contains=True),a("frequently asked questions",contains=True,marked="underline")],
 "EPUB-193":[a("Hefty Water","heading",part="EPUB/heftywater.xhtml",first=True)],
 "EPUB-194":[a("In many trees, the arrangement of the branches optimizes exposure of the leaves to sunlight.","paragraph",contains=True,part="EPUB/c2.xhtml"),a("A spruce seedling does not fit the definition of a tree, but all spruces are trees.","paragraph",contains=True,last=True,part="EPUB/c2.xhtml")],
 "EPUB-195":[a("I. THE BURIAL OF THE DEAD","heading",level=2),a('NOTES ON "THE WASTE LAND"',"heading",level=2),a("I. THE BURIAL OF THE DEAD","heading",level=3)],
 "EPUB-196":[a("190 A FOUR-LEAVED CLOVER","list_item",href="s04.xhtml#pgepubid00503",part="EPUB/nav.xhtml")],
 "EPUB-197":[a(t,"heading",part="EPUB/xhtml/"+p+".xhtml") for t,p in [("The Voyage of Life","0-intro"),("Childhood","1a-childhood-text"),("Youth","2a-youth-text"),("Manhood","3a-manhood-text"),("Old Age","4a-oldage-text")]],
 "EPUB-198":[a("14 President of Senate.","paragraph",part="EPUB/georgia.xhtml"),a("15 Provisional.","paragraph",part="EPUB/georgia.xhtml")],
 "EPUB-199":[a("EPUB 3 Changes from EPUB 2.0.1",contains=True,part="EPUB/xhtml/epub30-changes.xhtml")],
 "EPUB-200":[a("[1]",contains=True,href="xnotes.xhtml#n.0001.1.r",part="OEBPS/0001.xhtml"),a("iBooksMath1.png",contains=True,part="OEBPS/0001.xhtml")],
}


def build(key):
    info=json.loads(MANIFEST.read_text())[key]
    directory=ROOT/".runtime/parity/markup-holdouts"
    directory.mkdir(parents=True,exist_ok=True)
    fmt=key.split("-")[0].lower()
    path=directory/f"{key}.{fmt}"
    data=path.read_bytes() if path.exists() else urlopen(Request(info["url"],headers={"User-Agent":"AIDocPrep qualification"}),timeout=60).read()
    if hashlib.sha256(data).hexdigest()!= info["sha256"]:
        raise ValueError("Holdout checksum mismatch: "+key)
    if not path.exists():
        path.write_bytes(data)
    gold={"specimen":info,"anchors":LABELS[key],"boundary":key[-3:]}
    if key.endswith("-200"):
        gold["conditions"]={"HTML":[97,105],"MD":[105,113],"ORG":[41,105],"RST":[73,97],
                            "RTF":[1,41],"EPUB":[25,33]}[fmt.upper()]
    partial = key=="RTF-193"
    return Case(key,data,"markup-heldout",gold,"partial" if partial else "complete",
                "Embedded RTF pictures" if partial else "")


def check(case,elements,reference):
    roles={"Title":"heading","NarrativeText":"paragraph","Text":"paragraph","UncategorizedText":"paragraph",
           "ListItem":"list_item","Table":"table","CodeSnippet":"code"}
    observations=[]
    clean=lambda s:" ".join(s.split())
    for el in elements:
        text=clean(el.get("text",""))
        meta=el.get("metadata",{}) if reference else el
        if reference:
            links=meta.get("link_urls") or []
            level=meta.get("category_depth",-1)+1
        else:
            links=[r.get("href") for r in el.get("runs",[])]
            level=el.get("level")
        observations.append((el,text,meta,links,level))
    cursor=(-1,-1)
    result={}
    for i,anchor in enumerate(case.gold["anchors"]):
        want=clean(anchor["text"])
        matches=[]
        for idx,(el,text,meta,links,level) in enumerate(observations):
            if anchor.get("first") and idx!=0 or anchor.get("last") and idx!=len(elements)-1:
                continue
            if "type" in anchor and (roles.get(el["type"],el["type"]) if reference else el["type"])!=anchor["type"]:
                continue
            if "level" in anchor and level!=anchor["level"] or "href" in anchor and anchor["href"] not in links:
                continue
            if "part" in anchor and meta.get("part",meta.get("filename") if reference else None)!=anchor["part"]:
                continue
            if "property" in anchor:
                name, val = anchor["property"]
                stored = meta.get("properties",{}).get(name)
                if name == "id" and stored is None:
                    stored = meta.get("anchor")
                if stored != val:
                    continue
            if "inline_code" in anchor and not any("code" in r.get("marks",[]) and anchor["inline_code"] in r["text"] for r in el.get("runs",[])):
                continue
            if "marked" in anchor and not any(anchor["marked"] in r.get("marks",[]) and want in r["text"] for r in el.get("runs",[])):
                continue
            if anchor.get("cell"):
                if reference:
                    cells=BeautifulSoup(meta.get("text_as_html",""),"html.parser").find_all(["td","th"])
                    values=[clean(c.get_text()) for c in cells]
                else:
                    values=[clean(c) for row in el.get("rows",[]) for c in row]
                if want not in values:
                    continue
            elif not anchor.get("contains") and text!=want:
                continue
            for m in re.finditer(re.escape(want),text):
                pos=(idx,m.start())
                if pos>cursor:matches.append(pos)
        result[f"anchor {i+1} archived source and order"]=bool(matches)
        if matches:cursor=min(matches)
    return result
