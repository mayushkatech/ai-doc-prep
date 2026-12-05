import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.ByteArrayOutputStream;
import org.apache.poi.hslf.record.PersistPtrHolder;
import org.apache.poi.hslf.record.UserEditAtom;
import org.apache.poi.hslf.record.Record;

/** Serialize an incremental persist directory and its chained user edit with HSLF. */
class PersistUpdate {
    public static void main(String[] args) throws Exception {
        var spec = new ObjectMapper().readTree(System.in);
        var directory = (PersistPtrHolder)Record.buildRecordAtOffset(spec.get("directory").binaryValue(), 0);
        var edit = (UserEditAtom)Record.buildRecordAtOffset(spec.get("edit").binaryValue(), 0);
        directory.clear();
        for (var row : spec.get("changed")) directory.addSlideLookup(row.get(0).asInt(), row.get(1).asInt());
        var out = new ByteArrayOutputStream();
        directory.writeOut(out);
        edit.setLastUserEditAtomOffset(spec.get("old_edit").asInt());
        edit.setPersistPointersOffset(spec.get("new_directory").asInt());
        edit.writeOut(out);
        out.writeTo(System.out);
    }
}
