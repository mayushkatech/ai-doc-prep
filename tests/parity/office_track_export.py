"""Project-local legacy encoders. Cache the exported bytes by writer version and source."""

import atexit
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from pilot import ROOT

_apps = {}
_lo_profile = None


def close_office():
    for app in _apps.values():
        app.Quit()
    _apps.clear()


atexit.register(close_office)


def libreoffice_export(data, src, dest):
    """Use a private Writer or Impress profile for the second fixture producer."""
    import shutil
    base = ROOT / ".runtime/parity"
    binary = base / "libreoffice/portable/program/soffice.com"
    if not binary.exists():
        binary = Path(shutil.which("soffice") or "")
    if not binary.is_file():
        raise FileNotFoundError("LibreOffice is required for independent Office fixture exports")
    version = subprocess.check_output([str(binary), "--version"], timeout=30)
    cache = base / "office-exports"
    cache.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(version + f"{src}-{dest}".encode() + data).hexdigest()
    target = cache / (key + "." + dest)
    global _lo_profile
    if not target.exists():
        if _lo_profile is None:
            _lo_profile = TemporaryDirectory(prefix="aidocprep-lo-")
        with TemporaryDirectory(dir=cache) as folder:
            work = Path(folder)
            source = work / ("source." + src)
            source.write_bytes(data)
            out = work / "out"
            out.mkdir()
            output = {"doc": "doc:MS Word 97", "ppt": "ppt:MS PowerPoint 97"}.get(dest, dest)
            run = subprocess.run([str(binary), "-env:UserInstallation=" + Path(_lo_profile.name).as_uri(),
                                  "--headless", "--convert-to", output, "--outdir", str(out), str(source)],
                                 check=False, capture_output=True, timeout=90)
            if run.returncode or not (out / ("source." + dest)).is_file():
                raise RuntimeError(f"LibreOffice export failed: {(run.stdout + run.stderr).decode(errors='replace')}")
            (out / ("source." + dest)).replace(target)
    return target.read_bytes()


def desktop_export(data, src, dest):
    """Export a locally authored fixture using a separate Microsoft Office process."""
    from win32com.client import DispatchEx
    types = {"doc": ("Word", 0), "docx": ("Word", 12), "odt": ("Word", 23), "rtf": ("Word", 6),
             "xls": ("Excel", 56), "xlsb": ("Excel", 50), "xlsx": ("Excel", 51),
             "ppt": ("PowerPoint", 1), "pptx": ("PowerPoint", 24), "odp": ("PowerPoint", 35)}
    name, code = types[dest]
    if name not in _apps:
        app = DispatchEx(name + ".Application")
        _apps[name] = app
        app.AutomationSecurity = 3
        app.DisplayAlerts = 1 if name == "PowerPoint" else 0
    app = _apps[name]
    key = hashlib.sha256(f"{name}-{app.Version}-{app.Build}-{src}-{dest}".encode() + data).hexdigest()
    cache = ROOT / ".runtime/parity/office-exports"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (key + "." + dest)
    if not target.exists():
        with TemporaryDirectory(dir=cache) as folder:
            source, result = Path(folder)/("source." + src), Path(folder)/("result." + dest)
            source.write_bytes(data)
            if name == "Word":
                document = app.Documents.Open(str(source), ReadOnly=True, AddToRecentFiles=False, Visible=False)
                try:
                    document.SaveAs2(str(result), FileFormat=code, AddToRecentFiles=False)
                finally:
                    document.Close(False)
            elif name == "Excel":
                book = app.Workbooks.Open(str(source), UpdateLinks=0, ReadOnly=True, AddToMru=False)
                try:
                    book.CheckCompatibility = False
                    book.SaveAs(str(result), FileFormat=code, AddToMru=False)
                finally:
                    book.Close(False)
            else:
                deck = app.Presentations.Open(str(source), ReadOnly=True, WithWindow=False)
                try:
                    deck.SaveAs(str(result), code)
                finally:
                    deck.Close()
            result.replace(target)
    return target.read_bytes()


def convert(data, src, dest, shared_strings=False):
    base = ROOT / ".runtime/parity"
    library = base / "office-tools/node_modules/xlsx"
    version = json.loads((library / "package.json").read_text())["version"]
    if version != "0.20.3":
        raise ValueError("Expected SheetJS Community Edition 0.20.3")
    if src != "xlsx" or dest not in {"xls","xlsb"}:
        raise ValueError(f"Unsupported SheetJS export {src} to {dest}")
    fingerprint = f"SheetJS-{version}-{src}-{dest}-{shared_strings}"
    key = hashlib.sha256(fingerprint.encode() + data).hexdigest()
    cache = base / "office-exports"
    cache.mkdir(parents=True,exist_ok=True)
    path = cache / (key + "." + dest)
    if path.is_file():
        return path.read_bytes()
    script = """
const [lib,src,out,format,shared] = process.argv.slice(1);
const XLSX = require(lib);
const book = XLSX.readFile(src, {cellNF:true, cellStyles:true, sheetStubs:true});
XLSX.writeFile(book, out, {bookType:format, bookSST:shared==='true', compression:true});
"""
    with TemporaryDirectory(dir=cache) as folder:
        inp,out = Path(folder)/"source.xlsx", Path(folder)/("converted."+dest)
        inp.write_bytes(data)
        subprocess.run(["node","-e",script,str(library),str(inp),str(out),dest,str(shared_strings).lower()],
                       check=True,capture_output=True,timeout=30)
        out.replace(path)
    return path.read_bytes()
