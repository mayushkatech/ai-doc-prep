import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import org.apache.poi.hwpf.model.GenericPropertyNode;
import org.apache.poi.hwpf.model.PieceDescriptor;
import org.apache.poi.hwpf.model.PlexOfCps;

/** Independent encoding of a Word 97 text-piece PLC using HWPF. */
class WordPieceTable {
    public static void main(String[] args) throws Exception {
        var pieces = new PlexOfCps(PieceDescriptor.getSizeInBytes());
        for (var row : new ObjectMapper().readTree(System.in)) {
            int position = row.get(2).asInt();
            int encoded = row.get(3).asBoolean() ? (position * 2) | 0x40000000 : position;
            var descriptor = ByteBuffer.allocate(PieceDescriptor.getSizeInBytes()).order(ByteOrder.LITTLE_ENDIAN);
            descriptor.putInt(2, encoded);
            pieces.addProperty(new GenericPropertyNode(row.get(0).asInt(), row.get(1).asInt(), descriptor.array()));
        }
        byte[] plc = pieces.toByteArray();
        System.out.write(ByteBuffer.allocate(5).order(ByteOrder.LITTLE_ENDIAN).put((byte)2).putInt(plc.length).array());
        System.out.write(plc);
    }
}
