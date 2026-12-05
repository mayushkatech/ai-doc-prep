import java.awt.Color;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.Base64;
import javax.imageio.ImageIO;
import org.apache.poi.hslf.usermodel.*;
import org.apache.poi.sl.usermodel.PictureData.PictureType;

/** Persistent source writer for the binary PowerPoint format. One UTF-8 recipe per line. */
public class BinaryDeck {
    static void place(HSLFShape s, double x, double y) {
        s.setAnchor(new Rectangle2D.Double(x,y,300,50));
    }
    static String decode(String value) {
        return new String(Base64.getDecoder().decode(value), StandardCharsets.UTF_8);
    }
    static byte[] image(String label) throws IOException {
        var bitmap = new BufferedImage(540,100,BufferedImage.TYPE_INT_RGB);
        var g = bitmap.createGraphics();
        g.setColor(Color.WHITE); g.fillRect(0,0,540,100);
        g.setColor(Color.BLACK); g.setFont(new java.awt.Font("Arial",java.awt.Font.PLAIN,56));
        g.drawString(label,10,72); g.dispose();
        var bytes = new ByteArrayOutputStream();
        ImageIO.write(bitmap,"png",bytes); return bytes.toByteArray();
    }
    static void write(Path target, String input) throws Exception {
        try (var doc = new HSLFSlideShow()) {
            HSLFSlide slide = null; int row=0; boolean alternate=false;
            for(String line: input.split("\n")) {
                String[] rec=line.split("\t",-1);
                String cmd=rec[0], text=rec.length>1 && !cmd.equals("graph") ? decode(rec[1]):"";
                switch(cmd) {
                case "alternate" -> alternate=true;
                case "slide" -> { slide=doc.createSlide(); row=0; }
                case "reorder" -> doc.reorderSlide(doc.getSlides().size(),1);
                case "title" -> { var title=slide.addTitle(); title.setText(text); }
                case "footer" -> { var hf=doc.getSlideHeadersFooters(); hf.setFootersText(text); hf.setFooterVisible(true); }
                case "group" -> {
                    var group=slide.createGroup(); group.setAnchor(new Rectangle2D.Double(40,50,550,140));
                    group.setInteriorAnchor(new Rectangle2D.Double(0,0,550,140));
                    int j=0; for(String label:text.split("\n")) {var box=group.createTextBox(); place(box,10,60*j++);box.setText(label);}
                }
                case "table" -> {
                    String[] cells=text.split("\t",-1);
                    var table=slide.createTable(1,cells.length); table.moveTo(40,70+row++*55);
                    for(int c=0;c<cells.length;c++) table.getCell(0,c).setText(cells[c]);
                }
                case "picture" -> {
                    var pict=slide.createPicture(doc.addPicture(image(text),PictureType.PNG));
                    pict.setAnchor(new Rectangle2D.Double(40,60,400,80));
                }
                case "graph" -> {
                    var preview = Base64.getDecoder().decode(rec[2]);
                    var object = slide.createOleShape(doc.addPicture(preview, PictureType.PNG));
                    try (var compound = new org.apache.poi.poifs.filesystem.POIFSFileSystem(
                            new ByteArrayInputStream(Base64.getDecoder().decode(rec[1])))) {
                        object.setObjectID(doc.addEmbed(compound));
                    }
                    object.setProgId("MSGraph.Chart.8");
                    object.setFullName("Microsoft Graph Chart");
                    place(object, 40, 70 + row++ * 55);
                }
                case "master-title" -> {
                    var box=doc.getSlideMasters().get(0).createTextBox();
                    box.setPlaceholder(org.apache.poi.sl.usermodel.Placeholder.TITLE);
                    place(box,40,20);
                    box.setText(text);
                }
                default -> {
                    var box=slide.createTextBox();
                    double x=cmd.equals("right") ? 390:40;
                    place(box,x,cmd.equals("right")||cmd.equals("left")?130:70+row++*55);
                    if(cmd.equals("vertical")) box.setRotation(270);
                    var run=box.setText(text);
                    if(cmd.equals("bullet")) for(var p:box.getTextParagraphs()) p.setBullet(true);
                    if(alternate) run.setBold(true);
                }}
            }
            try(var out=Files.newOutputStream(target)){doc.write(out);}
        }
    }
    public static void main(String[] args) throws Exception {
        var stream=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8));
        String request;
        while((request=stream.readLine())!=null){
            try {
                String[] fields=request.split("\t",2);
                write(Path.of(decode(fields[0])),decode(fields[1]));
                System.out.println("OK");
            }catch(Exception e){e.printStackTrace(System.err);System.out.println("ERROR "+e);}
            System.out.flush();
        }
    }
}
