import java.nio.file.Path;
import org.apache.poi.poifs.filesystem.*;

/** Export one embedded Outlook storage as a standalone compound message. */
class EmbeddedMessage {
    public static void main(String[] args) throws Exception {
        try (var source = new POIFSFileSystem(Path.of(args[0]).toFile(), true);
             var target = new POIFSFileSystem()) {
            var attachment = (DirectoryEntry)source.getRoot().getEntry(args[1]);
            var message = (DirectoryEntry)attachment.getEntry("__substg1.0_3701000D");
            var root = target.getRoot();
            root.setStorageClsid(message.getStorageClsid());
            for (Entry entry : message) {
                if (entry.getName().equals("__properties_version1.0")) {
                    try (var input = new DocumentInputStream((DocumentEntry)entry)) {
                        byte[] header = input.readNBytes(24);
                        if (header.length != 24) throw new java.io.IOException("Truncated message header");
                        var bytes = new java.io.ByteArrayOutputStream();
                        bytes.write(header);
                        bytes.write(new byte[8]);
                        input.transferTo(bytes);
                        root.createDocument(entry.getName(), new java.io.ByteArrayInputStream(bytes.toByteArray()));
                    }
                } else {
                    EntryUtils.copyNodeRecursively(entry, root);
                }
            }
            target.writeFilesystem(System.out);
        }
    }
}
