import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import org.apache.poi.hwpf.HWPFDocument;
import org.apache.poi.hwpf.usermodel.*;

/** Build real Word 97 fixtures by modifying the independently sourced empty document. */
public class OfficeBinaryWriter {
    public static void main(String[] args) throws Exception {
        String source = Files.readString(Path.of(args[2]), StandardCharsets.UTF_8);
        try (HWPFDocument doc = new HWPFDocument(Files.newInputStream(Path.of(args[0])))) {
            String[] parts = source.split("\n", -1);
            Range range = doc.getRange();
            range.insertBefore(parts[0].replace('\n', '\r').replace('\u2029', '\r'));
            if (parts.length > 1) {
                int columns = Integer.parseInt(parts[1]);
                int rows = (parts.length - 2) / columns;
                Table table = doc.getRange().insertTableBefore((short)columns, rows);
                for (int i = 0; i < rows; ++i) {
                    for (int j = 0; j < columns; ++j) {
                        String value = parts[2+i*columns+j];
                        if (!value.isEmpty()) table.getRow(i).getCell(j).insertBefore(value);
                    }
                }
            }
            try (OutputStream out = Files.newOutputStream(Path.of(args[1]))) {
                doc.write(out);
            }
        }
    }
}
