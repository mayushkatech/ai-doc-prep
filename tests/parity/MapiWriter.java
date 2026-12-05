import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.ByteArrayInputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.Locale;
import org.apache.poi.hpsf.ClassID;
import org.apache.poi.poifs.filesystem.DirectoryEntry;
import org.apache.poi.poifs.filesystem.POIFSFileSystem;

/** Encode source-labelled MAPI properties using POI's compound-file writer. */
class MapiWriter {
    public static void main(String[] args) throws Exception {
        JsonNode source = new ObjectMapper().readTree(System.in);
        var hex = HexFormat.of();
        try (var fs = new POIFSFileSystem()) {
            var dirs = new HashMap<String, DirectoryEntry>();
            dirs.put("", fs.getRoot());
            fs.getRoot().setStorageClsid(new ClassID("{00020D0B-0000-0000-C000-000000000046}"));
            for (var storage : source) {
                String path = storage.get("path").asText();
                if (!path.isEmpty()) {
                    int slash = path.lastIndexOf('/');
                    var parent = dirs.get(slash < 0 ? "" : path.substring(0, slash));
                    dirs.put(path, parent.createDirectory(path.substring(slash + 1)));
                }
                var directory = dirs.get(path);
                byte[] head = hex.parseHex(storage.get("header").asText());
                var properties = storage.get("properties");
                var table = ByteBuffer.allocate(head.length + 16 * properties.size())
                                      .order(ByteOrder.LITTLE_ENDIAN).put(head);
                for (var field : properties) {
                    int tag = field.get(0).asInt();
                    int type = tag & 0xffff;
                    var value = field.get(1);
                    table.putInt(tag).putInt(6);
                    if (type == 0x001f || type == 0x001e || type == 0x0102) {
                        byte[] bytes = switch (type) {
                            case 0x001f -> value.asText().getBytes(StandardCharsets.UTF_16LE);
                            case 0x001e -> value.asText().getBytes(Charset.forName(storage.get("encoding").asText()));
                            default -> hex.parseHex(value.asText());
                        };
                        directory.createDocument(String.format(Locale.ROOT, "__substg1.0_%08X", tag),
                                                 new ByteArrayInputStream(bytes));
                        table.putInt(bytes.length + (type == 0x001f ? 2 : type == 0x001e ? 1 : 0));
                    } else {
                        table.putInt(value.asInt());
                    }
                    table.putInt(0);
                }
                directory.createDocument("__properties_version1.0", new ByteArrayInputStream(table.array()));
            }
            fs.writeFilesystem(System.out);
        }
    }
}
