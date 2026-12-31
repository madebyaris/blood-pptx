# blood-pptx

[![CI](https://github.com/madebyaris/blood-pptx/actions/workflows/ci.yml/badge.svg)](https://github.com/madebyaris/blood-pptx/actions/workflows/ci.yml)
![Pure Blood](https://img.shields.io/badge/runtime-100%25%20pure%20Blood-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Pure-Blood PowerPoint (`.pptx` / PresentationML) library for the [Blood](https://github.com/anomalyco/blood) language (v0.0.28): **create, read, edit, lossless round-trip, and preview** files, with an API modeled on python-pptx. Also ships the `bppt` command-line tool.

```blood
let mut prs = blood_pptx.Presentation.new()
let s = prs.add_slide(0u64)?
let slide = prs.slide(s)?
let id = slide.add_textbox(mut prs, rect)?
slide.set_shape_text(mut prs, id.to_u32(), blood_pptx.TextFrame.plain("Hello"))?
prs.save("deck.pptx")?
```

## Dependencies (hard rule)

`blood-pptx` and the `bppt` CLI are **100% pure native Blood with zero outside runtime dependencies**:

- No C, no FFI/`extern`, no native code, no third-party Blood packages, and **no process spawning** — the library and CLI cannot shell out to python, LibreOffice, ImageMagick, or anything else. The CLI's package capabilities are `[.Fs, .Stdio, .Env]`; `.Process` is absent, so the compiler itself rejects any subprocess attempt.
- Only Blood `std` and Anomaly's own first-party `pkg/` shipped with the compiler (`source: .Blood`) are used:

| Package | Why |
|---|---|
| `zip` | OPC `.pptx` container read/write, ZIP64, raw DEFLATE via `std.compress.deflate`, lossless precompressed pass-through of untouched parts |
| `xml` | Bounded XML 1.0 scanner with spans/entity decoding/escaping; the lossless DOM in `src/xml_dom.blood` is built on it |
| `image` | PNG/JPEG/GIF/WebP/BMP probing (`inspect`), decoding/resampling pictures for preview, PNG encoding (`png_encode`) |
| `svg` | Analytic anti-aliased RGBA8 rasterizer for vector shapes, tables, charts, and glyph outlines (transitively uses `color` + `xml`) |
| `text.font` | Pure-Blood TrueType (`glyf`) parser: glyph metrics, kerning, outlines for preview text with the bundled Carlito font |

- Preview rendering (rasterization, text layout/outlines, PNG encoding) is pure Blood. Text uses bundled **Carlito** Regular & Bold (SIL OFL 1.1, metric-compatible with Calibri; subset to Latin + common punctuation — see `LICENSE-FONTS` and `tools/gen_font_data.py`).
- python-pptx and LibreOffice are used **only** in the test harness and CI (`tools/verify_interop.py`, `tools/gen_fixtures.py`) to check that output files open in real Office engines. They are never runtime dependencies.
- `tools/check_no_external_deps.py` is a CI gate that fails if `package.blood` gains a non-std/non-Anomaly dependency, if a manifest mentions FFI/`.Process`, or if shipped source uses `extern service`, `@export`/`@c_fn`/`@indirect`/`@objc`, `std.os.Libc`, `std.ffi`, `std.Unsafe`, or `std.sys.Process`. Run it with `--self-test` to prove it rejects deliberately bad cases.

## Installation

```sh
blood pkg add github:madebyaris/blood-pptx@v0.1.0
```

Requires Blood 0.0.28 (`toolchain: "0.0.28"` is pinned in `workspace.blood`).

## API

All types live in the `blood_pptx` namespace; preview types in `blood_pptx.preview`. Fallible functions fail with `blood_pptx.PptxError`. Slides are lightweight handles (`Slide { index }`); editing methods take the slide handle plus `mut prs`, e.g. `slide.add_textbox(mut prs, rect)`.

| Area | Type / function | Status |
|---|---|---|
| Create | `Presentation.new()`, `Presentation.new_with_size(w, h)` | ✅ 16:9 / custom blank decks |
| Open / save | `Presentation.from_bytes(bytes)`, `Presentation.open(path)` (needs `Fs`), `prs.to_bytes()`, `prs.save(path)` | ✅ untouched parts keep exact compressed bytes |
| Slide size | `prs.slide_width()`, `prs.slide_height()`, `prs.set_slide_size(w, h)` | ✅ |
| Slides | `prs.slide_count()`, `prs.slide(i)`, `prs.add_slide(layout_index)`, `prs.remove_slide(i)`, `prs.reorder_slide(from, to)` | ✅ 0-based indices |
| Masters/layouts | `prs.slide_masters()`, `prs.slide_layouts()` (name, type, placeholders) | ✅ read/list |
| Shapes | `slide.shapes(prs)` → `Shape` snapshots (AutoShape/TextBox/Picture/Table/Chart/Group/Connector/Unknown) | ✅ |
| Add shapes | `slide.add_textbox(prs, rect)`, `slide.add_autoshape(prs, preset, rect)`, `slide.add_connector(prs, kind, rect)`, `slide.add_picture(prs, bytes, rect)`, `slide.add_table(prs, rows, cols, rect)`, `slide.add_chart(prs, kind, data, rect)` | ✅ return shape id |
| Edit shapes | `slide.set_shape_text / set_shape_fill / set_shape_line / set_shape_rect / set_shape_table`, `slide.remove_shape`, `slide.shape_text` | ✅ |
| Text | `TextFrame` / `Paragraph` / `Run` / `FontStyle` (size, bold, italic, underline, color, typeface), alignment, bullets, spacing, margins, anchor; `TextFrame.plain(s)` | ✅ modeled on python-pptx |
| Pictures | PNG/JPEG/GIF/WebP/BMP/QOI/PPM/TGA/TIFF via `image.inspect`, stored under `ppt/media/` with CRC deduplication; native size at 96 DPI when rect size is 0 | ✅ |
| Tables | `Table`/`Row`/`Cell`, `Table.cell`, `Table.set_cell_text`, `Table.merge_cells`, cell fills | ✅ |
| Charts | `ChartKind` (Bar/Column/Line/Pie), `CategoryChartData`; writes DrawingML chart parts + embedded pure-Blood `.xlsx`; reads series/categories back from chart caches | ✅ |
| Notes | `slide.notes_text(prs)`, `slide.set_notes_text(prs, text)` (creates notes slide + notes master when needed) | ✅ |
| Background | `slide.background_color(prs)` (slide → layout → master), `slide.set_background_color(prs, color)` | ✅ solid only |
| Core properties | `prs.core_properties()`, `prs.set_core_properties(props)` (title/author/subject/keywords/comments/last-modified-by/created/modified) | ✅ |
| Extract / replace | `prs.extract_text(include_notes)`, `prs.replace_text_in(find, replace, only_slide)` (cross-run, preserves first run's formatting) | ✅ |
| Units | `Emu`, `Rect`, `RgbColor`, slide-size presets, conversions | ✅ |
| Preview | `blood_pptx.preview.render_slide_svg/rgba/png(prs, index, opts)` | ✅ see support matrix below |
| XML/OPC (advanced) | `XmlDoc`/`XmlElem` lossless DOM, `opc_*` part/relationship/content-type helpers, `Rel` | ✅ unknown elements and parts preserved |

### `bppt` CLI

```sh
blood build --release bppt.main -o bin/bppt

bppt info deck.pptx [--json]
bppt extract-text deck.pptx [--slide N] [--notes] [--format text|markdown|json]
bppt preview deck.pptx --slide N --out slide.png [--width 1280] [--format png|svg]
bppt replace-text deck.pptx --find OLD --replace NEW --out out.pptx [--slide N]
```

Slide numbers in the CLI are 1-based. `preview` infers PNG/SVG from `--out` when `--format` is omitted.

### Examples

`examples/` contains runnable programs (`blood run blood_pptx_examples.create_deck.main [out.pptx]`, etc.):

- `create_deck` — builds a 3-slide deck (text, shapes + picture, table + chart + notes)
- `edit_roundtrip` — opens a deck, replaces text, saves, re-opens and lists text
- `extract_text` — prints all slide text and notes
- `render_preview` — renders one slide to PNG

## Preview support & gaps

Supported: solid slide backgrounds (slide → layout → master fallback), core autoshapes (rect, rounded rect, ellipse, triangle, diamond, arrows, lines/connectors) with solid fill/stroke, text frames (wrap, margins, alignment, bullets/numbering, size, RGB color, bold via Carlito Bold, synthetic italic skew, underline), embedded raster pictures (PNG/JPEG/GIF/BMP/WebP…) with `a:srcRect` crop in Z-order, group shapes, tables (fills, borders, merged cells, cell text), basic bar/column/line/pie charts.

Known gaps (rendered as fallback or skipped, never fatal):

- Theme fonts and theme colors are approximated (all fonts map to bundled Carlito; scheme colors use the standard Office theme mapping); characters outside the bundled Latin subset render blank.
- No CJK/RTL/Arabic/Indic shaping or emoji (no GSUB/GPOS in `pkg/text/font`); no vertical/WordArt/3D text.
- Radial/picture/pattern fills, dashed strokes on closed shapes, shadows/glows/bevels, image rotation/clipping masks, EMF/WMF/SVG pictures, SmartArt, OLE, media, transitions/animations are not rendered (parts are preserved losslessly on round-trip).
- Complex preset geometries beyond the core set fall back to their bounding box; chart rendering is a simple vector plot (no axis titles/legends styling).

## Tests & interop

```sh
blood check && blood lint && blood test
python3 tools/check_no_external_deps.py --self-test
blood build --release bppt.main -o bin/bppt
```

- Unit tests per module (`*_tests.blood`, 38 tests) cover units, the XML DOM, OPC, presentation/slide ops, shapes/text, media/tables/charts, extract/replace, and preview (SVG structure + PNG pixel checks for shapes, text, tables, charts).
- Fixtures in `tests/fixtures/` (see `SOURCES.md` for provenance/licensing): a python-pptx-authored deck with injected unknown parts, and a LibreOffice-written conversion of it. PowerPoint/Keynote/Google Slides fixtures are not bundled — see `SOURCES.md` for why and what covers that gap instead.
- `tools/verify_interop.py` (harness only) opens generated/round-tripped decks with python-pptx and converts them with `libreoffice --headless --convert-to pdf`, asserting page counts and unknown-part preservation. CI runs all of this on every PR.

## Development notes

- `tools/gen_font_data.py` regenerates `src/preview/font_data.blood` from Carlito TTFs (Google Fonts) subset with fontTools; `tools/gen_fixtures.py` regenerates the test fixtures.
- Blood 0.0.28 has no formatter yet (`blood fmt` reports “formatting is not implemented yet”); `blood lint` is the style gate (`blood-lint.json` allows the clone-heavy value-DOM idioms documented there).
- Implementation corrections vs. the original plan (toolchain field placement, signature order, `let mut` removal, `.len()` methods, `<?xml?>` scanning as a Pi token, CLI `.Env` capability, slide-handle ownership shape) are recorded in the appendix of `PLAN.md`.

## License

MIT (see `LICENSE`). Bundled Carlito fonts are under the SIL Open Font License 1.1 (see `LICENSE-FONTS`). Test fixtures are CC0-1.0 (see `tests/fixtures/SOURCES.md`).


## v0.2 — performance, memory, declarative spec

- **Streaming path**: `Presentation.open_streaming(path)` reads only the ZIP
  central directory (media stays on disk, raw passthrough on save in 64 KiB
  chunks); `save` delegates to it for streaming decks. A 1,000-slide deck
  with 400 MB of media runs open/extract/edit/save in ~16 MB RSS
  (`bench/results/v0.2.json`). See `docs/MEMORY.md`.
- **Lazy slides + SAX extract**: slide XML parses on first use;
  `extract_text` streams via `pkg/xml` (no DOM). `opc_find` has index fast
  paths; part counters, layout list, presentation rels and content-types
  are cached instead of rescanned/reparsed per mutation.
- **Declarative spec**: `.deck.md` (primary) and 1:1 `.deck.json` compile to
  the same `DeckSpec` IR (`Presentation.from_spec` /
  `from_spec_file`); `bppt new spec.deck.md -o deck.pptx` with `line:col`
  errors, `--check` and `--json-errors`; output is byte-deterministic.
  Fluent `DeckBuilder` in `src/builder.blood`. Specs: `examples/quarterly.deck.md`;
  LLM prompt card: `docs/LLM-PROMPT-CARD.md` (33 lines).
- **Benchmarks**: `bench/` (gen corpus, runner with `ru_maxrss` RSS,
  python-pptx/pptxgenjs/Apache POI adapters, results + per-change
  before/after in `bench/results/CHANGES.md`). Benchmark and interop tools
  are harness-only (`bench/`, `tools/`) and never runtime dependencies —
  `tools/check_no_external_deps.py` gates this in CI.
