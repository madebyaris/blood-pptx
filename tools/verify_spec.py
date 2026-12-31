#!/usr/bin/env python3
"""v0.2 spec interop checks (harness only, not shipped code).

  1. `bppt new examples/quarterly.deck.md` builds; double-build SHA-256 equal.
  2. python-pptx opens it (slides/table/chart/notes asserted).
  3. LibreOffice (if present) converts to PDF + round-trips back to blood.
  4. One-shot LLM-card-shaped spec builds and passes python-pptx checks.
  5. `.deck.json` twin builds to a 4-slide deck.

Usage: python3 tools/verify_spec.py [--bppt PATH] [--require-libreoffice]
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd, timeout=300):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def py_deck(path, expect_slides):
    from pptx import Presentation

    prs = Presentation(path)
    assert len(prs.slides) == expect_slides, f"slides={len(prs.slides)} want={expect_slides}"
    texts, has_table, has_chart = [], False, False
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                texts.append(shape.text_frame.text)
            if shape.has_table:
                has_table = True
            if shape.has_chart:
                has_chart = True
    notes = [s.notes_slide.notes_text_frame.text for s in prs.slides if s.has_notes_slide]
    return "\n".join(texts), has_table, has_chart, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bppt", default=os.environ.get("BPPT", os.path.join(ROOT, "bench", ".bin", "bppt")))
    ap.add_argument("--require-libreoffice", action="store_true")
    args = ap.parse_args()
    bppt = args.bppt
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    failures = []

    def check(name, fn):
        try:
            fn()
            print(f"ok: {name}")
        except Exception as e:
            failures.append(f"{name}: {e}")
            print(f"FAIL: {name}: {e}")

    with tempfile.TemporaryDirectory() as td:
        deck = os.path.join(td, "quarterly.pptx")
        spec = os.path.join(ROOT, "examples", "quarterly.deck.md")

        def build():
            r = run([bppt, "new", spec, "-o", deck])
            assert r.returncode == 0, (r.stderr + r.stdout)[-1000:]

        def deterministic():
            deck2 = os.path.join(td, "quarterly2.pptx")
            r = run([bppt, "new", spec, "-o", deck2])
            assert r.returncode == 0
            h = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
            assert h(deck) == h(deck2), "double-build SHA-256 mismatch"

        def py():
            text, has_table, has_chart, notes = py_deck(deck, 4)
            assert "Q4 Engineering Review" in text, text[:500]
            assert "Key Highlights" in text
            assert has_table and has_chart
            assert any("Welcome" in t for t in notes), notes

        def lo():
            if not soffice:
                if args.require_libreoffice:
                    raise AssertionError("soffice missing")
                print("skip: LibreOffice not installed")
                return
            r = run([soffice, "--headless", "--convert-to", "pdf", "--outdir", td, deck])
            assert r.returncode == 0 and os.path.exists(deck.replace(".pptx", ".pdf")), r.stderr[-1000:]
            sub = os.path.join(td, "lo")
            os.makedirs(sub, exist_ok=True)
            r = run([soffice, "--headless", "--convert-to", "pptx", "--outdir", sub, deck])
            assert r.returncode == 0, r.stderr[-1000:]
            r2 = run([bppt, "extract-text", os.path.join(sub, os.path.basename(deck))])
            assert r2.returncode == 0 and "Q4 Engineering Review" in r2.stdout, r2.stdout[:500]

        def card():
            card_spec = os.path.join(td, "card.deck.md")
            with open(card_spec, "w") as f:
                f.write(CARD_SPEC)
            out = os.path.join(td, "card.pptx")
            r = run([bppt, "new", card_spec, "-o", out])
            assert r.returncode == 0, (r.stderr + r.stdout)[-1000:]
            text, _, has_chart, _ = py_deck(out, 2)
            assert "Card Deck" in text and has_chart

        def jsontwin():
            out = os.path.join(td, "quarterly-json.pptx")
            r = run([bppt, "new", os.path.join(ROOT, "examples", "quarterly.deck.json"), "-o", out])
            assert r.returncode == 0, (r.stderr + r.stdout)[-1000:]
            text, has_table, has_chart, _ = py_deck(out, 4)
            assert "Q4 Engineering Review" in text and has_table and has_chart

        check("bppt new quarterly.deck.md", build)
        check("deterministic double-build", deterministic)
        check("python-pptx opens spec deck", py)
        check("LibreOffice convert + roundtrip", lo)
        check("one-shot LLM-card spec", card)
        check(".deck.json twin", jsontwin)

    if failures:
        print(f"\nverify_spec: {len(failures)} FAILURE(S)")
        return 1
    print("\nverify_spec: ok")
    return 0


CARD_SPEC = """---
title: Card Deck
author: LLM
size: 16:9
theme:
  bg: #111827
  fg: #F9FAFB
  accent: #38BDF8
---
@layout: title
# Card Deck
## One-shot spec

:::notes
Built from the prompt card shape.
:::
---
@layout: two-column
# Data

@slot: left
| Metric | Value |
|---|---:|
| Latency | 12ms |

@slot: right
```chart bar title="Latency"
categories: Q1, Q2
series "ms": 12, 9
```
"""


if __name__ == "__main__":
    sys.exit(main())
