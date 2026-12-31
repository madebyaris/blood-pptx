#!/usr/bin/env python3
"""Test-harness-only interop validator (never a runtime dependency).

For every .pptx in the given directories:
  1. opens it with python-pptx and sanity-checks slides/shapes;
  2. converts it with `libreoffice --headless --convert-to pdf` and checks
     the PDF page count equals the slide count;
  3. when a deck carries the injected probe parts (customXml/item1.xml,
     <p:transition>), asserts they survived (lossless round-trip check).

Usage: python3 tools/verify_interop.py DIR [DIR...]
"""
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile

from pptx import Presentation


def pdf_pages(pdf_path: pathlib.Path) -> int:
    try:
        from pypdf import PdfReader

        return len(PdfReader(str(pdf_path)).pages)
    except ImportError:
        data = pdf_path.read_bytes()
        return len(re.findall(rb"/Type\s*/Page[^s]", data))


def check_file(path: pathlib.Path, tmp: pathlib.Path) -> list[str]:
    errors: list[str] = []
    try:
        prs = Presentation(str(path))
    except Exception as exc:  # noqa: BLE001 - report any open failure
        return [f"python-pptx cannot open: {exc}"]
    nslides = len(prs.slides)
    if nslides < 1:
        errors.append("deck has no slides")
    for idx, slide in enumerate(prs.slides, start=1):
        if len(slide.shapes) == 0:
            errors.append(f"slide {idx} has no shapes")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if "customXml/item1.xml" in names:
            probe = z.read("customXml/item1.xml")
            if b"42" not in probe:
                errors.append("customXml probe content changed")
            slide1 = z.read("ppt/slides/slide1.xml").decode("utf-8", "replace")
            if "<p:transition" not in slide1:
                errors.append("injected <p:transition> element was lost")
    result = subprocess.run(
        ["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(path)],
        capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0:
        errors.append(f"libreoffice conversion failed: {(result.stderr or result.stdout).strip()[:200]}")
        return errors
    pdf = tmp / (path.stem + ".pdf")
    if not pdf.exists() or pdf.stat().st_size == 0:
        errors.append("libreoffice produced no PDF")
        return errors
    pages = pdf_pages(pdf)
    if pages != nslides:
        errors.append(f"PDF page count {pages} != slide count {nslides}")
    return errors


def main(argv: list[str]) -> int:
    dirs = [pathlib.Path(a) for a in argv] or [pathlib.Path("tests/fixtures")]
    files: list[pathlib.Path] = []
    for d in dirs:
        if d.is_file():
            files.append(d)
        else:
            files.extend(sorted(d.glob("*.pptx")))
    if not files:
        print("FAIL: no .pptx files found to verify", file=sys.stderr)
        return 1
    failures = 0
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = pathlib.Path(tmp_name)
        for f in files:
            errors = check_file(f, tmp)
            if errors:
                failures += 1
                print(f"FAIL {f}:")
                for e in errors:
                    print(f"  - {e}")
            else:
                prs = Presentation(str(f))
                print(f"PASS {f} ({len(prs.slides)} slides, python-pptx + LibreOffice PDF ok)")
    print(f"verified {len(files)} file(s), {failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
