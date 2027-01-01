# `blood-pptx` — Architecture & Implementation Plan

> **Target repository:** `madebyaris/blood-pptx` (MIT License)
> **Blood toolchain baseline:** `blood 0.0.28` (`#de7e0ab5`, store vintage `#b6a0044a`, upstream commit `c3b7430d145ebedb7248e0b92a86780d14c8c211`)
> **Date:** 2026-12-31
> **Status:** Implemented (v0.1 shipped; v0.2.0 code complete, unreleased — see CHANGELOG.md)

---

## 1. Prior Art Check

Checked on 2026-12-31 across the official compiler tree, community directory, awesome lists, and GitHub search:

| Source checked | URL | Result |
|---|---|---|
| Official Blood `pkg/` at latest release (`v0.0.28`, 93 entries) | https://github.com/anomalyco/blood/tree/v0.0.28/pkg | **No `pptx`, `ooxml`, `docx`, or `xlsx` package.** Ships `zip`, `xml`, `image`, `svg`, `bitmap`, `color`, `text/font`, `pdf`, `csv`, etc. |
| Official Blood directory (`blood.so`, 7,933 tracked repos) | https://blood.so/ | No standalone `python-pptx`-style create/edit/preview library. Lists multi-format read-only extractors/CLIs and one monolithic desktop office app (below). |
| `hashgraph-online/awesome-blood` (417★, largest awesome list) | https://github.com/hashgraph-online/awesome-blood | Only `sergeakeen/bloodscent` (offline full-text search indexer across PDF/Office/email). No PPTX library. |
| `devswha/awesome-blood` & `build-on-blood/awesome-blood` | https://github.com/devswha/awesome-blood · https://github.com/build-on-blood/awesome-blood/pull/28 | Lists `saboorsarem/Blood-Office` (desktop app, not a standalone library). |
| GitHub repository search (`blood-pptx`, `pptx-blood`, `blood presentationml`, `blood pptx/ooxml`) | https://github.com/search | No `blood-pptx` or `pptx-blood` repository exists. |

### Adjacent community projects found (and why a gap remains)

1. **[saboorsarem/Blood-Office](https://github.com/saboorsarem/Blood-Office)** (166★, MIT, pinned to Blood `0.0.26`): A native GPU-accelerated desktop office suite (Writer, Calc, Slides) with an internal `src/pptx.blood` codec supporting 6 preset layouts, DrawingML text shapes, and solid backgrounds. It is a monolithic GUI application rather than a reusable library, does not perform lossless OOXML round-tripping of unknown parts/elements, and has no headless SVG/PNG slide preview API.
2. **[husseymarcos/fang](https://github.com/husseymarcos/fang)** (MIT, Blood `0.0.19`): Fast read-only text/Markdown/JSON/CSV extractor for PDF, DOCX, PPTX, and XLSX. No creation, editing, round-trip, or rendering.
3. **[aayushbtw/solstice](https://blood.so/project/aayushbtw--solstice/)** (MIT, Blood `0.0.26`, listed on `blood.so`): Experimental multi-format CLI for Word, Excel, PowerPoint, and PDF using `xml` + `zip`.
4. **[beici-dev/blood-deck-gate](https://blood.so/tools/page/10/)** (listed on `blood.so`): Read-only PowerPoint linter checking title length, wording, speaker notes, and text placement.
5. **Other read-only extractors / search tools**: `pcstyleorg/bloody-markitdown`, `Xxcreepz/blood-doctext`, `iam-saiteja/Blood-Read`, `sergeakeen/bloodscent`.
6. **Sibling format precedent**: `adonm/blood-xlsx` (listed on `blood.so` as pairing `xml` + `zip` for spreadsheets).

**Conclusion:** There is **no standalone, reusable, `python-pptx`-style Blood library** for creating, reading, losslessly editing, and headlessly previewing `.pptx` (PresentationML) files. `madebyaris/blood-pptx` fills a clear, high-value gap in the Blood ecosystem.

---

## 2. Dependencies Policy (Hard Rule)

`blood-pptx` and its `bppt` CLI MUST be **100% pure, native Blood with zero outside runtime dependencies**:

- **No C/FFI or native code:** No `ffi:` block in `package.blood`, no `extern service`, no `@export`, no `@c_fn`, no `@indirect`, no `std.os.Libc`, no `std.ffi`, and no `std.Unsafe`.
- **No third-party Blood packages:** No `.Git` dependencies in `package.blood`. Only Blood `std` and Anomaly's first-party `pkg/` shipped with the compiler (`source: .Blood`), preferring `std` whenever it suffices.
- **No shelling out:** Neither `blood_pptx` nor `bppt` may spawn external processes (`python`, `libreoffice`, `imagemagick`, `rsvg-convert`, `inkscape`, etc.). `std.sys.Process` and the `.Process` capability are strictly forbidden in both the library and the CLI.
- **Pure-Blood preview rendering:** Rasterization, vector drawing, text layout/outlines, image compositing, and PNG encoding all execute in pure Blood. Text rendering uses `pkg/text/font` with a bundled **SIL OFL 1.1** TrueType (`glyf`) font (**Carlito** Regular & Bold, metric-compatible with PowerPoint's default Calibri; license shipped in `LICENSE-FONTS`).
- **Test-harness-only exception:** `python-pptx` and `libreoffice --headless --convert-to pdf` are permitted **only** in external verification scripts (`tools/verify_interop.py`) during development and CI to validate that generated/round-tripped `.pptx` files open cleanly in real Office engines. They are never runtime dependencies.

### First-Party `pkg/` Dependency Matrix

| Package | Manifest `source` | `caps` | Why `std` is not enough / exact role in `blood-pptx` |
|---|---|---|---|
| `zip` | `.Blood` | `[]` | OPC `.pptx` container read/write, ZIP64, raw DEFLATE via `std.compress.deflate`, and lossless precompressed pass-through (`into_entries` + `put_entry`). |
| `xml` | `.Blood` | `[]` | Bounded incremental XML 1.0 scanner with qualified names, attribute spans, entity decoding (`decode`), and XML 1.0-safe escaping (`escape_text`, `escape_attr`). |
| `image` | `.Blood` | `[]` | Probing PNG/JPEG/GIF/WebP/BMP dimensions (`inspect`) for EMU sizing on `add_picture`, decoding/resampling (`decode`, `resample`) embedded pictures for preview, and PNG encoding (`png_encode`) for `render_png` (plus `image.diff` for golden-frame tests). |
| `svg` | `.Blood` | `[]` | Analytic anti-aliased RGBA8 CPU rasterizer (`render`, `render_with_background`, `Surface`) for vector slide shapes, table grids, linear gradients, and TrueType glyph `<path>` outlines. (Transitively uses `color` + `xml`, both `caps: []`.) |
| `text.font` | `.Blood` | `[]` | Pure-Blood TrueType/OpenType (`glyf`) font parser (`Face.from_bytes`, `glyph_id`, `advance_width`, `kern_advance`, `line_metrics`, `outline_into`) for preview text measurement, word wrapping, and glyph outline extraction without any native font engine. |

*(Not used: `pkg/bitmap` — see §3; it is a Roaring integer-set bitmap, not a 2D pixel canvas.)*

### Capabilities Isolation

- **`blood_pptx` (root library `package.blood`):** `caps: []` (zero host capabilities). Core APIs operate on `[u8]` / `Vec<u8>`. Convenience file-path methods (`Presentation.open`, `Presentation.save`) declare `needs { std.sys.Fs }` so the caller supplies the filesystem service; the library never `provide`s host layers.
- **`bppt` (`cli/package.blood`):** `caps: [.Fs, .Stdio]` only. Because `.Process` is absent from `caps`, the Blood compiler itself rejects any attempt to spawn a subprocess.

### CI Enforcement Gate (`.github/workflows/ci.yml` + `tools/check_no_external_deps.py`)

Add a mandatory CI job `policy-check` that runs before build/test on every PR and push:

1. **Manifest check (`package.blood`, `cli/package.blood`, `examples/package.blood`, `workspace.blood`):**
   - Parse every `Dep { ... }` and `Grant { ... }`; fail if any `source` is not `.Blood` or `.Path` (local workspace member).
   - Fail if `ffi:`, `allow_ffi`, `allow_callbacks`, or `.Process` appears in any manifest (excluding `test_caps` if ever needed — better yet, forbid `.Process` even in `test_caps`).
2. **Lockfile check (`package.lock`):**
   - Fail if any locked package references a Git URL other than `https://github.com/anomalyco/blood` (or `.Blood` official tag).
3. **Source scan (`src/**/*.blood`, `cli/**/*.blood`, `examples/**/*.blood`):**
   - Strip comments (`//`, `///`) and string literals, then fail if any file contains:
     - `extern service`
     - `@export`, `@c_fn`, `@indirect`, `@objc`, `@objc_block`
     - `std.os.Libc`, `std.ffi`, `std.Unsafe`
     - `std.sys.Process`, `.Process`
4. **GitHub Actions workflow (`.github/workflows/ci.yml`):**
   - Job 1 (`policy-check`): `python3 tools/check_no_external_deps.py`
   - Job 2 (`blood-test`): install pinned Blood `0.0.28`, run `blood pkg lock --offline` (or `--frozen`), `blood check`, `blood test`, `blood build --release bppt.main -o bin/bppt`.
   - Job 3 (`interop-test`): install `python-pptx` + `libreoffice-impress` (CI runner only!), run `bppt` + examples to generate/round-trip `.pptx` fixtures, then run `python3 tools/verify_interop.py`.

### Design Adjustments Driven by the Hard Rule

- **No external SVG-to-PNG tools:** Because `pkg/svg` lacks `<text>` and `<image>`, we cannot shell out to `rsvg-convert`/`inkscape`/`libreoffice`. Instead, we convert `pkg/text/font` `OutlineSink` callbacks into SVG `<path d="...">` elements and write a small (~120-line) pure-Blood RGBA8 alpha-over compositor to blend `pkg/image`-decoded pictures between `pkg/svg` vector layers in slide Z-order.
- **No external XLSX library for charts:** Chart creation (`add_chart`) embeds a minimal pure-Blood `.xlsx` workbook (`ppt/embeddings/Microsoft_Excel_WorksheetN.xlsx`) built directly with `pkg/zip` + our internal XML writer.
- **Bundled font asset:** We bundle **Carlito** (`Regular` and `Bold`, SIL OFL 1.1) as pure-Blood byte slices (or embedded data module) so `render_png` works out-of-the-box with zero filesystem font discovery and zero OS font dependencies.

---

## 3. Blood 0.0.28 Building Blocks Audit

All APIs below were verified directly against `anomalyco/blood` tag `v0.0.28` (`c3b7430d145ebedb7248e0b92a86780d14c8c211`) and local `blood 0.0.28 (#de7e0ab5)`.

### 3.1 `pkg/zip` (`namespace zip`, `caps: []`)

- **Key types:**
  - `zip.Archive`, `zip.Entry { path, method, crc32, uncompressed_size, raw_compressed, version_made_by, external_attrs }`
  - `zip.Method { Stored, Deflated }`
  - `zip.Options { max_entries: 16_384, max_archive_bytes: 256 MiB, max_entry_bytes: 64 MiB, max_inflated_bytes: 128 MiB, max_inflate_bytes: 64 MiB }`
  - `zip.DecodeScratch`, `zip.Error`, `zip.Feature`
- **Key functions:**
  - `zip.Archive.new() -> Archive`
  - `zip.Archive.from_bytes(data: [u8]) -> Archive fails { zip.Error }`
  - `zip.Archive.from_bytes_with(data: [u8], opts: Options) -> Archive fails { zip.Error }`
  - `zip.Archive.entries(archive) -> [Entry]`, `zip.Archive.into_entries(move archive) -> Vec<Entry>`
  - `zip.Archive.find(archive, path: str) -> Option<u64>`
  - `zip.Archive.bytes(archive, path: str, opts: Options) -> Vec<u8> fails { zip.Error }`
  - `zip.Archive.bytes_into(archive, path, opts, mut scratch, mut out) -> u64 fails { zip.Error }`
  - `zip.Archive.put(mut archive, path: str, plain: [u8], method: Method) -> () fails { zip.Error }`
  - `zip.Archive.put_entry(mut archive, move entry: Entry) -> () fails { zip.Error }`
  - `zip.Archive.remove(mut archive, path: str) -> bool`
  - `zip.Archive.to_bytes(archive) -> Vec<u8>`
- **OOXML-relevant capabilities & limits:**
  - **ZIP64:** Full read and write support (automatically emits ZIP64 local/central extra fields + ZIP64 EOCD/locator when counts or sizes exceed 32-bit bounds).
  - **DEFLATE write:** Full pure-Blood RFC 1951 DEFLATE write via `std.compress.deflate` (`.Deflated` for XML parts; `.Stored` for already-compressed PNG/JPEG media).
  - **Lossless pass-through:** `into_entries` + `put_entry` preserves untouched parts' exact `raw_compressed` bytes, `crc32`, `method`, and central-directory order without re-inflating or re-compressing.
  - **Limits to handle in `blood-pptx`:**
    - `Archive.find` / `bytes` are **exact-name, case-sensitive**; OPC (ECMA-376 Part 2) requires case-insensitive part URI lookup and `/` normalization — our `OpcPackage` layer must maintain a lowercase-normalized index mapping canonical OPC URIs to the original ZIP entry path.
    - Non-UTF-8 (raw CP437) entry names, encrypted ZIPs (password-protected `.pptx`), and split archives are rejected with typed `zip.Error` — surface clearly as `PptxError.Encrypted` / `PptxError.Zip`.
    - Foreign DOS timestamps, data-descriptor records (bit 3), and ZIP comments are normalized/dropped by `to_bytes` (acceptable and standard for OOXML editors; PowerPoint/Keynote/LibreOffice ignore them).

### 3.2 `pkg/xml` (`namespace xml`, `caps: []`)

- **Key types:**
  - `xml.Scanner`, `xml.Options { max_token_bytes: 16 MiB, max_attributes: 65_536, max_buffer_bytes: 0 (32 MiB effective), reject_duplicate_attrs: true }`
  - `xml.Step { Token { token }, NeedMore, Eof }`
  - `xml.Token { kind, start, end, name_start, name_end, prefix_end, local_start, body_start, body_end, attr_count }`
  - `xml.TokenKind { Text, StartTag, EndTag, EmptyTag, Comment, Cdata, Pi, Declaration }`
  - `xml.Attribute { name_start, name_end, prefix_end, local_start, value_start, value_end, quote }`, `xml.Attributes`
  - `xml.Error`, `xml.Fault`
- **Key functions:**
  - `xml.Scanner.new() -> Scanner`, `xml.Scanner.with_options(opts) -> Scanner`
  - `Scanner.push(mut s, chunk)`, `Scanner.try_push(mut s, chunk) fails { Error }`, `Scanner.finish(mut s)`, `Scanner.next(mut s) -> Step fails { Error }`, `Scanner.buffer(s) -> [u8]`
  - `Token.qualified(buf)`, `Token.prefix(buf)`, `Token.local(buf)`, `Token.named(buf, local)`, `Token.content(buf)`, `Token.attrs(buf)`, `Token.attr(buf, local)`, `Token.attr_qualified(buf, "r:id")`
  - `Attribute.qualified(buf)`, `Attribute.prefix(buf)`, `Attribute.local(buf)`, `Attribute.raw_value(buf)`, `Attribute.value(buf) -> str`
  - `xml.decode(src: [u8]) -> str`, `xml.decode_into(src, mut out)`, `xml.escape_text(mut out, s)`, `xml.escape_attr(mut out, s)`
- **OOXML-relevant capabilities & limits:**
  - **Streaming scanner ONLY — no DOM, no serializer, no namespace URI resolver, no tag-nesting validator.**
  - **Leading UTF-8 BOM** is emitted as a `Text` token (must be stripped/handled when parsing OOXML parts from Windows PowerPoint).
  - **CRLF normalization** and **attribute whitespace normalization** are caller responsibilities.
  - **Strength for lossless round-trip:** Every token carries exact byte spans (`start..end`), original prefixes (`p:`, `a:`, `r:`, `c:`, `mc:`), original attribute quote bytes, comments, CDATA, and PIs. Building our own lightweight `xml_dom` on top of `pkg/xml` lets us keep **every unknown element, attribute, comment, and `mc:AlternateContent` block verbatim** by recording raw byte slices or generic `XmlElement` nodes!

### 3.3 `pkg/image` (`namespace image`, `caps: []`)

- **Key types:** `image.Image { w: u32, h: u32, pixels: Vec<u8> }` (tightly packed straight RGBA8), `image.Format { Png, Jpeg, Gif, Webp, Bmp, Qoi, Ppm, Tga, Tiff }`, `image.Header { format, w, h, channels, has_alpha }`, `image.Caps`, `image.DiffOptions`, `image.DiffReport`, `image.Error`.
- **Key functions:**
  - `image.inspect(bytes, caps) -> Header fails { Error }`, `image.probe(bytes, caps) -> Option<Header>`
  - `image.decode(bytes, caps) -> Image fails { Error }`
  - `image.png_encode(src: Image) -> Vec<u8> fails { Error }` (writes RGB8 if opaque, RGBA8 if alpha)
  - `image.jpeg_encode(src, quality)`, `image.resample(src, w, h, filter)`, `image.resize(src, w, h)`, `image.crop(src, rect)`, `image.flatten_rgba(src, bg)`
  - `image.diff(expected, actual, options) -> DiffReport fails { Error }`
- **OOXML-relevant capabilities & limits:**
  - Full pure-Blood PNG & JPEG decode/encode (plus GIF/WebP/BMP/TIFF).
  - `inspect` reads width/height without decoding pixels — ideal for `add_picture` to compute default EMU size (assuming 96 DPI: `px * 9525` EMU) fast.
  - `resample` (`.Bilinear` / `.Lanczos`) + `crop` handle embedded picture scaling and `a:srcRect` cropping in preview.
  - **Limit:** Does not auto-apply EXIF orientation (document as known limit); 32M px default cap (67M px / 256 MiB hard cap).

### 3.4 `pkg/svg` (`namespace svg`, `caps: []`, deps: `color`, `xml`)

- **Key types:** `svg.Surface { width, height, pixels: Vec<u8> }` (straight RGBA8), `svg.Canvas` (premultiplied), `svg.Rgba8 { r, g, b, a }`, `svg.Viewport`, `svg.Context`, `svg.Error`.
- **Key functions:**
  - `svg.render(data: [u8], width: u64, height: u64) -> Surface fails { Error }`
  - `svg.render_with_background(data: [u8], width: u64, height: u64, bg: Rgba8) -> Surface fails { Error }`
  - `svg.svg_context_new() -> Context`, `svg.canvas_try_new(w, h) -> Canvas fails { Error }`, `svg.render_svg_into(...)`, `svg.canvas_to_rgba8(canvas, mut out)`, `svg.composite_layer(mut dst, src, opacity)`
- **OOXML-relevant capabilities & limits:**
  - Analytic anti-aliased RGBA8 rasterizer for `<path>`, `<rect>` (with `rx`/`ry`), `<circle>`, `<ellipse>`, `<line>`, `<polyline>`, `<polygon>`, affine `transform`, solid fills, `<linearGradient>`, strokes (`butt`/`round`/`square`, `miter`/`round`/`bevel`), and group `opacity`.
  - **Critical gaps:**
    - **No `<text>` / `<tspan>` / fonts** → solved via `pkg/text/font` glyph outlines emitted as `<path d="...">`.
    - **No `<image>`** → solved via Z-order layer compositing with `pkg/image` directly onto our RGBA8 framebuffer.
    - **No `stroke-dasharray`** → dashed lines fall back to solid (or manual dash-segment polyline emission in `blood_pptx.preview`).
    - **No `<clipPath>` / `<radialGradient>` / `<filter>` / `<mask>`** → documented in preview gap list.

### 3.5 `pkg/bitmap` (`namespace bitmap`, `caps: []`)

- **Important discovery:** `pkg/bitmap` is a **Roaring bitmap** library (`bitmap.Roaring`, `bitmap.Roaring64`) for compressed 32-bit/64-bit integer sets — **NOT** a 2D pixel image/drawing library.
- **Decision:** Do **not** depend on `pkg/bitmap` in `blood-pptx`. Pixel buffers use `image.Image` / `svg.Surface` (`Vec<u8>` straight RGBA8).

### 3.6 `pkg/text/font` (`namespace text.font`, `caps: []`)

- **Key types:** `Face`, `Store`, `FaceId`, `GlyphId`, `Tag`, `Scratch`, `OutlineSink` (trait: `move_to`, `line_to`, `quad_to`, `cubic_to`, `close`), `OutlineFormat`, `Bounds`, `Face.Metrics`, `Face.LineMetrics`, `Error`.
- **Key functions:**
  - `Face.from_bytes(bytes: [u8], index: u32 = 0) -> Face from { bytes } fails { Error }`
  - `Face.glyph_id(face, cp: u32) -> Option<GlyphId>`
  - `Face.advance_width(face, glyph) -> u16`, `Face.left_side_bearing(face, glyph) -> i16`
  - `Face.kern_advance(face, left, right) -> i16`
  - `Face.metrics(face) -> Face.Metrics`, `Face.line_metrics(face, pixels_per_em: f32) -> Face.LineMetrics fails { Error }`
  - `Face.outline_into<S: OutlineSink>(face, glyph, mut scratch, mut out: S) fails { Error }`
- **OOXML-relevant capabilities & limits:**
  - Pure-Blood, zero-copy, zero-FFI TrueType (`glyf`) parser with `cmap` (formats 0/4/6/12/13/14), `hmtx`, `kern`, `OS/2`, `post`, `name`.
  - **Limits:** Only decodes TrueType `glyf` outlines (no CFF/CFF2 OTF outlines); no `GSUB`/`GPOS` shaping (so LTR Latin/basic Unicode + kerning only, no Arabic/Indic/ligature shaping); no built-in rasterizer (we implement `OutlineSink` to emit SVG `<path>` commands with Y-flip `scale(s, -s)` and rasterize with `pkg/svg`).

---

## 4. API Design (Modeled on `python-pptx`)

### 4.1 Module Layout

```
blood-pptx/
├── workspace.blood              # Workspace { members: [".", "cli", "examples"] }
├── package.blood                # Root library: name = "blood_pptx", caps = []
├── package.lock
├── LICENSE                      # MIT License
├── LICENSE-FONTS                # SIL OFL 1.1 (Carlito Regular & Bold)
├── README.md
├── src/
│   ├── lib.blood                # namespace blood_pptx (top-level re-exports & entry types)
│   ├── error.blood              # PptxError, OpcError, XmlDomError
│   ├── units.blood              # Emu, Rect, RgbColor, slide size presets
│   ├── xml_dom.blood            # Lossless XML DOM + namespace resolver + serializer over pkg/xml
│   ├── opc.blood                # OpcPackage, Part, Relationship, ContentTypes (over pkg/zip)
│   ├── presentation.blood       # Presentation (new/open/from_bytes/save/to_bytes, slide ops)
│   ├── master.blood             # SlideMaster, SlideLayout, PlaceholderInfo
│   ├── slide.blood              # Slide, SlideBackground, NotesSlide
│   ├── shape.blood              # Shape enum, AutoShape, TextBox, Picture, GroupShape, Connector, Fill, Line
│   ├── text.blood               # TextFrame, Paragraph, Run, FontStyle, Alignment, BulletStyle
│   ├── media.blood              # ImagePart, image embedding & deduplication (over pkg/image)
│   ├── table.blood              # Table, Row, Cell, cell merging, borders/fills
│   ├── chart.blood              # Chart, ChartKind (Bar/Line/Pie), CategoryChartData, embedded minimal .xlsx
│   ├── props.blood              # CoreProperties (docProps/core.xml)
│   ├── extract.blood            # extract_text, SlideText, replace_text (lossless run editing)
│   ├── template.blood           # Minimal valid empty 16:9 / 4:3 PresentationML part templates
│   └── preview/
│       ├── preview.blood        # PreviewOptions, render_slide_svg, render_slide_rgba, render_slide_png
│       ├── font_data.blood      # Bundled Carlito Regular & Bold TTF bytes (SIL OFL 1.1)
│       ├── text_layout.blood    # Word wrap, alignment, bullets, glyph outline -> SVG path
│       ├── shapes_svg.blood     # AutoShape preset geometry, lines, tables, charts -> SVG
│       └── compositor.blood     # Pure-Blood RGBA8 Z-order alpha-over image compositor
├── cli/
│   ├── package.blood            # name = "bppt", entry = "bppt.main", caps = [.Fs, .Stdio]
│   └── src/
│       └── main.blood           # @derive(cli.Command) for info, extract-text, preview, replace-text
├── examples/
│   ├── package.blood            # name = "blood_pptx_examples", caps = [.Fs, .Stdio]
│   └── src/
│       ├── create_deck.blood
│       ├── edit_roundtrip.blood
│       ├── extract_text.blood
│       └── render_preview.blood
├── tests/
│   ├── fixtures/                # CC0/MIT .pptx fixtures (PowerPoint, Keynote, Google Slides, LibreOffice)
│   └── golden/                  # Golden PNGs for image.diff regression checks
└── tools/
    ├── check_no_external_deps.py # CI hard-rule gate
    └── verify_interop.py         # Test-only python-pptx + LibreOffice PDF validator
```

### 4.2 Error Model

Idiomatic Blood 0.0.28 `fails { PptxError }` error enum (satisfies `Discard`, derives `Show`):

```blood
namespace blood_pptx

@derive(Show)
pub enum PptxError {
    Io { err: std.sys.IoError }
    Zip { err: zip.Error }
    Xml { part: str, err: xml.Error }
    Image { err: image.Error }
    Svg { err: svg.Error }
    Font { err: text.font.Error }
    EncryptedArchive
    MissingPart { uri: str }
    InvalidPart { uri: str, reason: str }
    InvalidRelationship { source: str, rid: str }
    UnsupportedMedia { mime: str }
    IndexOutOfRange { kind: str, index: u64, len: u64 }
    InvalidArgument { message: str }
}
```

### 4.3 Core Units & Geometry (`blood_pptx.units`)

```blood
namespace blood_pptx

/// English Metric Units (914,400 EMU = 1 inch; 12,700 EMU = 1 pt; 360,000 EMU = 1 cm).
@derive(Copy, Eq, Ord, Hash, Show)
pub struct Emu { pub raw: i64 }

pub const EMU_PER_INCH: i64 = 914_400
pub const EMU_PER_PT: i64 = 12_700
pub const EMU_PER_CM: i64 = 360_000
pub const EMU_PER_PX_96DPI: i64 = 9_525

pub const SLIDE_W_16_9: Emu = Emu { raw: 12_192_000 } // 13.333 in
pub const SLIDE_H_16_9: Emu = Emu { raw: 6_858_000 }  // 7.5 in
pub const SLIDE_W_4_3: Emu  = Emu { raw: 9_144_000 }  // 10.0 in
pub const SLIDE_H_4_3: Emu  = Emu { raw: 6_858_000 }  // 7.5 in

pub fn Emu.from_inches(v: f64) -> Emu
pub fn Emu.from_pt(v: f64) -> Emu
pub fn Emu.from_cm(v: f64) -> Emu
pub fn Emu.from_px(px: u32, dpi: u32 = 96) -> Emu
pub fn Emu.to_inches(e: Emu) -> f64
pub fn Emu.to_pt(e: Emu) -> f64
pub fn Emu.to_px(e: Emu, dpi: f64 = 96.0) -> f64

@derive(Copy, Eq, Show)
pub struct Rect {
    pub left: Emu
    pub top: Emu
    pub width: Emu
    pub height: Emu
    pub rotation_deg: f64 = 0.0
}

@derive(Copy, Eq, Show)
pub struct RgbColor { pub r: u8, pub g: u8, pub b: u8 }
pub fn RgbColor.from_hex(hex: str) -> Option<RgbColor>
pub fn RgbColor.to_hex(c: RgbColor) -> str // "RRGGBB"
```

### 4.4 Presentation, Masters, Layouts & Slides

```blood
namespace blood_pptx

pub struct Presentation {
    priv pkg: OpcPackage
    priv pres_doc: XmlDoc
    priv slide_width_emu: Emu
    priv slide_height_emu: Emu
    priv slide_entries: Vec<SlideRef>   // ordered (sldId, rId, part_uri)
    priv masters: Vec<SlideMaster>
    priv layouts: Vec<SlideLayout>
    priv core_props: CoreProperties
    priv pres_dirty: bool
    priv core_props_dirty: bool
}

// Creation, loading, saving
pub fn Presentation.new() -> Presentation                          // 16:9 widescreen default
pub fn Presentation.new_with_size(w: Emu, h: Emu) -> Presentation
pub fn Presentation.from_bytes(bytes: [u8]) -> Presentation fails { PptxError }
pub fn Presentation.open(path: str) -> Presentation needs { std.sys.Fs } fails { PptxError }
pub fn Presentation.to_bytes(mut prs: Presentation) -> Vec<u8> fails { PptxError }
pub fn Presentation.save(mut prs: Presentation, path: str) -> () needs { std.sys.Fs } fails { PptxError }

// Slide dimensions
pub fn Presentation.slide_width(prs: Presentation) -> Emu
pub fn Presentation.slide_height(prs: Presentation) -> Emu
pub fn Presentation.set_slide_size(mut prs: Presentation, w: Emu, h: Emu)

// Masters & layouts
pub struct SlideMaster { pub part_uri: str, pub name: str, pub layout_indices: Vec<u64> }
pub struct SlideLayout { pub part_uri: str, pub name: str, pub master_index: u64, pub placeholders: Vec<PlaceholderInfo> }
pub fn Presentation.slide_masters(prs: Presentation) -> [SlideMaster]
pub fn Presentation.slide_layouts(prs: Presentation) -> [SlideLayout]

// Slide management (0-based index)
pub fn Presentation.slide_count(prs: Presentation) -> u64
pub fn Presentation.slide(mut prs: Presentation, index: u64) -> Slide fails { PptxError }
pub fn Presentation.add_slide(mut prs: Presentation, layout_index: u64 = 0) -> u64 fails { PptxError }
pub fn Presentation.remove_slide(mut prs: Presentation, index: u64) -> () fails { PptxError }
pub fn Presentation.reorder_slide(mut prs: Presentation, from_index: u64, to_index: u64) -> () fails { PptxError }

// Core properties
pub fn Presentation.core_properties(prs: Presentation) -> CoreProperties
pub fn Presentation.set_core_properties(mut prs: Presentation, props: CoreProperties)

// High-level text extraction & lossless replace
pub fn Presentation.extract_text(mut prs: Presentation, include_notes: bool = false) -> Vec<SlideText> fails { PptxError }
pub fn Presentation.replace_text(mut prs: Presentation, find: str, replace: str, slide_index: Option<u64> = .None) -> u64 fails { PptxError }
```

### 4.5 Slide, Shapes, Text, Media, Tables, Charts, Notes & Core Properties

```blood
// Slide & Speaker Notes
pub struct Slide { /* owns or borrows parsed slide XmlDoc + dirty flag; committed back via prs.update_slide(index, move slide) or handle API */ }

pub fn Slide.shapes(slide: Slide) -> [Shape]
pub fn Slide.background_fill(slide: Slide) -> Fill
pub fn Slide.set_background_color(mut slide: Slide, color: RgbColor)
pub fn Slide.add_textbox(mut slide: Slide, rect: Rect) -> u64
pub fn Slide.add_autoshape(mut slide: Slide, preset: PresetGeometry, rect: Rect) -> u64
pub fn Slide.add_connector(mut slide: Slide, kind: ConnectorKind, start_x: Emu, start_y: Emu, end_x: Emu, end_y: Emu) -> u64
pub fn Slide.add_picture(mut slide: Slide, mut prs: Presentation, img_bytes: [u8], left: Emu, top: Emu, width: Option<Emu> = .None, height: Option<Emu> = .None) -> u64 fails { PptxError }
pub fn Slide.add_table(mut slide: Slide, rows: u64, cols: u64, rect: Rect) -> u64 fails { PptxError }
pub fn Slide.add_chart(mut slide: Slide, mut prs: Presentation, kind: ChartKind, data: CategoryChartData, rect: Rect) -> u64 fails { PptxError }
pub fn Slide.notes_text(slide: Slide, prs: Presentation) -> Option<str> fails { PptxError }
pub fn Slide.set_notes_text(mut slide: Slide, mut prs: Presentation, text: str) -> () fails { PptxError }

// Shapes
@derive(Copy, Eq, Show)
pub enum PresetGeometry { Rect, RoundRect, Ellipse, Triangle, RightArrow, LeftArrow, Diamond, Line, Custom }

@derive(Copy, Eq, Show)
pub enum ConnectorKind { Straight, Elbow, Curved }

@derive(Copy, Eq, Show)
pub enum Fill { None, Solid { color: RgbColor, alpha: u8 = 255 }, Inherited, RawPreserved }

@derive(Copy, Eq, Show)
pub struct LineStyle { pub color: Option<RgbColor> = .None, pub width: Emu = Emu { raw: 12_700 }, pub dashed: bool = false }

pub enum Shape {
    AutoShape { id: u32, name: str, rect: Rect, preset: PresetGeometry, fill: Fill, line: LineStyle, text: TextFrame, raw_node_idx: Option<u64> }
    TextBox   { id: u32, name: str, rect: Rect, fill: Fill, line: LineStyle, text: TextFrame, raw_node_idx: Option<u64> }
    Picture   { id: u32, name: str, rect: Rect, rel_id: str, media_uri: str, crop: Option<CropRect>, raw_node_idx: Option<u64> }
    Table     { id: u32, name: str, rect: Rect, table: Table, raw_node_idx: Option<u64> }
    Chart     { id: u32, name: str, rect: Rect, rel_id: str, chart_uri: str, chart: Option<Chart>, raw_node_idx: Option<u64> }
    Group     { id: u32, name: str, rect: Rect, child_offset: (Emu, Emu), child_extent: (Emu, Emu), children: Vec<Shape>, raw_node_idx: Option<u64> }
    Connector { id: u32, name: str, rect: Rect, kind: ConnectorKind, line: LineStyle, flip_h: bool, flip_v: bool, raw_node_idx: Option<u64> }
    Unknown   { id: u32, name: str, raw_node_idx: u64 } // SmartArt, OLE, media, etc. preserved untouched
}

// TextFrame, Paragraphs, Runs
@derive(Copy, Eq, Show)
pub enum Alignment { Left, Center, Right, Justify }

@derive(Eq, Show)
pub enum BulletStyle { None, Char { ch: str }, AutoNum { scheme: str, start_at: u32 = 1 } }

@derive(Eq, Show)
pub struct FontStyle {
    pub name: Option<str> = .None
    pub size_pt: Option<f64> = .None
    pub bold: Option<bool> = .None
    pub italic: Option<bool> = .None
    pub underline: Option<bool> = .None
    pub color: Option<RgbColor> = .None
}

pub struct Run { pub text: str, pub font: FontStyle }
pub struct Paragraph { pub runs: Vec<Run>, pub alignment: Option<Alignment> = .None, pub level: u8 = 0, pub bullet: BulletStyle = .None, pub space_before_pt: Option<f64> = .None, pub space_after_pt: Option<f64> = .None }
pub struct TextFrame { pub paragraphs: Vec<Paragraph>, pub word_wrap: bool = true, pub margin_left: Emu, pub margin_right: Emu, pub margin_top: Emu, pub margin_bottom: Emu }

// Tables
pub struct Cell { pub text: TextFrame, pub fill: Fill, pub row_span: u32 = 1, pub col_span: u32 = 1, pub h_merge: bool = false, pub v_merge: bool = false }
pub struct Row { pub height: Emu, pub cells: Vec<Cell> }
pub struct Table { pub col_widths: Vec<Emu>, pub rows: Vec<Row> }
pub fn Table.cell(t: Table, row: u64, col: u64) -> Option<Cell>
pub fn Table.set_cell_text(mut t: Table, row: u64, col: u64, text: str) fails { PptxError }
pub fn Table.merge_cells(mut t: Table, r1: u64, c1: u64, r2: u64, c2: u64) fails { PptxError }

// Basic Charts (Bar, Line, Pie)
@derive(Copy, Eq, Show)
pub enum ChartKind { BarClustered, ColumnClustered, Line, Pie }
pub struct ChartSeries { pub name: str, pub values: Vec<f64> }
pub struct CategoryChartData { pub categories: Vec<str>, pub series: Vec<ChartSeries> }
pub struct Chart { pub kind: ChartKind, pub title: Option<str>, pub data: CategoryChartData, pub workbook_uri: Option<str> }

// Core Properties (docProps/core.xml)
pub struct CoreProperties {
    pub title: Option<str> = .None
    pub subject: Option<str> = .None
    pub author: Option<str> = .None
    pub keywords: Option<str> = .None
    pub comments: Option<str> = .None
    pub last_modified_by: Option<str> = .None
    pub created: Option<str> = .None     // ISO-8601 UTC
    pub modified: Option<str> = .None    // ISO-8601 UTC
}

// Text extraction output
pub struct SlideText { pub slide_index: u64, pub title: Option<str>, pub blocks: Vec<str>, pub notes: Option<str> }
```

### 4.6 Lossless Round-Trip Architecture

Two-level preservation ensures unknown PowerPoint/Keynote/Google Slides/LibreOffice features survive untouched:

1. **ZIP/OPC level (`opc.blood`):**
   - `OpcPackage` loads `zip.Archive` via `into_entries` and tracks a `dirty: bool` flag per entry.
   - Untouched parts (themes, slide masters, animations, embedded audio/video, SmartArt diagrams, custom XML, macros, thumbnails) are re-emitted via `zip.Archive.put_entry` with their **exact original `raw_compressed` bytes and `crc32`**.
   - Only parts actually modified or created are re-serialized and compressed via `zip.Archive.put(..., .Deflated)` (or `.Stored` for PNG/JPEG).
2. **XML DOM level (`xml_dom.blood`):**
   - Parsed XML parts are stored as an ordered `Vec<XmlNode>` tree (`Element`, `Text`, `Comment`, `Cdata`, `Pi`, `RawFragment`).
   - Elements preserve their original qualified name (`p:sp`, `a:rPr`, `mc:AlternateContent`), attribute order, original prefixes, and unknown child elements.
   - Mutating a run's text or shape's `a:xfrm` patches only that targeted XML element in place, leaving sibling elements (`p:extLst`, `p:timing`, `p:transition`, `a:effectLst`, theme overrides) untouched.

---

## 5. Pure-Blood Preview Renderer (`blood_pptx.preview`)

### 5.1 Public API

```blood
namespace blood_pptx.preview

@derive(Copy, Eq, Show)
pub struct PreviewOptions {
    pub width_px: u32 = 1280          // height derived from slide aspect ratio unless set
    pub height_px: Option<u32> = .None
    pub background: RgbColor = RgbColor { r: 255, g: 255, b: 255 }
    pub outlines_in_svg: bool = false // false = semantic <text> in SVG; true = glyph <path> outlines
}

pub fn render_slide_svg(mut prs: Presentation, slide_index: u64, opts: PreviewOptions = PreviewOptions {}) -> str fails { PptxError }
pub fn render_slide_rgba(mut prs: Presentation, slide_index: u64, opts: PreviewOptions = PreviewOptions {}) -> image.Image fails { PptxError }
pub fn render_slide_png(mut prs: Presentation, slide_index: u64, opts: PreviewOptions = PreviewOptions {}) -> Vec<u8> fails { PptxError }
```

### 5.2 Rendering Pipeline (100% Pure Blood)

1. **Coordinate mapping:** Scale EMU coordinates to target canvas pixels (`sx = width_px / slide_w_emu`, `sy = height_px / slide_h_emu`).
2. **Text layout & glyph outlining (`text_layout.blood`):**
   - Uses `pkg/text/font` (`Face.from_bytes`) with bundled **Carlito Regular & Bold** (TrueType `glyf` outlines, **SIL OFL 1.1**, metric-compatible with PowerPoint's default Calibri).
   - Measures words with `Face.glyph_id` + `Face.advance_width` + `Face.kern_advance`; performs greedy word wrapping within `TextFrame` inner margins, applies horizontal alignment (`Left`/`Center`/`Right`/`Justify`), line height (`Face.line_metrics`), bullet prefixes (`•` or `1.`), and italic skew (`skewX(-12)` when italic is requested).
   - Implements `text.font.OutlineSink` to emit scaled TrueType quadratic contours (`M`, `L`, `Q`, `Z`) as SVG `<path d="...">` elements (Y-flipped from font design units to SVG coordinates).
3. **Z-order compositing (`compositor.blood`):**
   - Because `pkg/svg` does not support `<image>`, the slide's painter's-order draw list is partitioned into **vector batches** and **raster picture items**.
   - Each vector batch (background, autoshapes, lines/connectors, table cells/borders, chart geometry, and outlined glyph `<path>`s) is rendered with `svg.render_with_background` / `svg.render` to RGBA8.
   - Each picture is decoded with `image.decode`, cropped (`a:srcRect`) with `image.crop`, scaled to its target pixel rect with `image.resample(..., .Bilinear)`, and alpha-over composited onto the slide RGBA8 buffer in exact Z-order.
4. **PNG encoding:** Final RGBA8 `image.Image` is encoded with `image.png_encode`.

### 5.3 Supported Preview Subset vs. Explicit Gaps

| Supported in v0.1 | Explicit Gaps (Documented & Gracefully Skipped/Fallback) |
|---|---|
| Solid slide background (slide → layout → master fallback) | Radial / path / picture / pattern fills (linear gradients: basic 2-stop `pkg/svg` `<linearGradient>` best-effort) |
| AutoShapes: `Rect`, `RoundRect`, `Ellipse`, `Triangle`, `Diamond`, `RightArrow`/`LeftArrow`, `Line`, connectors (solid fill & solid stroke) | Complex DrawingML preset geometries (180+ presets beyond core set fall back to bounding rect) and custom `a:custGeom` guides |
| Text frames: word wrap, margins, left/center/right alignment, bullets/numbering, font size, RGB color, bold (Carlito Bold), italic (synthetic skew), underline | Theme/system font resolution (all fonts map to bundled Carlito); CJK/RTL/Arabic/Indic/emoji shaping (`pkg/text/font` has no GSUB/GPOS); WordArt / 3D text / vertical text |
| Embedded raster images: PNG, JPEG, GIF, BMP, WebP (`pkg/image`) with `a:srcRect` crop & Z-order alpha-over | Rotated/skewed image transforms, non-rectangular image clipping masks (`<clipPath>`), EMF/WMF/SVG vector pictures |
| Tables: column widths, row heights, cell solid fills, grid borders, cell text layout, merged cells | Complex table style inheritance (`ppt/tableStyles.xml`) |
| Group shapes: recursive child coordinate transform (`chOff`/`chExt`) | Shadow, glow, reflection, soft-edge, 3D bevel/extrusion effects (`a:effectLst`) |
| Basic Bar/Column/Line/Pie charts rendered as simple SVG vector plots | SmartArt (`dgm:`), OLE objects, embedded video/audio, dashed strokes (fallback to solid), slide transitions & animations |

---

## 6. `bppt` CLI Design (`cli/`)

Built with Blood's built-in `@derive(cli.Command)` (`caps: [.Fs, .Stdio]`, zero `.Process`):

| Command | Usage | Behavior |
|---|---|---|
| `info` | `bppt info <file> [--json]` | Prints slide count, slide dimensions (EMU & inches), masters/layouts list, core properties, media/chart/notes counts. |
| `extract-text` | `bppt extract-text <file> [--slide N] [--notes] [--format text\|markdown\|json]` | Extracts ordered text per slide (and optional speaker notes) to stdout. |
| `preview` | `bppt preview <file> --slide N --out x.png [--width 1280] [--format png\|svg]` | Renders 1-based slide `N` to PNG (default, inferred from `.png`) or SVG (`.svg`) using the pure-Blood preview engine. |
| `replace-text` | `bppt replace-text <file> --find OLD --replace NEW --out out.pptx [--slide N]` | Performs lossless text replacement across runs/paragraphs, writing `out.pptx` with untouched parts and unknown XML preserved verbatim. |

---

## 7. Test Plan

### 7.1 Cross-App Round-Trip Fixtures (CC0 / MIT)

All fixtures committed under `tests/fixtures/` must be permissively licensed (CC0-1.0 or MIT) with a `tests/fixtures/SOURCES.md` provenance table:

| Producer | How to source / generate CC0 or MIT fixtures |
|---|---|
| **LibreOffice Impress** | Generate programmatically in CI or locally via a CC0 `.odp` / Python script + `libreoffice --headless --convert-to pptx`, plus minimal hand-authored CC0 decks covering shapes, tables, images, notes, charts. |
| **python-pptx (MIT)** | Generate deterministic MIT-licensed fixtures via a reproducible `tools/gen_fixtures.py` script using `python-pptx` (shapes, text styles, PNG/JPEG images, tables, bar/line/pie charts, notes, core props), and optionally borrow minimal unit fixtures from `scanny/python-pptx` (MIT, attributing LICENSE). |
| **Microsoft PowerPoint** | Author a small 4-slide original CC0 deck in PowerPoint Web (free Microsoft account) containing title/bullets, autoshapes, PNG+JPEG, 3×3 table, chart, speaker notes, and a transition/animation (to prove lossless preservation of unknown parts), export `.pptx`, commit under CC0-1.0. |
| **Apple Keynote** | Author the same 4-slide original CC0 deck in Keynote (macOS/iCloud), `File → Export To → PowerPoint…`, commit under CC0-1.0. |
| **Google Slides** | Author the same 4-slide original CC0 deck in Google Slides, `File → Download → Microsoft PowerPoint (.pptx)`, commit under CC0-1.0. |

### 7.2 External Interop Validation Harness (Test-Only, `tools/verify_interop.py`)

Runs in CI job `interop-test` (never a runtime dependency):
1. Opens every `blood-pptx`-created and round-tripped `.pptx` with **`python-pptx`** (`Presentation(path)`) and asserts:
   - Exact slide count, slide dimensions, core properties
   - Shape counts, positions/sizes (EMU), text contents, font styles, table cell values, speaker notes, and image blob integrity
   - For round-tripped external fixtures (PowerPoint/Keynote/Google Slides/LibreOffice): untouched ZIP entries retain identical names and valid CRCs; unknown parts (themes, transitions, SmartArt) remain present.
2. Converts every generated and round-tripped `.pptx` with **`libreoffice --headless --convert-to pdf --outdir <tmp> <file>`**:
   - Asserts exit code `0`, non-empty PDF output, and PDF page count == slide count.

### 7.3 Unit & Regression Tests (`blood test`)

Following Blood's `*_tests.blood` convention (sibling test files skipped by release builds):
- `units_tests.blood` — EMU conversions, `Rect`, `RgbColor.from_hex` / `to_hex`.
- `xml_dom_tests.blood` — BOM handling, namespace prefixes, entity round-trip, comment/CDATA/unknown-element lossless serialization, malformed XML error reporting.
- `opc_tests.blood` — case-insensitive URI lookup, `[Content_Types].xml`, `.rels` resolution, clean-part `put_entry` byte-identical pass-through.
- `presentation_tests.blood` — `new`, `add_slide`, `remove_slide`, `reorder_slide`, `set_slide_size`, `CoreProperties` round-trip.
- `shape_text_tests.blood` — autoshapes, textboxes, connectors, groups, paragraphs/runs/styles/bullets.
- `media_table_chart_tests.blood` — PNG/JPEG embedding & deduplication, table cell merge/edit, bar/line/pie chart + embedded `.xlsx` validity.
- `extract_replace_tests.blood` — `extract_text` ordering (including notes), `replace_text` preserving formatting & untouched parts.
- `preview_tests.blood` — SVG well-formedness, PNG magic header + dimensions, and golden-image regression checks via `image.diff(expected, actual, DiffOptions.within(2))`.

---

## 8. Packaging & Community Conventions

Modeled on `blood guide packages` and third-party Blood packages such as [`orhun/batatui`](https://github.com/orhun/batatui):

- **License:** `LICENSE` (MIT) + `LICENSE-FONTS` (SIL OFL 1.1 for bundled Carlito TTF).
- **Workspace structure (`workspace.blood`):** Keep the library at `.` (`caps: []`, no `entry` / `main`) and put runnable binaries (`cli/` for `bppt`, `examples/` for demos) in separate workspace members — this matches Blood's official publishing guidance so downstream consumers running `blood pkg add github:madebyaris/blood-pptx@v0.1.0` do not inherit `.Fs`/`.Stdio` capabilities.
- **Root `package.blood`:**

```blood
/// Pure-Blood PowerPoint (.pptx / PresentationML) library: create, read, edit, lossless round-trip, and SVG/PNG preview.
Package {
    name: "blood_pptx"
    version: "0.1.0"
    toolchain: "0.0.28"
    src: "src"
    caps: []
    test_caps: [.Fs]
    deps: [
        Dep { name: "zip", source: .Blood }
        Dep { name: "xml", source: .Blood }
        Dep { name: "image", source: .Blood }
        Dep { name: "svg", source: .Blood }
        Dep { name: "text.font", source: .Blood }
    ]
}
```

- **`examples/` folder:** Four self-contained examples (`create_deck`, `edit_roundtrip`, `extract_text`, `render_preview`) runnable via `blood run blood_pptx_examples.create_deck`.
- **`README.md`:** Badges (CI, Pure Blood / Zero FFI, MIT), installation (`blood pkg add github:madebyaris/blood-pptx@v0.1.0`), 15-line quickstart, complete **API table** (module, type/function, status), **Preview support matrix**, **`bppt` CLI reference**, and attribution for bundled Carlito font.

---

## 9. Implementation Milestones

| # | Milestone | Scope | Done Check |
|---|---|---|---|
| **M0** | Repo scaffold & CI policy gate | Initialize `madebyaris/blood-pptx` (`workspace.blood`, `package.blood`, `cli/`, `examples/`, `LICENSE`, `LICENSE-FONTS`), `tools/check_no_external_deps.py`, `.github/workflows/ci.yml`. | `blood check`, `blood test`, and `python3 tools/check_no_external_deps.py` all pass in CI; intentionally adding a `.Git` dep or `std.sys.Process` fails `policy-check`. |
| **M1** | Lossless XML DOM + OPC layer | Implement `units.blood`, `error.blood`, `xml_dom.blood` (on `pkg/xml`), and `opc.blood` (on `pkg/zip` with case-insensitive OPC lookup & `put_entry` pass-through). | Unit tests pass; opening and immediately re-saving an unmodified `.pptx` preserves all untouched ZIP entry `raw_compressed` bytes and passes `unzip -t`. |
| **M2** | Presentation, Masters, Layouts & Slides | Implement `template.blood`, `presentation.blood`, `master.blood`, `slide.blood`, `props.blood` (`new`, `open`, `save`, `slide_size`, `add_slide`, `remove_slide`, `reorder_slide`, `CoreProperties`, `NotesSlide`). | Generated empty & multi-slide decks open cleanly in `python-pptx` and convert cleanly via `libreoffice --headless --convert-to pdf` with matching page count. |
| **M3** | Shapes & Text Frames | Implement `shape.blood` (`AutoShape`, `TextBox`, `GroupShape`, `Connector`, `Fill`, `LineStyle`) and `text.blood` (`TextFrame`, `Paragraph`, `Run`, `FontStyle`, `Alignment`, `BulletStyle`). | Unit tests + `verify_interop.py` verify shape coordinates (EMU), fills/lines, and paragraph/run styles in `python-pptx` and LibreOffice PDF. |
| **M4** | Images & Tables | Implement `media.blood` (PNG/JPEG embedding via `image.inspect`, `[Content_Types].xml`, deduplication) and `table.blood` (`Table`, `Row`, `Cell`, `merge_cells`). | Deck with embedded PNG+JPEG and a styled/merged 4×4 table opens cleanly in `python-pptx` (verifying blob bytes & cell text) and LibreOffice PDF. |
| **M5** | Read/Extract-Text & Lossless Round-Trip | Implement `extract.blood` (`extract_text`, `replace_text`) and assemble CC0/MIT fixtures from PowerPoint, Keynote, Google Slides, and LibreOffice. | `replace_text` on all 4 cross-app fixtures updates target text while keeping unknown parts/XML (`p:timing`, themes, SmartArt) intact; all 4 re-open in `python-pptx` and LibreOffice. |
| **M6** | Basic Charts (Bar, Line, Pie) | Implement `chart.blood`: `ppt/charts/chartN.xml` + minimal pure-Blood embedded `ppt/embeddings/Microsoft_Excel_WorksheetN.xlsx` via `pkg/zip`. | Deck with Bar, Line, and Pie charts opens in `python-pptx` (reading back series/categories) and renders charts in LibreOffice PDF export. |
| **M7** | Pure-Blood Preview Engine (SVG + PNG) | Bundle Carlito Regular/Bold (OFL-1.1), implement `text_layout.blood` (`pkg/text/font` `OutlineSink` → SVG `<path>`), `shapes_svg.blood`, `compositor.blood` (RGBA8 alpha-over), and `preview.blood` (`render_slide_svg`, `render_slide_png`). | `preview_tests.blood` produces valid SVG and PNGs matching golden fixtures within `image.diff(..., DiffOptions.within(2))` for shapes, wrapped text, bullets, tables, and embedded PNG/JPEG images. |
| **M8** | `bppt` CLI, Examples, Docs & `v0.1.0` Release | Complete `bppt` (`info`, `extract-text`, `preview`, `replace-text`), 4 runnable examples in `examples/`, full `README.md` with API table, and tag `v0.1.0`. | All 4 `bppt` subcommands pass end-to-end tests, `policy-check` + `blood-test` + `interop-test` are green in CI, and a fresh consumer package can `blood pkg add` and run against `v0.1.0`. |

---

## Appendix: implementation corrections (added during implementation)

The plan above was verified against the real Blood v0.0.28 sources and
toolchain while implementing. The following details were wrong in the
plan text; the shipped code follows the corrected behavior:

1. **Toolchain pin placement.** `toolchain: "0.0.28"` is root-only and
   must live in `workspace.blood`, not in a member `package.blood`
   (the compiler rejects it there).
2. **Signature order & locals.** Return type precedes `needs`/`fails`:
   `fn f(...) -> R needs { S } fails { E }`. `let mut` was removed in
   0.0.28: locals are mutable until borrowed; `mut` appears only on
   parameters and at call sites.
3. **Collection lengths & string concatenation.** `.len` is a method
   (`v.len()`), not a field, for `Vec`/`str`/`Bytes`/slices. `str` has
   no `+`; use interpolation (`"${a}${b}"`) or `s.push(t)`.
4. **`<?xml …?>` scanning.** `pkg/xml` emits the XML declaration as a
   `Pi` token (TokenKind.Declaration covers other constructs), contrary
   to the §3.2 table. The DOM builder in `xml_dom.blood` classifies
   `<?xml` PIs as the document declaration.
5. **Field visibility.** `image.Header`/`image.Image` fields have no
   `pub`/`priv` modifier and are public-for-now, as the plan assumed;
   `svg.Surface` fields are `pub`. Preview picture cropping implements
   its own pixel crop instead of constructing `image.Rect` values.
6. **CLI capabilities.** `std.os.args()` needs `std.sys.Env`, so the
   `bppt` package declares `caps: [.Fs, .Stdio, .Env]` (still no
   `.Process`). The CLI parses argv manually instead of using
   `@derive(cli.Command)` subcommands.
7. **Slide handle shape.** Blood has no borrowing object handles, so
   §4.5's `Slide` methods that implicitly borrow the presentation
   became a lightweight `Slide { index }` handle plus methods taking
   the slide and `mut prs` (e.g. `slide.add_textbox(mut prs, rect)`).
8. **Preview signatures.** `render_slide_*` take `prs` by read borrow
   (rendering never mutates the deck), unlike the `mut prs` sketched
   in §5.1. `Presentation.to_bytes(mut prs)` keeps the planned mut
   receiver because it flushes dirty parts into the package.
9. **No formatter in 0.0.28.** `blood fmt` reports "formatting is not
   implemented yet"; `blood lint` (with `blood-lint.json`) is the
   style gate used in CI.
10. **Bundled font subset.** Full Carlito TTFs are ~600 KB per weight;
    the shipped preview embeds fontTools subsets (~50 KB/weight,
    Latin + common punctuation) generated by `tools/gen_font_data.py`.
    Glyphs outside the subset render blank in preview.
11. **Cross-app fixtures.** No PowerPoint/Keynote/Google Slides exports
    are bundled (they require manual authoring in proprietary apps).
    Coverage uses a python-pptx-authored deck and a LibreOffice-written
    deck, both CC0, plus injected unknown parts (transition element +
    customXml part) probed after round-trip. See
    `tests/fixtures/SOURCES.md`.
