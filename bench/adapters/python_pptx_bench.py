#!/usr/bin/env python3
"""python-pptx bench adapter. Usage:
  python_pptx_bench.py OP DECK OUT [N_SLIDES] [--media M --media-bytes B] [--text-heavy]
Ops: open, extract, edit1, save, create. preview1 is N/A (no renderer).
"""
import io
import struct
import sys
import zlib


def first_text_run(slide):
    for shape in slide.shapes:
        if shape.has_text_frame:
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    return run
    return None


def make_png_bytes(nbytes_target, seed):
    # Valid PNG: small IDAT + incompressible pAdD padding to ~target size.
    import random as _random
    rng = _random.Random(seed)
    w = 512
    raw = b"\x00" + rng.randbytes(w * 4)
    comp = zlib.compress(raw)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", w, 1, 8, 6, 0, 0, 0)
    overhead = 8 + 25 + 12
    pad_len = max(100, nbytes_target - overhead - len(comp) - 12)
    pad = rng.randbytes(pad_len)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"pAdD", pad) + chunk(b"IDAT", comp) + chunk(b"IEND", b"")


def shape_texts(slide):
    out = []
    for shape in slide.shapes:
        if shape.has_text_frame and shape.text_frame.text:
            out.append(shape.text_frame.text)
        if shape.has_table:
            for row in shape.table.rows:
                out.append(" | ".join(c.text for c in row.cells))
    return out


def main():
    op, deck, out = sys.argv[1], sys.argv[2], sys.argv[3]
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 10
    media = 0
    media_bytes = 2097152
    text_heavy = False
    args = sys.argv[5:]
    i = 0
    while i < len(args):
        if args[i] == "--media" and i + 1 < len(args):
            media = int(args[i + 1]); i += 2
        elif args[i] == "--media-bytes" and i + 1 < len(args):
            media_bytes = int(args[i + 1]); i += 2
        elif args[i] == "--text-heavy":
            text_heavy = True; i += 1
        else:
            i += 1
    from pptx import Presentation
    from pptx.util import Emu

    if op == "open":
        prs = Presentation(deck)
        print(len(prs.slides), prs.slide_width, prs.slide_height)
    elif op == "extract":
        prs = Presentation(deck)
        lines = []
        for slide in prs.slides:
            lines.extend(shape_texts(slide))
        print("\n".join(lines))
    elif op == "replace_all":
        def replace_in_tf(tf):
            for para in tf.paragraphs:
                full = "".join(r.text for r in para.runs)
                if "slide" in full:
                    new_text = full.replace("slide", "deck")
                    for idx, r in enumerate(para.runs):
                        r.text = new_text if idx == 0 else ""
        prs = Presentation(deck)
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    replace_in_tf(shape.text_frame)
                if shape.has_table:
                    for row in shape.table.rows:
                        for cell in row.cells:
                            replace_in_tf(cell.text_frame)
        prs.save(out)
    elif op in ("edit1", "save"):
        prs = Presentation(deck)
        run = first_text_run(prs.slides[0])
        if run is not None:
            run.text = "BENCHEDIT"
        if op == "save":
            prs.save(out)
    elif op == "create":
        prs = Presentation()
        prs.slide_width = Emu(12192000)
        prs.slide_height = Emu(6858000)
        layout = prs.slide_layouts[1]
        for s in range(1, n + 1):
            slide = prs.slides.add_slide(layout)
            slide.shapes.title.text_frame.text = f"Slide {s}"
            body = slide.placeholders[1].text_frame
            body.text = f"Point 1 on slide {s}"
            if text_heavy:
                for p in range(1, 40):
                    para = body.add_paragraph()
                    para.text = f"Paragraph {p} of slide {s} with some plain text bold-{p} italic-{p}"
            else:
                for j in range(2, 6):
                    para = body.add_paragraph()
                    para.text = f"Point {j} on slide {s}"
            if media and s <= media:
                png = make_png_bytes(media_bytes, s * 7919)
                slide.shapes.add_picture(io.BytesIO(png), Emu(457200), Emu(1600200), Emu(8229600), Emu(4525962))
        prs.save(out)
    elif op == "preview1":
        print("N/A: python-pptx has no renderer", file=sys.stderr)
        return 42
    else:
        print(f"unknown op {op}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
