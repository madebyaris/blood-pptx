// pptxgenjs bench adapter (create-from-scratch only; pptxgenjs is a
// write-only library). Usage: node pptxgenjs_bench.mjs OUT N_SLIDES
import pptxgenjs from "pptxgenjs";

const out = process.argv[2];
const n = parseInt(process.argv[3] || "10", 10);

const pptx = new pptxgenjs();
pptx.defineLayout({ name: "WIDE", width: 13.333, height: 7.5 });
pptx.layout = "WIDE";
for (let s = 1; s <= n; s++) {
  const slide = pptx.addSlide();
  slide.addText(`Slide ${s}`, { x: 0.5, y: 0.3, w: 12.3, h: 0.8, fontSize: 32, bold: true });
  const bullets = [];
  for (let j = 1; j <= 5; j++) bullets.push({ text: `Point ${j} on slide ${s}` });
  slide.addText(bullets, { x: 0.5, y: 1.6, w: 12.3, h: 4, fontSize: 18, valign: "top" });
  slide.addShape(pptx.shapes.RECTANGLE, { x: 0.5, y: 6.2, w: 2, h: 0.5, fill: { color: "2563EB" } });
}
await pptx.writeFile({ fileName: out });
