"use strict";

const PAGE_SIZE = 40;
const JSON_PREVIEW_BYTES = 50_000;
const MAX_UPLOAD_BYTES = 256 * 1024 * 1024;

const byId = id => document.getElementById(id);
let selected;
let result;
let previewHtml;
let documentFile;
let htmlFile;
let elementCount = 0;
let documentPreviewLimited = false;
let remainingElements;
let view = "document";
let version = 0;
let busy = false;
let visible = PAGE_SIZE;

function node(tag, text, style) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (style) element.className = style;
  return element;
}

function refreshControls() {
  byId("convert").disabled = !selected || busy;
  byId("download").disabled = !result;
  byId("downloadHtml").disabled = !result;
}

// AIDocPrep writes one complete element per line inside the JSON elements array.
// Keep only the records the user has opened, even for multi-gigabyte exports.
async function* readRemaining(file, alreadyShown) {
  const reader = file.stream().pipeThrough(new TextDecoderStream()).getReader();
  let fragments = [];
  let lineNumber = 0;
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done) return;
      const pieces = value.split("\n");
      for (let index = 0; index < pieces.length; index++) {
        if (lineNumber > alreadyShown) fragments.push(pieces[index]);
        if (index === pieces.length - 1) break;
        if (lineNumber++ <= alreadyShown) continue;
        const line = fragments.join("");
        fragments = [];
        if (line.startsWith("]")) return;
        yield JSON.parse(line.endsWith(",") ? line.slice(0, -1) : line);
      }
    }
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}

async function renderJsonPreview(pre, file) {
  try {
    const text = await file.slice(0, JSON_PREVIEW_BYTES).text();
    pre.textContent = file.size > JSON_PREVIEW_BYTES
      ? text + "\n… Preview truncated. Export JSON for the full result."
      : JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    pre.textContent = "The JSON preview could not be read.";
  }
}

function render() {
  const output = byId("results");
  output.replaceChildren();
  for (const button of document.querySelectorAll("[data-view]")) {
    button.setAttribute("aria-pressed", String(button.dataset.view === view));
  }
  if (!result) {
    const empty = node("div", "", "empty");
    empty.append(node("strong", "Document preview"), node("span", "Convert a file or try the sample to see its structure."));
    output.append(empty);
    return;
  }
  if (view === "document") {
    if (documentPreviewLimited) {
      const note = result.excerpt?.note || "The inline preview is limited in size.";
      output.append(node("p", note + " Both downloads include the full conversion."));
    }
    const frame = document.createElement("iframe");
    frame.setAttribute("sandbox", "");
    frame.title = "Converted document";
    frame.srcdoc = previewHtml;
    output.append(frame);
    return;
  }
  if (view === "json") {
    const pre = node("pre", "");
    output.append(pre);
    renderJsonPreview(pre, documentFile);
    return;
  }
  const records = result[view];
  for (const record of records.slice(0, visible)) {
    const article = node("article", "", "entry");
    const labels = [record.id, record.type];
    if (record.page) labels.push("Page " + record.page);
    if (record.pages?.length) labels.push("Pages " + record.pages.join(", "));
    if (record.source_path) labels.push(record.source_path.join(" / "));
    if (record.sheet) labels.push(record.sheet + (record.row ? " · row " + record.row : ""));
    if (record.slide) labels.push("Slide " + record.slide);
    if (record.part) labels.push(record.part);
    if (record.method) labels.push(record.method.toUpperCase());
    if (record.headings?.length) labels.push(record.headings.join(" / "));
    article.append(node("div", labels.join(" · "), "meta"));
    if (record === result.excerpt) article.append(node("p", record.note));
    if (record.type === "table") {
      const wrapper = node("div", "", "tablewrap");
      const grid = document.createElement("table");
      if (record.cells) {
        const header = grid.createTHead().insertRow();
        for (const cell of record.cells.slice(0, 30)) {
          const th = node("th", cell.cell);
          th.scope = "col";
          header.append(th);
        }
      }
      for (const row of record.rows.slice(0, 50)) {
        const tr = grid.insertRow();
        for (const cell of row.slice(0, 30)) tr.insertCell().textContent = cell;
      }
      wrapper.append(grid);
      article.append(wrapper);
      if (record.rows.length > 50 || record.rows.some(row => row.length > 30)) {
        article.append(node("p", "Table preview limited to 50 rows and 30 columns. Export JSON for the full table."));
      }
    } else article.append(node("p", record.text, record.type));
    const metadata = Object.fromEntries(Object.entries(record).filter(
      ([key]) => !["id", "text", "rows", "type"].includes(key)
    ));
    if (record === result.excerpt) {
      const load = node("button", record.type === "table" ? "Expand table preview" : "Load full element");
      load.onclick = async () => {
        const current = version;
        load.disabled = true;
        const reader = readRemaining(documentFile, 0);
        try {
          const entry = await reader.next();
          if (current !== version) return;
          if (entry.done || entry.value.id !== record.id) throw new Error("Unable to read the full element.");
          records[0] = entry.value;
          render();
        } catch (error) {
          if (current === version) byId("status").textContent = error.message;
        } finally {
          await reader.return();
          load.disabled = false;
        }
      };
      article.append(load);
    } else if (Object.keys(metadata).length) {
      const details = document.createElement("details");
      details.append(node("summary", "Source details"));
      details.addEventListener("toggle", () => {
        if (details.open && details.childElementCount === 1) {
          details.append(node("pre", JSON.stringify(metadata, null, 2)));
        }
      });
      article.append(details);
    }
    output.append(article);
  }
  if (elementCount > Math.min(visible, records.length)) {
    const more = node("button", "Show more", "more");
    more.onclick = async () => {
      const current = version;
      more.disabled = true;
      try {
        const target = Math.min(visible + PAGE_SIZE, elementCount);
        while (records.length < target) {
          const entry = await remainingElements.next();
          if (current !== version) return;
          if (entry.done) break;
          records.push(entry.value);
        }
        visible += PAGE_SIZE;
        render();
      } catch (error) {
        if (current === version) byId("status").textContent = error.message;
      } finally { more.disabled = false; }
    };
    output.append(more);
  }
}

function clearResult() {
  result = null;
  remainingElements?.return();
  remainingElements = null;
  documentFile = htmlFile = previewHtml = null;
}

function select(file) {
  if (!file) return;
  version++;
  selected = file;
  busy = false;
  clearResult();
  byId("filename").textContent = file.name;
  byId("status").textContent = "";
  refreshControls();
  render();
}

async function convert() {
  if (!selected || busy) return;
  const current = ++version;
  busy = true;
  clearResult();
  refreshControls();
  render();
  byId("status").textContent = "Converting " + selected.name + "…";
  try {
    if (selected.size > MAX_UPLOAD_BYTES) throw new Error("Choose a file up to 256 MB.");
    const params = new URLSearchParams({name: selected.name});
    const res = await fetch("/api/workspace?" + params, {
      method: "POST", headers: {"Content-Type": "application/octet-stream"}, body: selected
    });
    if (!res.ok) {
      if (res.status === 404) throw new Error("This server is running an older AIDocPrep parser. Open the updated AIDocPrep server to convert this file.");
      const error = await res.json();
      throw new Error([error.format?.toUpperCase(), error.code, error.error || "Conversion failed."].filter(Boolean).join(" · "));
    }
    const files = await res.formData();
    const preview = files.get("preview");
    const documentExport = files.get("document");
    const htmlExport = files.get("html");
    if (![preview, documentExport, htmlExport].every(part => part instanceof Blob)) {
      throw new Error("The server returned an incomplete conversion.");
    }
    const {document_html, element_count, ...data} = JSON.parse(await preview.text());
    if (current !== version) return;
    if (!Array.isArray(data.elements) || !Array.isArray(data.warnings) ||
        typeof data.format !== "string" || typeof document_html !== "string" ||
        !Number.isSafeInteger(element_count) || element_count < data.elements.length) {
      throw new Error("The server returned an invalid conversion preview.");
    }
    result = data;
    documentFile = documentExport;
    htmlFile = htmlExport;
    elementCount = element_count;
    documentPreviewLimited = data.elements.length < elementCount;
    if (data.excerpt) data.elements.push(data.excerpt);
    remainingElements = readRemaining(documentFile, data.elements.length);
    previewHtml = document_html;
    visible = PAGE_SIZE;
    byId("status").textContent = [data.format.toUpperCase() + " · " + data.parser + " · " + (data.status === "partial" ? "Partial extraction" : "Complete"), elementCount + (elementCount === 1 ? " element" : " elements"), ...data.warnings].join("\n");
  } catch (error) {
    if (current === version) byId("status").textContent = error.message;
  } finally {
    if (current === version) { busy = false; refreshControls(); render(); }
  }
}

byId("file").onchange = event => select(event.target.files[0]);
byId("drop").ondragover = event => { event.preventDefault(); byId("drop").classList.add("over"); };
byId("drop").ondragleave = () => byId("drop").classList.remove("over");
byId("drop").ondrop = event => {
  event.preventDefault();
  byId("drop").classList.remove("over");
  select(event.dataTransfer.files[0]);
};
byId("convert").onclick = convert;
byId("sample").onclick = async () => {
  const current = version;
  try {
    const response = await fetch("/samples/payment-terms.docx");
    if (!response.ok) throw new Error("The sample could not be loaded.");
    const data = await response.blob();
    if (version !== current) return;
    select(new File([data], "payment-terms.docx"));
    view = "document";
    await convert();
  } catch (error) {
    if (version === current) byId("status").textContent = error.message;
  }
};
for (const button of document.querySelectorAll("[data-view]")) {
  button.onclick = () => { view = button.dataset.view; visible = PAGE_SIZE; render(); };
}
function download(file, extension) {
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = result.source + extension;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
byId("download").onclick = () => download(documentFile, ".json");
byId("downloadHtml").onclick = () => download(htmlFile, ".html");
render();
