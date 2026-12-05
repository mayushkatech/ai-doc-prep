import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.apache.poi.hwpf.HWPFDocument;
import org.apache.poi.hwpf.model.PlexOfCps;
import org.apache.poi.hwpf.model.FIBFieldHandler;
import org.apache.pdfbox.pdmodel.font.encoding.GlyphList;
import org.apache.pdfbox.pdmodel.font.encoding.SymbolEncoding;
import org.apache.poi.hwpf.usermodel.*;
import com.fasterxml.jackson.databind.ObjectMapper;

/** Read the Word 97 story ranges and native note associations omitted from rendered XHTML. */
class WordStories {
    static Map<Integer,String> textboxes(HWPFDocument doc) {
        var result = new LinkedHashMap<Integer,String>();
        String story = doc.getMainTextboxRange().text();
        if (story.isEmpty()) return result;
        // FibRgFcLcb follows the counted arrays of words and longwords in the FIB.
        var header = ByteBuffer.wrap(doc.getMainStream()).order(ByteOrder.LITTLE_ENDIAN);
        if (header.limit() < 34) return result;
        int pos = 34 + 2 * Short.toUnsignedInt(header.getShort(32));
        if (pos + 2 > header.limit()) return result;
        pos += 2 + 4 * Short.toUnsignedInt(header.getShort(pos));
        int field = FIBFieldHandler.PLCFTXBXTXT;
        if (pos + 2 + 8 * (field + 1) > header.limit() || Short.toUnsignedInt(header.getShort(pos)) <= field) return result;
        pos += 2 + 8 * field;
        int offset = header.getInt(pos), size = header.getInt(pos + 4);
        byte[] table = doc.getTableStream();
        if (offset < 0 || size < 4 || (size - 4) % 26 != 0 || offset > table.length - size) return result;
        var records = new PlexOfCps(table, offset, size, 22);
        for (int i=0; i<records.length(); i++) {
            var item = records.getProperty(i);
            if (item.getStart() < 0 || item.getEnd() > story.length() || item.getStart() >= item.getEnd()) continue;
            int shape = ByteBuffer.wrap(item.getBytes()).order(ByteOrder.LITTLE_ENDIAN).getInt(14);
            if (shape != 0) result.put(shape,story.substring(item.getStart(),item.getEnd()));
        }
        return result;
    }
    static List<Map<String,Object>> sectionStories(HWPFDocument doc) {
        var out = new ArrayList<Map<String,Object>>();
        var fib = doc.getFileInformationBlock();
        if (fib.getPlcfHddSize() < 4) return out;
        var ranges = new PlexOfCps(doc.getTableStream(), fib.getPlcfHddOffset(),fib.getPlcfHddSize(),0);
        String story = doc.getHeaderStoryRange().text();
        String[] parts = {"header","header","footer","footer","header","footer"};
        String[] variants = {"even","default","even","default","first","first"};
        for (int i=6; i<ranges.length(); i++) {
            var span = ranges.getProperty(i);
            if (span.getStart()<0 || span.getEnd()>story.length() || span.getEnd()<=span.getStart()) continue;
            String text = story.substring(span.getStart(),span.getEnd()).strip();
            int section = (i-6)/6;
            if (text.isEmpty() || section >= doc.getSectionTable().getSections().size()) continue;
            String variant = variants[(i-6)%6];
            var props = doc.getSectionTable().getSections().get(section).getSectionProperties();
            var record = new LinkedHashMap<String,Object>();
            if (variant.equals("even") && !doc.getDocProperties().isFFacingPages() ||
                variant.equals("first") && !props.getFTitlePage()) record.put("inactive", true);
            record.put("text",text);
            record.put("section",section+1);
            record.put("part",parts[(i-6)%6]);
            record.put("variant",variant);
            if (section==0 && variant.equals("default") && props.getFTitlePage())
                record.put("first_applicable_page",2);
            out.add(record);
        }
        return out;
    }

    static List<Map<String,Object>> notes(Notes notes, Range story) {
        List<Map<String,Object>> result = new ArrayList<>();
        String text = story.text();
        for (int i = 0; i < notes.getNotesCount(); i++) {
            int start = notes.getNoteTextStartOffset(i);
            int end = notes.getNoteTextEndOffset(i);
            int anchor = notes.getNoteAnchorPosition(i);
            if (start < 0 || end < start || end > text.length()) continue;
            result.add(Map.of("id", String.valueOf(i + 1), "anchor", anchor,
                              "text", text.substring(start, end)));
        }
        return result;
    }

    public static void main(String[] args) throws Exception {
        try (var input = Files.newInputStream(Path.of(args[0])); var doc = new HWPFDocument(input)) {
            Range main = doc.getRange();
            var boxes = textboxes(doc);
            List<Map<String,Object>> paragraphs = new ArrayList<>();
            for (int i = 0; i < main.numParagraphs(); i++) {
                Paragraph p = main.getParagraph(i);
                Map<String,Object> row = new LinkedHashMap<>();
                row.put("start", p.getStartOffset());
                row.put("end", p.getEndOffset());
                row.put("text", p.text());
                if (p.pageBreakBefore()) row.put("page_break_before", true);
                if (!boxes.isEmpty()) {
                    var attached = new ArrayList<String>();
                    String source = p.text();
                    for (int j=source.indexOf('\b'); j>=0; j=source.indexOf('\b', j+1)) {
                        var drawing = doc.getOfficeDrawingsMain().getOfficeDrawingAt(p.getStartOffset()+j);
                        if (drawing != null && boxes.containsKey(drawing.getShapeId()))
                            attached.add(boxes.get(drawing.getShapeId()));
                    }
                    if (!attached.isEmpty()) row.put("textboxes", attached);
                }
                StringBuilder rendered = new StringBuilder();
                boolean symbol = false;
                var scriptRuns = new ArrayList<Map<String, Object>>();
                boolean hasScript = false;
                for (int j=0;j<p.numCharacterRuns();j++) {
                    CharacterRun run = p.getCharacterRun(j);
                    String text = run.text();
                    if ("Symbol".equalsIgnoreCase(run.getFontName())) {
                        StringBuilder decoded = new StringBuilder();
                        for (char c : text.toCharArray()) {
                            String glyph = c >= 0xf020 && c <= 0xf0ff ? GlyphList.getAdobeGlyphList().toUnicode(
                                SymbolEncoding.INSTANCE.getName(c & 255)) : null;
                            if (glyph==null) decoded.append(c);
                            else { decoded.append(glyph); symbol=true; }
                        }
                        text = decoded.toString();
                    }
                    if (run.isSymbol() && run.getSymbolFont()!=null &&
                        "Symbol".equalsIgnoreCase(run.getSymbolFont().getMainFontName())) {
                        String name = SymbolEncoding.INSTANCE.getName(run.getSymbolCharacter() & 255);
                        String glyph = GlyphList.getAdobeGlyphList().toUnicode(name);
                        if (glyph!=null && text.contains("(")) {
                            text = text.replace("(",glyph);
                            symbol = true;
                        }
                    }
                    rendered.append(text);
                    short script = run.getSubSuperScriptIndex();
                    var direct = new LinkedHashMap<String, Object>();
                    direct.put("text", text);
                    if (script == 1 || script == 2) {
                        direct.put("marks", List.of(script == 1 ? "superscript" : "subscript"));
                        hasScript = true;
                    }
                    scriptRuns.add(direct);
                }
                if (symbol) row.put("display", rendered.toString());
                if (hasScript) row.put("script_runs", scriptRuns);
                if (p.isInList()) {
                    var list = p.getList();
                    char level = (char)p.getIlvl();
                    row.put("list", p.getIlfo());
                    row.put("level", (int)level);
                    row.put("start_at", list.getStartAt(level));
                    row.put("format", list.getNumberFormat(level));
                }
                paragraphs.add(row);
            }
            var result = new LinkedHashMap<String,Object>();
            result.put("paragraphs", paragraphs);
            result.put("footnote", notes(doc.getFootnotes(), doc.getFootnoteRange()));
            result.put("endnote", notes(doc.getEndnotes(), doc.getEndnoteRange()));
            result.put("textbox", doc.getMainTextboxRange().text());
            result.put("header_story", doc.getHeaderStoryRange().text());
            result.put("section_stories",sectionStories(doc));
            var grids = new ArrayList<Map<String,Object>>();
            var tables = new TableIterator(main);
            while (tables.hasNext()) {
                Table t=tables.next();
                var spans = new ArrayList<Map<String,Object>>();
                var values = new ArrayList<List<String>>();
                for (int i=0;i<t.numRows();i++) {
                    TableRow r=t.getRow(i);
                    var cells=new ArrayList<String>();
                    for (int j=0;j<r.numCells();j++) {
                        TableCell cell=r.getCell(j);
                        cells.add(cell.text().replace("\u0007","").strip());
                        if (cell.isVerticallyMerged()) spans.add(Map.of("row",i+1,"cell",j+1,"kind","vMerge",
                            "value",cell.isFirstVerticallyMerged()?"restart":"continue"));
                    }
                    values.add(cells);
                }
                if (!spans.isEmpty()) grids.add(Map.of("rows",values,"spans",spans));
            }
            result.put("merged_tables",grids);
            var fonts = new java.util.HashSet<String>();
            for (int i = 0; i < main.numCharacterRuns(); i++) {
                var run = main.getCharacterRun(i);
                if (run.getFontName() != null) fonts.add(run.getFontName());
                if (run.isSymbol() && run.getSymbolFont() != null) fonts.add(run.getSymbolFont().getMainFontName());
            }
            result.put("fonts", fonts);
            new ObjectMapper().writeValue(System.out, result);
        }
    }
}
