import java.awt.Color;
import java.awt.Graphics2D;
import java.awt.geom.Dimension2D;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.io.File;
import java.io.FileInputStream;
import java.util.function.BiConsumer;
import javax.imageio.ImageIO;
import org.apache.poi.hemf.usermodel.HemfPicture;
import org.apache.poi.hwmf.usermodel.HwmfPicture;

// Render a Windows metafile using the POI classes shipped with the Tika reader.
class MetafileRaster {
    public static void main(String[] args) throws Exception {
        try (FileInputStream input = new FileInputStream(args[0])) {
            Dimension2D size;
            BiConsumer<Graphics2D, Rectangle2D> draw;
            if (args[0].endsWith(".emf")) {
                HemfPicture picture = new HemfPicture(input);
                size = picture.getSize();
                draw = picture::draw;
            } else {
                HwmfPicture picture = new HwmfPicture(input);
                size = picture.getSize();
                draw = picture::draw;
            }
            double w = size.getWidth(), h = size.getHeight();
            if (!(w > 0 && h > 0 && Double.isFinite(w) && Double.isFinite(h))) {
                throw new IllegalArgumentException("Invalid metafile bounds");
            }
            double scale = Math.min(3, 2400 / Math.max(w, h));
            int width = Math.max(1, (int)Math.ceil(w * scale));
            int height = Math.max(1, (int)Math.ceil(h * scale));
            BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
            Graphics2D graphics = image.createGraphics();
            try {
                graphics.setColor(Color.WHITE);
                graphics.fillRect(0, 0, width, height);
                draw.accept(graphics, new Rectangle2D.Double(0, 0, width, height));
            } finally {
                graphics.dispose();
            }
            ImageIO.write(image, "png", new File(args[1]));
        }
    }
}
