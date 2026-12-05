import java.io.InputStream;
import java.io.ByteArrayInputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Base64;
import java.util.List;
import java.util.ArrayList;
import java.util.Map;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.HexFormat;
import java.security.MessageDigest;
import org.apache.poi.hslf.usermodel.*;
import org.apache.poi.hslf.record.RecordTypes;
import org.apache.poi.sl.usermodel.Placeholder;
import org.apache.poi.hssf.usermodel.*;
import org.apache.poi.hssf.record.chart.LinkedDataRecord;
import org.apache.poi.hssf.record.BOFRecord;
import org.apache.poi.ss.formula.ptg.*;
import org.apache.poi.ss.usermodel.DataFormatter;
import org.apache.poi.ss.usermodel.Cell;
import org.apache.poi.poifs.filesystem.POIFSFileSystem;

// Use POI's current slide tree so obsolete objects from older PowerPoint edits
// are never returned as document content.
class GraphObjects {
    private static int remaining = 20 * 1024 * 1024;
    private static final ObjectMapper json = new ObjectMapper();
    private static int cellsRemaining = 500000;

    private static List<String> chartRange(HSSFWorkbook book, LinkedDataRecord link,
            DataFormatter format, java.util.Set<Cell> referenced) {
        var tokens = link == null ? null : link.getFormulaOfLink();
        if (tokens == null || tokens.length != 1) throw new IllegalArgumentException("Unknown chart range");
        int ext, r1, r2, c1, c2;
        if (tokens[0] instanceof Area3DPtg area) {
            ext = area.getExternSheetIndex();
            r1 = area.getFirstRow(); r2 = area.getLastRow();
            c1 = area.getFirstColumn(); c2 = area.getLastColumn();
        } else if (tokens[0] instanceof Ref3DPtg ref) {
            ext = ref.getExternSheetIndex();
            r1 = r2 = ref.getRow(); c1 = c2 = ref.getColumn();
        } else throw new IllegalArgumentException("Unsupported chart reference");
        var internal = book.getInternalWorkbook();
        int sheetIndex = internal.getFirstSheetIndexFromExternSheetIndex(ext);
        var external = internal.getExternalSheet(ext);
        if ((external != null && external.getWorkbookName() != null) || sheetIndex < 0 ||
                sheetIndex != internal.getLastSheetIndexFromExternSheetIndex(ext))
            throw new IllegalArgumentException("Chart range outside local worksheet");
        long count = (long)(r2 - r1 + 1) * (c2 - c1 + 1);
        if ((r1 != r2 && c1 != c2) || count <= 0 || count > cellsRemaining)
            throw new IllegalArgumentException("Unsupported chart dimensions");
        cellsRemaining -= (int)count;
        var sheet = book.getSheetAt(sheetIndex);
        var values = new ArrayList<String>();
        for (int r = r1; r <= r2; r++) {
            var row = sheet.getRow(r);
            for (int c = c1; c <= c2; c++) {
                var cell = row == null ? null : row.getCell(c);
                if (cell != null) referenced.add(cell);
                values.add(format.formatCellValue(cell));
            }
        }
        return values;
    }

    private static byte[] excelChart(byte[] bytes) throws Exception {
        try (var book = new HSSFWorkbook(new ByteArrayInputStream(bytes))) {
            var format = new DataFormatter(java.util.Locale.ROOT);
            format.setUseCachedValuesForFormulaCells(true);
            var referenced = new java.util.HashSet<Cell>();
            List<List<List<String>>> series = new ArrayList<>();
            HSSFChart chart = null;
            for (var sheet : book) {
                for (var found : HSSFChart.getSheetCharts((HSSFSheet)sheet)) {
                    if (chart != null) return null;
                    chart = found;
                }
            }
            if (chart == null || chart.getType() == HSSFChart.HSSFChartType.Scatter ||
                    chart.getType() == HSSFChart.HSSFChartType.Unknown) return null;
            for (var item : chart.getSeries()) {
                var nameLink = item.getDataName();
                String name = item.getSeriesTitle();
                if (nameLink != null && nameLink.getFormulaOfLink().length > 0) {
                    var names = chartRange(book, nameLink, format, referenced);
                    if (names.size() != 1) return null;
                    name = names.get(0);
                }
                var labels = chartRange(book, item.getDataCategoryLabels(), format, referenced);
                var valueLink = item.getDataValues();
                var values = chartRange(book, valueLink, format, referenced);
                if (name == null || labels.size() != values.size()) return null;
                // Some BIFF writers store a literal series title and also leave
                // that same header immediately before the linked values.
                if (valueLink.getFormulaOfLink()[0] instanceof Area3DPtg area) {
                    boolean vertical = area.getFirstColumn() == area.getLastColumn();
                    int r = area.getFirstRow() - (vertical ? 1 : 0);
                    int c = area.getFirstColumn() - (vertical ? 0 : 1);
                    var source = book.getSheetAt(book.getInternalWorkbook()
                            .getFirstSheetIndexFromExternSheetIndex(area.getExternSheetIndex()));
                    var row = r >= 0 ? source.getRow(r) : null;
                    var header = row != null && c >= 0 ? row.getCell(c) : null;
                    if (header != null && name.equals(format.formatCellValue(header))) referenced.add(header);
                }
                List<List<String>> rows = new ArrayList<>();
                rows.add(List.of("Category", name));
                for (int i = 0; i < labels.size(); i++) rows.add(List.of(labels.get(i), values.get(i)));
                series.add(rows);
            }
            if (series.isEmpty()) return null;
            boolean extraCells = false;
            for (var sheet : book) {
                // Chart sheets expose their plotted BIFF cache as pseudo-cells.
                var records = ((HSSFSheet)sheet).getSheet().getRecords();
                if (!records.isEmpty() && records.get(0) instanceof BOFRecord bof &&
                        bof.getType() == BOFRecord.TYPE_CHART) continue;
                for (var row : sheet) for (var cell : row)
                    if (!referenced.contains(cell) && !format.formatCellValue(cell).isEmpty()) extraCells = true;
            }
            return json.writeValueAsBytes(Map.of("series", series, "title",
                    java.util.Objects.toString(chart.getChartTitle(), ""), "workbookDigest", extraCells ? "" :
                    HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes))));
        }
    }

    private static void embeddedChart(HSLFObjectShape object, int slide) {
        String prog = object.getProgId();
        if (prog != null && !prog.equals("Excel.Chart.8") && !prog.isBlank()) return;
        try (var input = object.getObjectData().getInputStream()) {
            byte[] bytes = input.readNBytes(remaining + 1);
            if (bytes.length > remaining) return;
            remaining -= bytes.length;
            String kind = "excelchart";
            byte[] result;
            if ("Excel.Chart.8".equals(prog)) {
                result = excelChart(bytes);
            } else {
                kind = "odpackage";
                try (var ole = new POIFSFileSystem(new ByteArrayInputStream(bytes))) {
                    if (!ole.getRoot().hasEntry("package_stream")) return;
                    try (var stream = ole.createDocumentInputStream("package_stream")) {
                        result = stream.readNBytes(bytes.length + 1);
                        if (result.length > bytes.length) return;
                    }
                }
            }
            if (result != null) System.out.println(kind + " " + slide + " " + object.getObjectID() + " " +
                    Base64.getEncoder().encodeToString(result));
        } catch (Exception unsupported) {
            // Leave Tika's embedded content and preview available.
        }
    }

    private static List<List<String>> grid(HSLFTable table) {
        int h = table.getNumberOfRows(), w = table.getNumberOfColumns();
        if ((long)h * w > cellsRemaining) return null;
        cellsRemaining -= h * w;
        List<List<String>> rows = new ArrayList<>();
        boolean[][] covered = new boolean[h][w];
        for (int r = 0; r < h; r++) {
            List<String> values = new ArrayList<>();
            for (int c = 0; c < w; c++) {
                HSLFTableCell cell = table.getCell(r, c);
                if (covered[r][c]) {
                    if (cell != null && cell.getText() != null && !cell.getText().isBlank()) return null;
                    values.add("");
                    continue;
                }
                if (cell == null || cell.isMerged()) return null;
                int height = cell.getRowSpan(), width = cell.getGridSpan();
                if (height < 1 || width < 1 || height > h - r || width > w - c) return null;
                for (int a = r; a < r + height; a++) {
                    for (int b = c; b < c + width; b++) {
                        if (a == r && b == c) continue;
                        if (covered[a][b]) return null;
                        covered[a][b] = true;
                    }
                }
                String text = cell.getText();
                values.add(text == null ? "" : text);
            }
            rows.add(values);
        }
        return rows;
    }

    private static List<Map<String,Object>> noteLines(HSLFSlide slide) {
        List<Map<String,Object>> lines = new ArrayList<>();
        if (slide.getNotes() == null) return lines;
        boolean hasNumber = false;
        for (var shape : slide.getNotes().getShapes()) {
            if (!(shape instanceof HSLFTextShape box)) continue;
            String text = box.getText();
            if (text == null || text.isBlank()) continue;
            boolean number = false;
            if ("*".equals(text) && box.getPlaceholder() != Placeholder.BODY) {
                for (var paragraph : box.getTextParagraphs()) {
                    for (var record : paragraph.getRecords()) {
                        if (record.getRecordType() == RecordTypes.SlideNumberMCAtom.typeID) number = true;
                    }
                }
            }
            for (var line : text.split("\\R")) {
                if (!line.isBlank()) lines.add(Map.of("text", line, "numberField", number));
            }
            hasNumber |= number;
        }
        return hasNumber ? lines : List.of();
    }

    private static void textOrder(List<HSLFShape> shapes, List<String> order) {
        for (var shape : shapes) {
            if (shape instanceof HSLFTable) continue;
            if (shape instanceof HSLFGroupShape group) textOrder(group.getShapes(), order);
            if (shape instanceof HSLFTextShape box && box.getText() != null) {
                for (String line : box.getText().split("\\R")) {
                    if (!line.isBlank()) order.add(line);
                }
            }
        }
    }

    private static void layout(HSLFSlide slide, int number) throws Exception {
        List<List<List<String>>> tables = new ArrayList<>();
        List<List<String>> wrapped = new ArrayList<>();
        var shapes = slide.getShapes();
        List<String> groupedOrder = new ArrayList<>();
        if (shapes.stream().anyMatch(s -> s instanceof HSLFGroupShape && !(s instanceof HSLFTable)))
            textOrder(shapes, groupedOrder);
        for (HSLFShape shape : shapes) {
            if (shape instanceof HSLFTable table) tables.add(grid(table));
            if (shape instanceof HSLFTextShape box && box.getText() != null) {
                String[] lines = box.getText().split("\\R");
                for (int i = 0; i < lines.length; i++) {
                    int start = i;
                    while (i + 1 < lines.length && lines[i].endsWith("-") && !lines[i+1].isEmpty()
                            && Character.isLetterOrDigit(lines[i+1].codePointAt(0))) i++;
                    if (i > start) wrapped.add(List.of(java.util.Arrays.copyOfRange(lines, start, i + 1)));
                }
            }
        }
        String title = slide.getTitle();
        var notes = noteLines(slide);
        List<Map<String,String>> comments = new ArrayList<>();
        for (var comment : slide.getComments()) {
            comments.add(Map.of("author", java.util.Objects.toString(comment.getAuthor(), ""),
                    "initials", java.util.Objects.toString(comment.getAuthorInitials(), ""),
                    "text", java.util.Objects.toString(comment.getText(), "")));
        }
        if (title == null && tables.isEmpty() && notes.isEmpty() && comments.isEmpty() && wrapped.isEmpty() && groupedOrder.isEmpty()) return;
        byte[] data = json.writeValueAsBytes(Map.of("title", title == null ? "" : title,
                    "tables", tables, "noteLines", notes, "wrapped", wrapped, "comments", comments,
                    "groupedOrder", groupedOrder));
        System.out.println("layout " + number + " 0 " + Base64.getEncoder().encodeToString(data));
    }

    private static void read(List<HSLFShape> shapes, int slide) throws Exception {
        for (HSLFShape shape : shapes) {
            if (shape instanceof HSLFGroupShape group) {
                read(group.getShapes(), slide);
            }
            if (shape instanceof HSLFPictureShape picture && picture.getPictureData() != null) {
                byte[] bytes = picture.getPictureData().getData();
                String digest = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
                if (shape instanceof HSLFObjectShape object) {
                    System.out.println("preview " + slide + " " + object.getObjectID() + " " + digest);
                } else {
                    var options = picture.getEscherOptRecord();
                    var property = options == null ? null : HSLFShape.getEscherProperty(options,
                            org.apache.poi.ddf.EscherPropertyTypes.GROUPSHAPE__DESCRIPTION);
                    String suffix = "";
                    if (property instanceof org.apache.poi.ddf.EscherComplexProperty description) {
                        String text = new String(description.getComplexData(), java.nio.charset.StandardCharsets.UTF_16LE);
                        int end = text.indexOf('\0');
                        if (end >= 0) text = text.substring(0, end);
                        if (!text.isBlank()) suffix = " " + Base64.getEncoder().encodeToString(
                                text.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                    }
                    System.out.println("picture " + slide + " " + shape.getShapeId() + " " + digest + suffix);
                }
            }
            if (shape instanceof HSLFObjectShape object &&
                       String.valueOf(object.getProgId()).startsWith("MSGraph.")) {
                try (InputStream input = object.getObjectData().getInputStream()) {
                    byte[] data = input.readNBytes(remaining + 1);
                    if (data.length > remaining) throw new IllegalArgumentException("Graph size limit");
                    remaining -= data.length;
                    System.out.println("graph " + slide + " " + object.getObjectID() + " " +
                                       Base64.getEncoder().encodeToString(data));
                }
            } else if (shape instanceof HSLFObjectShape object) {
                embeddedChart(object, slide);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        try (InputStream input = Files.newInputStream(Path.of(args[0]));
             HSLFSlideShow show = new HSLFSlideShow(input)) {
            int index = 0;
            for (HSLFSlide slide : show.getSlides()) {
                index++;
                if (args.length > 1 && !args[1].equals("media")) layout(slide, index);
                if (args.length == 1 || !args[1].equals("layout-only")) read(slide.getShapes(), index);
            }
        }
    }
}
