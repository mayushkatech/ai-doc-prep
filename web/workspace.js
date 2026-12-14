"use strict";

const PAGE_SIZE = 40;
const JSON_PREVIEW_BYTES = 50_000;
const MAX_UPLOAD_BYTES = 256 * 1024 * 1024;
// The 256 KiB canonical prefix also has escaped JSON, HTML and metadata.
const MAX_EARLY_PREVIEW_BYTES = 4 * 1024 * 1024;

const byId = id => document.getElementById(id);
let selected;
let result;
let previewHtml;
let documentFile;
let htmlFile;
let markdownFile;
let elementCount = 0;
let documentPreviewLimited = false;
let remainingElements;
let view = "document";
let version = 0;
let busy = false;
let activeRequest;
let visible = PAGE_SIZE;
let reviewItems = [];
let activeReview;

function node(tag, text, style) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (style) element.className = style;
  return element;
}

async function showReaders() {
  const labels = {
    lean: "Lightweight Docker",
    readers: "Local Docker readers",
    "readers-heic": "Local Docker readers with HEIC",
    full: "Full Docker",
    python: "Local Python"
  };
  try {
    const response = await fetch("/api/capabilities");
    if (!response.ok) throw new Error();
    const {edition, formats, version, revision} = await response.json();
    if (!Object.hasOwn(labels, edition) || !Array.isArray(formats) || !formats.length ||
        typeof version !== "string" || !/^\d+\.\d+\.\d+$/.test(version)) throw new Error();
    byId("edition").textContent = labels[edition] + " · v" + version;
    byId("formats").textContent = "Available readers · " + formats.join(", ");
    byId("limits").textContent = edition === "lean"
      ? "Up to 20 MiB for these formats. Format is detected automatically."
      : "Up to 20 MiB per file. Where supported, PDF, XLSX and images can be up to 256 MiB.";
    if (edition === "lean") {
      const repo = "https://github.com/mayushkatech/ai-doc-prep";
      const tag = "docker-v" + version;
      const commit = typeof revision === "string" && /^[0-9a-f]{40}$/.test(revision) ? revision : null;
      byId("readerSource").href = repo + "/archive/" + (commit || "refs/tags/" + tag) + ".zip";
      byId("readerGuide").href = repo + "/blob/" + (commit || tag) + "/container/README.md#additional-readers-without-hevc";
      byId("readerVersion").textContent = version;
      byId("readerHelp").hidden = false;
    }
  } catch {
    // Older servers can still convert files. Avoid claiming any particular readers.
    byId("formats").textContent = "Reader list unavailable. Check your installation for supported formats.";
  }
}

function refreshControls() {
  byId("convert").disabled = !selected || busy;
  const ready = !busy && documentFile && htmlFile && markdownFile;
  byId("download").disabled = !ready;
  byId("downloadHtml").disabled = !ready;
  byId("downloadMarkdown").disabled = !ready;
}

// One element per UTF-8 line. A Blob slice can reopen a late flag without
// retaining its element, parsing a large unflagged table or paging to it.
async function* elementLines(file, alreadyShown, reviewsOnly = false) {
  const reader = file.stream().getReader();
  const decoder = new TextDecoder();
  const key = '"ocr_review"';
  let offset = 0;
  let lineStart = 0;
  let lineNumber = 0;
  let tail = "";
  let candidate = false;
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done || file !== documentFile) return;
      let start = 0;
      while (start < value.length) {
        const end = value.indexOf(10, start);
        if (reviewsOnly && !candidate) {
          // The ASCII field name can straddle two chunks. Parse the intact
          // UTF-8 line only on a possible match, including matches inside runs.
          const part = tail + decoder.decode(value.subarray(start, end < 0 ? value.length : end));
          candidate = part.includes(key);
          tail = end < 0 ? part.slice(1 - key.length) : "";
        }
        if (end < 0) break;
        if (lineNumber++ > alreadyShown && (!reviewsOnly || candidate)) {
          yield file.slice(lineStart, offset + end);
        }
        start = end + 1;
        lineStart = offset + start;
        candidate = false;
        tail = "";
      }
      offset += value.length;
    }
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}

async function readElement(line) {
  return JSON.parse((await line.text()).replace(/,$/, ""));
}

async function* readRemaining(file, alreadyShown) {
  for await (const line of elementLines(file, alreadyShown)) yield await readElement(line);
}

function reviewEntries(record) {
  // OpenDocument projects run flags onto the element. Word image flags
  // may only be present on a run, including inside a formatted table cell.
  if (record.ocr_review?.length) return record.ocr_review;
  const entries = [];
  for (const owner of record.formatted_cells || [record]) {
    for (const run of owner.runs || []) {
      for (const word of run.ocr_review || []) {
        entries.push({...word, image: word.image || run.image, frame: word.frame || run.frame,
                      row: owner.row ?? word.row, column: owner.column ?? word.column});
      }
    }
  }
  return entries;
}

function reviewControls() {
  const count = reviewItems.length;
  const index = activeReview?.index ?? -1;
  byId("review").hidden = !count;
  byId("reviewCount").textContent = activeReview ? (index + 1) + " of " + count
    : count + (count === 1 ? " flagged word" : " flagged words");
  byId("reviewStart").hidden = !!activeReview;
  byId("reviewNav").hidden = !activeReview;
  byId("reviewPrevious").disabled = index <= 0;
  byId("reviewNext").disabled = index + 1 >= count;
}

async function indexReviews(file) {
  const items = [];
  try {
    for await (const line of elementLines(file, 0, true)) {
      const entries = reviewEntries(await readElement(line));
      if (file !== documentFile) return;
      entries.forEach((_, index) => items.push({line, index}));
    }
    if (file !== documentFile) return;
    reviewItems = items;
    reviewControls();
  } catch {
    if (file === documentFile) byId("status").textContent += "\nOCR review could not be loaded. Check the JSON export.";
  }
}

async function showReview(index) {
  const item = reviewItems[index];
  if (!item) return;
  const request = {index};
  activeReview = request;
  try {
    const record = await readElement(item.line);
    if (activeReview !== request) return;
    const entries = reviewEntries(record);
    request.record = record;
    request.word = entries[item.index];
    request.entries = entries;
    view = "elements";
    render();
  } catch {
    if (activeReview !== request) return;
    activeReview = null;
    render();
    byId("status").textContent += "\nThis OCR entry could not be read. Check the JSON export.";
  }
}

async function renderJsonPreview(pre, file) {
  try {
    const truncated = file.size > JSON_PREVIEW_BYTES;
    const bytes = await file.slice(0, JSON_PREVIEW_BYTES).arrayBuffer();
    // A streaming decoder holds back an incomplete final code point at the byte limit.
    const text = new TextDecoder("utf-8", {fatal: true}).decode(bytes, {stream: truncated});
    pre.textContent = truncated ? text : JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    pre.textContent = "The JSON preview could not be read.";
  }
}

function reviewEvidence(record, word) {
  const evidence = node("div", "");
  evidence.id = "reviewEvidence";
  const image = word.image || record.image;
  const frame = word.frame || record.frame;
  const pdf = !image && (record.source_format || result.format) === "pdf";
  const labels = [];
  if (!pdf) labels.push("Image " + (image || record.source_path?.at(-1) || result.source));
  if (frame) labels.push("Frame " + frame);
  if (word.row != null && word.column != null) {
    labels.push("Row " + word.row + ", column " + word.column + " (zero-based)");
  }
  if (word.confidence != null) labels.push("Confidence " + word.confidence + "/100");
  if (word.field) labels.push("Field " + word.field);
  if (word.field_issue) labels.push(word.field_issue.replaceAll("_", " "));
  if (word.alternative) labels.push("Alternative reading “" + word.alternative + "”");
  if (word.suggestion) labels.push("Unconfirmed suggestion “" + word.suggestion + "”");
  else if (word.suggestion_status) labels.push("Suggestion " + word.suggestion_status.replaceAll("_", " "));
  for (const reading of word.recognition_evidence || []) {
    labels.push(reading.model + " “" + reading.text + "”");
  }
  if (word.bbox) {
    labels.push("Box [" + word.bbox.join(", ") + "]" + (pdf ? " pt" : " px"));
  }
  const reason = word.reason ? word.reason.replaceAll("_", " ")
    : word.confidence < 60 ? "low confidence" : "check against the original";
  evidence.append(node("strong", reason[0].toUpperCase() + reason.slice(1)));
  if (labels.length) evidence.append(" · " + labels.join(" · "));
  return evidence;
}

function markWord(container, {word, entries}) {
  const text = container.textContent;
  if (!word.text) return;
  const matches = entries.filter(other => other.text === word.text &&
    other.row === word.row && other.column === word.column);
  // No character offsets are exported. Map duplicates in reading order only
  // when every occurrence is accounted for, never guess an unflagged match.
  const offsets = [];
  for (let pos = text.indexOf(word.text); pos >= 0; pos = text.indexOf(word.text, pos + word.text.length)) {
    offsets.push(pos);
    if (offsets.length > matches.length) return;
  }
  if (offsets.length !== matches.length) return;
  const start = offsets[matches.indexOf(word)];
  const mark = node("mark", word.text);
  container.replaceChildren(text.slice(0, start), mark, text.slice(start + word.text.length));
  return mark;
}

function focusReview(target) {
  target.tabIndex = -1;
  target.setAttribute("aria-describedby", "reviewCount reviewSource reviewEvidence");
  target.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight");
  target.onkeydown = event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    showReview(activeReview.index + (event.key === "ArrowRight" ? 1 : -1));
  };
  target.focus({preventScroll: true});
  target.scrollIntoView({block: "nearest", inline: "nearest"});
}

function onExpand(button, action) {
  button.onclick = async () => {
    // A native disabled button drops focus before the new content is ready.
    if (button.getAttribute("aria-disabled") === "true") return;
    button.setAttribute("aria-disabled", "true");
    try {
      await action();
    } catch (error) {
      if (button.isConnected) byId("status").textContent = error.message;
    } finally {
      button.removeAttribute("aria-disabled");
    }
  };
}

function focusEntry(article, position) {
  article.tabIndex = -1;
  article.setAttribute("aria-label", "Element " + position + " of " + elementCount +
    " · " + article.querySelector(".meta").textContent);
  article.focus({preventScroll: true});
  article.scrollIntoView({block: "start", inline: "nearest"});
}

function render() {
  const output = byId("results");
  output.replaceChildren();
  byId("jsonLimit").hidden = view !== "json" || !documentFile || documentFile.size <= JSON_PREVIEW_BYTES;
  reviewControls();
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
      output.append(node("p", note + (documentFile ? " Downloads include all extracted content." : "")));
    }
    const frame = document.createElement("iframe");
    frame.setAttribute("sandbox", "");
    frame.title = "Converted document";
    frame.srcdoc = previewHtml;
    output.append(frame);
    return;
  }
  if (view === "json") {
    if (!documentFile) {
      output.append(node("p", "The JSON preview will be available when the transfer finishes."));
      return;
    }
    const pre = node("pre", "");
    output.append(pre);
    renderJsonPreview(pre, documentFile);
    return;
  }
  const records = result[view];
  if (activeReview?.record) {
    appendEntries(output, [activeReview.record]);
    return;
  }
  appendEntries(output, records.slice(0, visible));
  if (elementCount > Math.min(visible, records.length)) {
    const more = node("button", "Show more", "more");
    more.disabled = !remainingElements;
    onExpand(more, async () => {
      const current = version;
      const target = Math.min(visible + PAGE_SIZE, elementCount);
      while (records.length < target) {
        const entry = await remainingElements.next();
        if (current !== version) return;
        if (entry.done) throw new Error("Unable to read the remaining elements.");
        records.push(entry.value);
        if (!more.isConnected) return;
      }
      // Preserve open source details and any focus the user moved during the read.
      const start = output.childElementCount - 1;
      const page = document.createDocumentFragment();
      appendEntries(page, records.slice(start, target));
      const first = page.firstElementChild;
      more.before(page);
      visible = target;
      if (document.activeElement === more) focusEntry(first, start + 1);
      if (visible === elementCount) more.remove();
    });
    output.append(more);
  }
}

function appendEntries(output, records) {
  const word = activeReview?.word;
  for (const record of records) {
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
    const source = node("div", labels.join(" · "), "meta");
    article.append(source);
    let target;
    let evidence;
    if (word) {
      source.id = "reviewSource";
      article.classList.add("reviewed");
      evidence = reviewEvidence(record, word);
      article.append(evidence);
    }
    if (record === result.excerpt) article.append(node("p", record.note));
    if (record.type === "table") {
      const wrapper = node("div", "", "tablewrap");
      const grid = document.createElement("table");
      // Keep the affected cell in a bounded window, even beyond 50 × 30.
      const rowStart = Math.max(0, (word?.row ?? 0) - 2);
      const columnStart = Math.max(0, (word?.column ?? 0) - 2);
      const rowEnd = rowStart + (word ? 5 : 50);
      const columnEnd = columnStart + (word ? 5 : 30);
      if (record.cells) {
        const header = grid.createTHead().insertRow();
        for (const cell of record.cells.slice(columnStart, columnEnd)) {
          const th = node("th", cell.cell);
          th.scope = "col";
          header.append(th);
        }
      }
      for (let r = rowStart; r < Math.min(rowEnd, record.rows.length); r++) {
        const tr = grid.insertRow();
        const row = record.rows[r];
        for (let c = columnStart; c < Math.min(columnEnd, row.length); c++) {
          const cell = tr.insertCell();
          cell.textContent = row[c];
          if (word && r === word.row && c === word.column) {
            cell.className = "affected";
            target = markWord(cell, activeReview) || cell;
          }
        }
      }
      wrapper.append(grid);
      article.append(wrapper);
      if (!word && (record.rows.length > 50 || record.rows.some(row => row.length > 30))) {
        article.append(node("p", "Table preview limited to 50 rows and 30 columns. Export JSON for the full table."));
      }
    } else {
      const paragraph = node("p", record.text, record.type);
      article.append(paragraph);
      if (word) target = markWord(paragraph, activeReview);
    }
    if (word && (!target || target.tagName === "TD")) {
      const mark = node("mark", word.text || "Missing value");
      evidence.append(" · Flagged reading ", mark);
      target ||= mark;
    }
    const metadata = Object.fromEntries(Object.entries(record).filter(
      ([key]) => !["id", "text", "rows", "type"].includes(key)
    ));
    if (record === result.excerpt) {
      const load = node("button", record.type === "table" ? "Expand table preview" : "Load full element");
      load.disabled = !documentFile;
      onExpand(load, async () => {
        const reader = readRemaining(documentFile, 0);
        try {
          const entry = await reader.next();
          if (!load.isConnected) return;
          if (entry.done || entry.value.id !== record.id) throw new Error("Unable to read the full element.");
          const replacement = document.createDocumentFragment();
          appendEntries(replacement, [entry.value]);
          const expanded = replacement.firstElementChild;
          result.elements[0] = entry.value;
          const moveFocus = document.activeElement === load;
          article.replaceWith(replacement);
          if (moveFocus) focusEntry(expanded, 1);
        } finally {
          await reader.return();
        }
      });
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
    if (target) focusReview(target);
  }
}

function clearResult() {
  result = null;
  reviewItems = [];
  activeReview = null;
  remainingElements?.return();
  remainingElements = null;
  documentFile = htmlFile = markdownFile = previewHtml = null;
}

function selectFiles(files) {
  const count = files.length;
  if (!count) return;
  version++;
  activeRequest?.abort();
  activeRequest = null;
  selected = count === 1 ? files[0] : null;
  busy = false;
  clearResult();
  const input = byId("file");
  if (!selected || files !== input.files) input.value = "";
  byId("filename").textContent = selected ? selected.name : "No file selected";
  byId("selectionError").textContent = selected ? ""
    : count + " files received. None selected. Choose one file or use the CLI to convert a folder with aidocprep batch INPUT_DIR -o OUTPUT_DIR.";
  byId("readerHelp").open = false;
  byId("status").textContent = "";
  refreshControls();
  render();
  if (!selected) byId("selectionError").scrollIntoView({block: "nearest"});
}

// Read only the length-delimited first part. The original response remains
// available to the browser's multipart parser for the complete downloads.
async function earlyPreview(response) {
  if (!response.body || response.headers.has("Content-Length")) return null;
  const reader = response.clone().body.getReader();
  const headerLimit = 4096;
  let header = "";
  let body;
  let received = 0;
  try {
    while (true) {
      const {done, value} = await reader.read();
      if (done) return null;
      let offset = 0;
      if (!body) {
        // MIME headers are ASCII. Keep one character per byte across reads.
        const head = header + String.fromCharCode(...value.subarray(0, headerLimit - header.length));
        const end = head.indexOf("\r\n\r\n");
        if (end < 0) {
          if (head.length === headerLimit) return null;
          header = head;
          continue;
        }
        const fields = head.slice(0, end);
        const length = Number(/^Content-Length:[ \t]*(\d+)$/im.exec(fields)?.[1]);
        if (!/^Content-Disposition: form-data; name="preview";/im.test(fields) ||
            !length || length > MAX_EARLY_PREVIEW_BYTES) return null;
        offset = end + 4 - header.length;
        body = new Uint8Array(length);
      }
      const chunk = value.subarray(offset, offset + body.length - received);
      body.set(chunk, received);
      received += chunk.length;
      if (received === body.length) return new TextDecoder("utf-8", {fatal: true}).decode(body);
    }
  } finally {
    // A tee's cancellation can wait for the original branch to finish.
    reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

function setPreview(text) {
  const {document_html, element_count, ...data} = JSON.parse(text);
  if (!Array.isArray(data.elements) || !Array.isArray(data.warnings) ||
      typeof data.format !== "string" || typeof data.parser !== "string" ||
      typeof data.source !== "string" || typeof document_html !== "string" ||
      !["complete", "partial"].includes(data.status) || !Number.isSafeInteger(element_count) ||
      element_count < data.elements.length || element_count < 1 ||
      (!data.elements.length && !data.excerpt)) {
    throw new Error("The server returned an invalid conversion preview.");
  }
  result = data;
  elementCount = element_count;
  documentPreviewLimited = data.elements.length < elementCount;
  if (data.excerpt) data.elements.push(data.excerpt);
  previewHtml = document_html;
  visible = PAGE_SIZE;
}

function showStatus() {
  if (!documentFile) {
    byId("status").textContent = result.status === "partial"
      ? "Partial preview. Preparing downloads…" : "Preview ready. Preparing downloads…";
    return;
  }
  const labels = [result.format.toUpperCase(), result.parser];
  labels.push(result.status === "partial" ? "Partial extraction" : "Complete");
  const count = elementCount + (elementCount === 1 ? " element" : " elements");
  byId("status").textContent = [labels.join(" · "), count, ...result.warnings].join("\n");
  if (result.warnings.some(warning => /\bdependency\b/i.test(warning))) byId("readerHelp").open = true;
}

function exportPart(files, name, type) {
  const parts = files.getAll(name);
  const part = parts[0];
  if (parts.length !== 1 || !(part instanceof Blob) || !part.size || part.type !== type) {
    throw new Error("The server returned an incomplete conversion.");
  }
  return part;
}

async function convert() {
  if (!selected || busy) return;
  const current = ++version;
  const controller = new AbortController();
  let missingReader = false;
  activeRequest = controller;
  busy = true;
  clearResult();
  // Move focus before disabling Convert. A late response must not steal it back.
  byId("outputTitle").focus({preventScroll: true});
  refreshControls();
  render();
  byId("status").textContent = "Converting " + selected.name + "…";
  document.querySelector(".output .top").scrollIntoView({block: "nearest"});
  try {
    if (selected.size > MAX_UPLOAD_BYTES) throw new Error("Choose a file up to 256 MB.");
    const params = new URLSearchParams({name: selected.name, progressive: "1", include_markdown: "1"});
    const res = await fetch("/api/workspace?" + params, {
      method: "POST", headers: {"Content-Type": "application/octet-stream"}, body: selected,
      signal: controller.signal
    });
    if (!res.ok) {
      if (res.status === 404) throw new Error("This server is running an older AIDocPrep parser. Open the updated AIDocPrep server to convert this file.");
      const error = await res.json();
      missingReader = error.code === "dependency" ||
        (error.code === "no_content" && /\bdependency\b/i.test(error.error));
      throw new Error([error.format?.toUpperCase(), error.code, error.error || "Conversion failed."].filter(Boolean).join(" · "));
    }
    const early = await earlyPreview(res);
    if (current !== version) return;
    if (early !== null) {
      setPreview(early);
      showStatus();
      render();
    }
    const files = await res.formData();
    const preview = exportPart(files, "preview", "application/json");
    const documentExport = exportPart(files, "document", "application/json");
    const htmlExport = exportPart(files, "html", "text/html");
    const markdownExport = exportPart(files, "markdown", "text/markdown");
    const text = await preview.text();
    if (current !== version) return;
    if (early !== null && early !== text) {
      throw new Error("The preview changed during the transfer. Try again.");
    }
    if (early === null) setPreview(text);
    documentFile = documentExport;
    htmlFile = htmlExport;
    markdownFile = markdownExport;
    remainingElements = readRemaining(documentFile, result.elements.length);
    indexReviews(documentFile);
    showStatus();
  } catch (error) {
    controller.abort();
    if (current === version) {
      clearResult();
      byId("status").textContent = error instanceof TypeError
        ? "Transfer interrupted. Convert the document again to retry." : error.message;
      if (missingReader) byId("readerHelp").open = true;
    }
  } finally {
    if (current === version) { activeRequest = null; busy = false; refreshControls(); render(); }
  }
}

byId("file").onchange = event => selectFiles(event.target.files);
byId("drop").ondragover = event => { event.preventDefault(); byId("drop").classList.add("over"); };
byId("drop").ondragleave = () => byId("drop").classList.remove("over");
byId("drop").ondrop = event => {
  event.preventDefault();
  byId("drop").classList.remove("over");
  selectFiles(event.dataTransfer.files);
};
byId("convert").onclick = convert;
byId("sample").onclick = async () => {
  const current = version;
  try {
    const response = await fetch("/samples/payment-terms.docx");
    if (!response.ok) throw new Error("The sample could not be loaded.");
    const data = await response.blob();
    if (version !== current) return;
    selectFiles([new File([data], "payment-terms.docx")]);
    view = "document";
    await convert();
  } catch (error) {
    if (version === current) byId("status").textContent = error.message;
  }
};
for (const button of document.querySelectorAll("[data-view]")) {
  button.onclick = () => { activeReview = null; view = button.dataset.view; visible = PAGE_SIZE; render(); };
}
byId("reviewStart").onclick = () => showReview(0);
byId("reviewPrevious").onclick = () => showReview(activeReview.index - 1);
byId("reviewNext").onclick = () => showReview(activeReview.index + 1);
byId("reviewClose").onclick = () => {
  activeReview = null;
  render();
  byId("reviewStart").focus();
};
function download(file, extension) {
  if (!file || busy) return;
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = result.source + extension;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
byId("download").onclick = () => download(documentFile, ".json");
byId("downloadHtml").onclick = () => download(htmlFile, ".html");
byId("downloadMarkdown").onclick = () => download(markdownFile, ".md");
showReaders();
render();
