import org.apache.poi.xslf.usermodel.*;
import org.apache.poi.sl.usermodel.*;
import org.apache.poi.openxml4j.util.ZipSecureFile;
import java.awt.*;
import java.awt.image.BufferedImage;
import java.io.*;
import javax.imageio.ImageIO;
import java.util.*;

// Apache POI bench adapter.
// Usage: PoiBench OP DECK OUT N_SLIDES [--media M --media-bytes B] [--text-heavy]
// Ops: open, extract, edit1, save, create, preview1
public class PoiBench {
    static String firstText(XSLFSlide slide) {
        for (XSLFShape shape : slide.getShapes()) {
            if (shape instanceof XSLFTextShape) {
                XSLFTextShape t = (XSLFTextShape) shape;
                if (t.getText() != null && !t.getText().isEmpty()) return t.getText();
            }
        }
        return null;
    }

    static boolean replaceFirstRun(XSLFSlide slide, String replacement) {
        for (XSLFShape shape : slide.getShapes()) {
            if (shape instanceof XSLFTextShape) {
                XSLFTextShape t = (XSLFTextShape) shape;
                for (XSLFTextParagraph p : t.getTextParagraphs()) {
                    for (XSLFTextRun r : p.getTextRuns()) {
                        r.setText(replacement);
                        return true;
                    }
                }
            }
        }
        return false;
    }

    static byte[] pseudoPng(int nbytes, int seed) throws Exception {
        // Valid PNG via ImageIO on a bulk-filled image; bench media size is
        // approximate for POI (its PNG encoder writes filtered rows).
        int w = 512;
        int h = Math.max(1, nbytes / (w * 4));
        BufferedImage img = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
        int[] px = new int[w * h];
        java.util.Random rng = new java.util.Random(seed);
        for (int i = 0; i < px.length; i++) px[i] = rng.nextInt();
        img.setRGB(0, 0, w, h, px, 0, w);
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        ImageIO.write(img, "png", bos);
        return bos.toByteArray();
    }

    public static void main(String[] args) throws Exception {
        String op = args[0];
        String deck = args[1];
        String out = args[2];
        int n = args.length > 3 ? Integer.parseInt(args[3]) : 10;
        int media = 0;
        int mediaBytes = 2097152;
        boolean textHeavy = false;
        for (int i = 4; i < args.length; i++) {
            if (args[i].equals("--media") && i + 1 < args.length) media = Integer.parseInt(args[++i]);
            else if (args[i].equals("--media-bytes") && i + 1 < args.length) mediaBytes = Integer.parseInt(args[++i]);
            else if (args[i].equals("--text-heavy")) textHeavy = true;
        }
        System.setProperty("java.awt.headless", "true");
        ZipSecureFile.setMaxFileCount(100000);

        if (op.equals("create")) {
            // Create from a shipped-style template deck (the bench corpus
            // file doubles as the template, like python-pptx's default).
            XMLSlideShow ss;
            try (InputStream is = new FileInputStream(deck)) {
                ss = new XMLSlideShow(is);
            }
            while (ss.getSlides().size() > 0) ss.removeSlide(0);
            ss.setPageSize(new Dimension(12192000, 6858000));
            XSLFSlideLayout layout = null;
            for (XSLFSlideMaster master : ss.getSlideMasters()) {
                for (XSLFSlideLayout l : master.getSlideLayouts()) {
                    if (l.getPlaceholders().length >= 2) { layout = l; break; }
                }
                if (layout != null) break;
            }
            if (layout == null) layout = ss.getSlideMasters().iterator().next().getSlideLayouts()[0];
            for (int s = 1; s <= n; s++) {
                XSLFSlide slide = ss.createSlide(layout);
                boolean seenTitle = false;
                boolean doneBody = false;
                for (XSLFShape shape : slide.getShapes()) {
                    if (shape instanceof XSLFTextShape) {
                        XSLFTextShape t = (XSLFTextShape) shape;
                        if (!seenTitle) {
                            t.setText("Slide " + s);
                            seenTitle = true;
                        } else if (!doneBody) {
                            t.setText("Point 1 on slide " + s);
                            int count = textHeavy ? 40 : 5;
                            for (int j = 2; j <= count; j++) {
                                XSLFTextParagraph para = t.addNewTextParagraph();
                                XSLFTextRun r = para.addNewTextRun();
                                r.setText(textHeavy ? ("Paragraph " + j + " of slide " + s) : ("Point " + j + " on slide " + s));
                            }
                            doneBody = true;
                        }
                    }
                }
                if (media > 0 && s <= media) {
                    XSLFPictureData pd = ss.addPicture(pseudoPng(mediaBytes, s * 7919), PictureData.PictureType.PNG);
                    XSLFPictureShape pic = slide.createPicture(pd);
                    pic.setAnchor(new Rectangle(48, 168, 822, 475));
                }
            }
            try (OutputStream os = new FileOutputStream(out)) {
                ss.write(os);
            }
            ss.close();
            return;
        }

        try (InputStream is = new FileInputStream(deck);
             XMLSlideShow ss = new XMLSlideShow(is)) {
            if (op.equals("open")) {
                System.out.println(ss.getSlides().size() + " " + ss.getPageSize().width + " " + ss.getPageSize().height);
            } else if (op.equals("extract")) {
                StringBuilder sb = new StringBuilder();
                for (XSLFSlide slide : ss.getSlides()) {
                    for (XSLFShape shape : slide.getShapes()) {
                        if (shape instanceof XSLFTextShape) {
                            String t = ((XSLFTextShape) shape).getText();
                            if (t != null && !t.trim().isEmpty()) sb.append(t).append('\n');
                        }
                        if (shape instanceof XSLFTable) {
                            XSLFTable tbl = (XSLFTable) shape;
                            for (int r = 0; r < tbl.getNumberOfRows(); r++) {
                                for (int c = 0; c < tbl.getNumberOfColumns(); c++) {
                                    if (c > 0) sb.append(" | ");
                                    sb.append(tbl.getCell(r, c).getText());
                                }
                                sb.append('\n');
                            }
                        }
                    }
                }
                System.out.print(sb.toString());
            } else if (op.equals("edit1") || op.equals("save")) {
                replaceFirstRun(ss.getSlides().get(0), "BENCHEDIT");
                if (op.equals("save")) {
                    try (OutputStream os = new FileOutputStream(out)) {
                        ss.write(os);
                    }
                }
            } else if (op.equals("replace_all")) {
                for (XSLFSlide slide : ss.getSlides()) {
                    for (XSLFShape shape : slide.getShapes()) {
                        java.util.List<XSLFTextShape> tfs = new java.util.ArrayList<>();
                        if (shape instanceof XSLFTextShape) tfs.add((XSLFTextShape) shape);
                        if (shape instanceof XSLFTable) {
                            XSLFTable tbl = (XSLFTable) shape;
                            for (int r = 0; r < tbl.getNumberOfRows(); r++)
                                for (int c = 0; c < tbl.getNumberOfColumns(); c++)
                                    tfs.add(tbl.getCell(r, c));
                        }
                        for (XSLFTextShape tf : tfs) {
                            for (XSLFTextParagraph p : tf.getTextParagraphs()) {
                                StringBuilder full = new StringBuilder();
                                for (XSLFTextRun run : p.getTextRuns()) full.append(run.getRawText());
                                if (full.toString().contains("slide")) {
                                    String replaced = full.toString().replace("slide", "deck");
                                    boolean first = true;
                                    for (XSLFTextRun run : p.getTextRuns()) {
                                        run.setText(first ? replaced : "");
                                        first = false;
                                    }
                                }
                            }
                        }
                    }
                }
                try (OutputStream os = new FileOutputStream(out)) {
                    ss.write(os);
                }
            } else if (op.equals("preview1")) {
                XSLFSlide slide = ss.getSlides().get(0);
                BufferedImage img = new BufferedImage(1280, 720, BufferedImage.TYPE_INT_ARGB);
                Graphics2D g = img.createGraphics();
                g.setColor(Color.WHITE);
                g.fillRect(0, 0, 1280, 720);
                slide.draw(g);
                g.dispose();
                ImageIO.write(img, "png", new File(out));
            } else {
                System.err.println("unknown op " + op);
                System.exit(2);
            }
        }
    }
}
