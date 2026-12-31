# `blood-pptx` v0.2 — Performance, Memory, Benchmarking & Declarative Spec Plan

> **Repository:** `madebyaris/blood-pptx` (baseline: `main` @ `784331f`, v0.1.0)
> **Toolchain:** Blood `0.0.28` (`#de7e0ab5`, upstream `anomalyco/blood@v0.0.28` `c3b7430d`)
> **Date:** 2026-12-31
> **Scope:** Concrete, measurable v0.2 work plan for the build agent

---

## 0. Hard Rules & Baseline Measurements

### Hard Rules (Unchanged from v0.1)
- **Zero outside runtime dependencies:** `blood_pptx` (`caps: []`) and `bppt` (`caps: [.Fs, .Stdio, .Env]`) use only Blood `std` and Anomaly first-party `pkg/` (`source: .Blood`). No FFI, no C/native code, no third-party Blood packages, and no process spawning (`.Process` forbidden).
- **Harness-only external tools:** `python-pptx`, `pptxgenjs` (Node), Apache POI (Java), and LibreOffice are permitted **only** inside `bench/` and `tools/` (CI/verification harness). Never imported or spawned by `src/` or `cli/`.
- **Policy gate:** `python3 tools/check_no_external_deps.py` must continue to pass (and `bench/` must stay outside shipped `SOURCE_DIRS`).
- **API compatibility:** All v0.1 `python-pptx`-style public APIs remain intact and backward-compatible.

### v0.1 Baseline Measurements (Measured on `784331f`, `--release`)
Measured locally on this VM (Linux 6.12, `blood 0.0.28`, `bppt` release binary, isolated child processes via `os.wait4` `ru_maxrss` + `blood profile --alloc`):

| Workload | File Size | Wall Time (ms) | Peak RSS (MB) | Allocs / Churn (`blood profile --alloc`) | Notes |
|---|---:|---:|---:|---|---|
| `10s info` | 0.01 MB | 2.0 | 11.6 | — | — |
| `10s extract-text` | 0.01 MB | 1.6 | 11.9 | — | — |
| `10s edit1+save` | 0.01 MB | 2.0 | 11.9 | — | — |
| `10s preview1` (1280px) | 0.01 MB | 25.5 | 11.9 | 74.5K allocs / 25.1 MiB | `solid_image` 8.0 MiB; `Bytes.grow` 70.6K calls (4.8 MiB) |
| `100s extract-text` | 0.09 MB | 8.7 | 11.9 | — | — |
| `100s edit1+save` | 0.09 MB | 4.8 | 11.9 | — | — |
| `100s preview1` (1280px) | 0.09 MB | 27.4 | 13.1 | — | — |
| `1000s extract-text` | 0.90 MB | **131.3** | 21.5 | **3.10M allocs / 317.7 MiB** (814K buf-copies) | **15.1× slower** than 100s (`O(S²)` in `opc_find`) |
| `1000s edit1+save` | 0.90 MB | **61.2** | 22.5 | — | Eagerly parses all 1,000 slides on open |
| `1000s preview1` (1280px) | 0.90 MB | **82.3** | 28.3 | — | 57 ms wasted parsing slides 2–1000 |
| `img50x2mb extract-text` | 100.06 MB | **132.3** | **204.0** | — | 2.04× file size (`Fs.read` + `Archive.from_bytes` copy) |
| `img50x2mb edit1+save` | 100.06 MB | **369.6** | **204.3** | — | `Archive.to_bytes` allocates another full-file `Vec<u8>` |
| `img200x2mb` (400 MB) | 400.1 MB | **FAIL** | — | — | Rejected by `zip.Options.default()` (`max_archive_bytes = 256 MiB`, `max_inflated_bytes = 128 MiB`); lifting caps without streaming would peak at ~800–1,200 MB RSS |

---

## 1. Benchmark Suite (`bench/`)

### 1.1 Directory Layout
```
bench/
├── README.md                 # How to run, interpret, and update baselines
├── gen_decks.py              # Deterministic corpus generator (pure stdlib Python)
├── run.py                    # Orchestrator: warmup, N timed runs, RSS, JSON + MD output
├── adapters/
│   ├── blood_pptx_bench.blood  # Dedicated Blood harness binary (exposes all 6 ops cleanly)
│   ├── python_pptx_bench.py    # python-pptx adapter (open, extract, edit1, save, create)
│   ├── pptxgenjs_bench.mjs     # pptxgenjs adapter (create from scratch only; write-only lib)
│   └── poi_bench/              # Apache POI Java 21 adapter (open, extract, edit1, save, create, preview)
│       ├── PoiBench.java
│       └── build.sh            # Downloads/caches POI jars into bench/.cache/ (gitignored)
└── results/
    └── baseline-v0.1.json    # Committed reference snapshot (no generated .pptx committed)
```

> **Note on `blood_pptx_bench.blood`:** Rather than only benchmarking `bppt` (which combines `open + op + save`), we build a thin `bench` workspace member (or standalone harness binary compiled with `blood build --release`) with subcommands `open`, `extract`, `edit1`, `save`, `create`, and `preview1` so every operation is measured cleanly in its own process with exact per-op wall time and peak RSS.

### 1.2 Deterministic Corpus Generator (`bench/gen_decks.py`)
Generates decks into `bench/.decks/` (gitignored) with fixed PRNG seed (`seed = 0xB100D020`), fixed ZIP timestamp `(1980, 1, 1, 0, 0, 0)`, and deterministic content so every run across languages processes byte-identical inputs:

| Deck ID | Slides | Content Profile | Approx Size |
|---|---:|---|---:|
| `std_10` | 10 | Title + 5 body paragraphs + 1 rounded-rect shape + 1 4×4 table every 5th slide | ~20 KB |
| `std_100` | 100 | Same mix × 10 | ~150 KB |
| `std_1000` | 1,000 | Same mix × 100 (2,010+ ZIP entries) | ~1.4 MB |
| `text_heavy_100` | 100 | 40 paragraphs × 3 formatted runs (bold/italic/colored) + 10×6 table + speaker notes per slide (~600K words total) | ~3.5 MB |
| `img_heavy_200x2mb` | 200 | 1 unique 2.00 MiB stored PNG per slide (valid 16×16 RGB `IHDR`/`IDAT` + deterministic LCG-filled ancillary `pAdD` chunk so it is incompressible, valid PNG, and fast to generate) + title/caption | **~400.2 MB** |
| `mem_budget_1000x400mb` | 1,000 | 1,000 slides + 200 unique 2.00 MiB stored PNGs (1 image on slides 1–200, text/shapes on all 1,000) — directly tests the §4 memory budget target | **~401.5 MB** |

### 1.3 Operations & Competitor Matrix
Each adapter implements the subset of operations its library natively supports (unsupported cells are marked `N/A` with reason, never faked):

| Operation | Definition | `blood-pptx` | `python-pptx` | `pptxgenjs` (Node 24) | Apache POI (Java 21) |
|---|---|---|---|---|---|
| `open` | Open `.pptx` from disk and read slide count + dimensions | Yes | Yes | N/A (write-only) | Yes |
| `extract_text` | Open `.pptx` and extract all text across all slides to stdout/discard | Yes | Yes | N/A | Yes |
| `edit_one_run` | Open `.pptx`, replace one run on slide 1, keep in memory (no save) | Yes | Yes | N/A | Yes |
| `save` | Open `.pptx`, edit one run on slide 1, save to new file on disk (delta vs `edit_one_run` isolates save cost; report both total and save-only) | Yes | Yes | N/A | Yes |
| `create` | Create `N`-slide deck from scratch (title + 5 bullets + 1 shape per slide; plus `img_heavy` variant with 200 × 2 MB images) and save to disk | Yes | Yes | Yes | Yes |
| `preview_1` | Open `.pptx` and render slide 1 to 1280×720 PNG on disk | Yes | N/A (no renderer) | N/A | Yes (`XSLFSlide.draw(Graphics2D)` + `ImageIO.write`, headless AWT) |

### 1.4 Runner Design (`bench/run.py`)
- **Timing:** Uses `hyperfine` when available on `PATH`; otherwise falls back to built-in Python runner using `time.perf_counter_ns()` around isolated `subprocess.Popen` + `os.wait4(pid, 0)`.
- **Run counts:** 1 warmup run + `N = 9` measured runs for fast ops (`< 200 ms`), `N = 5` for medium ops (`200 ms – 2 s`), `N = 3` for heavy ops (`> 2 s` or 400 MB decks). Reports **median**, **min**, **max**, and **IQR**.
- **Peak RSS:** Measured per run via `os.wait4(pid, 0)` `rusage.ru_maxrss` (KiB on Linux → MB). Reports **median** and **max** Peak RSS across runs.
- **Output size:** Exact `os.path.getsize(out_path)` in bytes for `save`, `create`, and `preview_1`.
- **Correctness smoke check:** After `create` and `save`, verifies the output is a valid ZIP with expected slide count; after `preview_1`, verifies PNG magic header and `1280×720` dimensions.
- **Environment metadata:** Records git SHA, Blood version, Python/Node/Java versions, CPU model, kernel, and timestamp.
- **Blood micro-benchmarks:** In addition to end-to-end CLI benchmarks, add `blood bench` micro-benchmarks for `XmlDoc.parse`, `extract_text_fast`, `opc_find`, and `render_slide_rgba` so regressions can be caught in `< 2 s` during development.

### 1.5 Result Format (JSON + Markdown)
`bench/run.py` writes `bench/results/<tag>.json` and prints/writes `bench/results/<tag>.md`:

```json
{
  "schema_version": 1,
  "timestamp_utc": "2026-12-31T12:00:00Z",
  "git_sha": "784331f",
  "host": { "os": "linux 6.12", "cpu": "intel-f6m207-kvm", "ram_gb": 16 },
  "toolchains": { "blood": "0.0.28", "python": "3.12", "node": "24.24.0", "java": "21" },
  "cases": [
    {
      "deck": "std_1000",
      "deck_bytes": 1420000,
      "op": "extract_text",
      "tool": "blood-pptx",
      "runs": 9,
      "median_ms": 18.4,
      "iqr_ms": 0.9,
      "peak_rss_mb": 14.2,
      "output_bytes": 0,
      "status": "ok"
    }
  ]
}
```

Markdown output renders one comparison table per deck with speedup ratios (`vs python-pptx`, `vs v0.1`):
```markdown
| Deck | Op | blood-pptx (ms / MB) | python-pptx (ms / MB) | pptxgenjs (ms / MB) | Apache POI (ms / MB) | Speedup vs python-pptx |
```

---

## 2. Algorithmic Hotspots & Optimization Plan

### 2.1 Where v0.1 Is Hot (Code Audit + Profile Evidence)
Confirmed directly from source inspection and `blood profile --alloc`:

1. **`O(S²)` linear ZIP entry scan (`src/opc.blood:107-116`):** `opc_find` iterates all `zip.Archive.entries(archive)`, cloning and lowercasing every entry path on *every* lookup. On a 1,000-slide deck (~2,010 entries), `extract-text` performs >4,000 `opc_find` calls (~8M string clones/lowercases).
2. **Eager full-deck DOM parsing on open (`src/presentation.blood:110-137`):** `Presentation.from_bytes` inflates and parses *every* slide XML into `XmlDoc` upfront. Previewing or editing slide 1 of a 1,000-slide deck pays 100% of the parse cost for slides 2–1,000 (57 ms wasted on `1000s preview1`).
3. **Value-cloned recursive `XmlDoc` + double-buffered tokenization (`src/xml_dom.blood:209-289`, `411-503`):** `blood profile --alloc` on `1000s extract-text` measured **3.10M allocations / 317.7 MiB churn / 814K buffer copies** for a 0.90 MB input. `tokenize()` builds a `Vec<FlatTok>` with heap-allocated `name`, `text`, and `Vec<XmlAttr>`, then `build_subtree()` clones every token again into recursive `XmlElem` trees, and every `find()` / `with_child_*()` deep-clones subtrees.
4. **Full DOM + shape hydration for `extract_text` (`src/extract.blood:88-107`):** `extract_text` parses the full DOM, clones `doc.root` for `placeholder_text_in`, then calls `slide.shapes(prs)` which loads `.rels` and constructs full `Shape` / `Table` / `Chart` structs just to concatenate `<a:t>` text.
5. **Quadratic `[Content_Types].xml`, `.rels`, and `slide_layouts()` re-parsing on `add_slide` (`src/presentation.blood:308-363`, `src/opc.blood:242-287`):** Every `add_slide` calls `prs.slide_layouts()` (re-inflating & re-parsing every layout XML), `max_part_number` (cloning every `zip.Entry` via `opc_entries`!), `opc_ensure_override` (inflating, parsing, re-serializing, and re-deflating `[Content_Types].xml`), and `opc_load_rels`/`opc_save_rels` on `presentation.xml.rels`. Creating 1,000 slides is `O(S²)`.
6. **Whole-archive heap duplication (`pkg/zip/zip.blood:242`, `584-631`):** `Archive.from_bytes` copies every entry's `raw_compressed` into heap `Vec<u8>`s (and caps archives at 256 MiB / 128 MiB inflated); `Archive.to_bytes` allocates another contiguous `Vec<u8>` of the full archive size.
7. **Preview allocation storms (`src/preview/text_layout.blood:147`, `compositor.blood:6-49, 71-81`, `preview.blood:146-192`):**
   - `tokenize_paragraph` allocates a new `std.bytes.Bytes` *per character* (`70,608` `Bytes.grow` calls = 4.8 MiB on 1 slide!).
   - `solid_image` pushes `1280*720*4` bytes into an unreserved `Vec.new<u8>()` (19 reallocs = 8.0 MiB).
   - `render_slide_rgba` re-parses Carlito Regular & Bold TTFs every call, emits uncached `<path d="...">` strings per glyph, allocates a full `solid_image` + `svg.Canvas` + `svg.Surface`, and alpha-blends every pixel in `f64` math.

### 2.2 Profiling Confirmation Protocol
Before and after each optimization milestone, confirm hotspots with:
1. **Allocation & copy profiling (works on any Linux VM without `perf`):**
   ```sh
   blood profile --bin bin/blood_pptx_bench --alloc --heap-live --limit 20 -- extract bench/.decks/std_1000.pptx
   ```
   Tracks wall time, peak RSS, total allocation count, bytes churned, `buf-copies`, and top runtime allocation sites.
2. **CPU sampling (on hosts with `perf` or `libprof.so`):**
   ```sh
   blood profile --bin bin/blood_pptx_bench --sample --lines --limit 20 -- extract bench/.decks/std_1000.pptx
   ```
   (Fallback: `perf record -g --call-graph dwarf` + `perf report --stdio`.)
3. **Micro-benchmark gate:** `blood bench --compare baseline` on `xml_dom`, `opc`, `extract`, and `preview` benches.

### 2.3 Candidate Evaluation (Against Real Code & Blood 0.0.28 `pkg/` APIs)

#### Candidate A: Index Maps (`std.Map`) for OPC, Rels, Content-Types & Shapes
- **Real API:** `std.Map<K, V>` (`std/map.blood`) is an aligned 16-way SIMD SwissTable (`simd<u8, 16>`) with O(1) lookup.
- **Change:**
  - Maintain `opc_index: std.Map<str, u64>` (lowercase normalized OPC URI → entry index) inside `OpcStore` (eliminates `O(N)` `opc_find` scans).
  - Cache parsed `rels: std.Map<str, RelsTable>` (where `RelsTable` holds `Vec<Rel>` + `by_id: std.Map<str, u64>` + `next_id: u64` + `dirty: bool`).
  - Cache `[Content_Types].xml` as structured `defaults: std.Map<str, str>` + `overrides: std.Map<str, str>` + `dirty: bool`, serialized once on `flush()`.
  - Cache `layouts: Option<Vec<SlideLayout>>` and `max_slide_num: u64` / `max_media_num: u64` + `media_dedup: std.Map<(u32, u64), str>` (`(crc32, size) -> uri`) on `Presentation`.
  - Per-slide `shape_index: std.Map<u32, NodeId>` built lazily on first shape edit.
- **Expected gain:** **5–15× faster** `create 1000s`, **3–6× faster** `1000s open/extract/info`, eliminates `O(S²)` scaling.
- **Risk:** Low. Must invalidate/update `opc_index` on `put`/`remove` and preserve original ZIP entry casing on round-trip.
- **Before/after:** `std_1000` `create`, `open`, `extract_text`; `blood profile --alloc` `buf-copies`.

#### Candidate B: Lazy Part Parsing (`SlideState.doc: Option<XmlDoc>`)
- **Real API:** `Presentation.from_bytes` currently parses all slides in lines 110–137.
- **Change:** Store `SlideState { uri: str, doc: Option<XmlDoc>, dirty: bool }`. On `open`, only parse `_rels/.rels`, `ppt/presentation.xml`, and `ppt/_rels/presentation.xml.rels` to populate the slide URI list (verifying entry existence in `opc_index` in O(1) without inflating). Inflate & parse `slideN.xml` only on first access (`ensure_slide_doc(mut prs, i)`).
- **Expected gain:** **10–40× faster** `open`, **5–15× faster** `edit_one_run`, **3–4× faster** `1000s preview1` (drops from 82 ms to ~20 ms), and **~60% lower RSS** for single-slide ops on 1,000-slide decks.
- **Risk:** Low. Subtle API note: read-only methods like `Slide.shapes(prs)` currently take immutable `prs: Presentation`; either (a) parse into a temporary local `XmlDoc` when `doc` is `.None` (no cache mutation needed for read-only calls, zero API breakage!), or (b) add `prs.load_slide(i)` / mutate cache on `mut prs` methods. Option (a) + caching on `mut prs` preserves 100% API compatibility and also naturally bounds RSS when iterating all slides!
- **Before/after:** `std_1000` `open`, `edit_one_run`, `preview_1` wall time & peak RSS.

#### Candidate C: Streaming / SAX `extract_text` Path Over `pkg/xml`
- **Real API:** `pkg/xml` (`xml.Scanner`, `Token.local(buf)`, `Token.attr(buf, "type")`, `xml.decode_into(src, mut out)`) is already a zero-DOM streaming scanner! Plus `zip.Archive.bytes_at_into(arch, idx, opts, mut scratch, mut buf)` reuses a single `DecodeScratch` + `Vec<u8>` inflate buffer across all 1,000 slides with zero per-slide allocation!
- **Change:** Implement `Presentation.extract_text` (and `bppt extract-text`) with a dedicated SAX state machine directly over `xml.Scanner` on raw slide bytes (bypassing `XmlDoc` entirely for clean/unmodified slides; falling back to DOM walk only for `dirty` in-memory slides):
  - Track tiny depth stack: inside `sp` (check `p:ph[@type="title"|"ctrTitle"]`), inside `txBody`/`a:p`/`a:r`/`a:t` (append decoded text via `xml.decode_into`), inside `a:tbl`/`a:tr`/`a:tc` (join cells with `" | "`), and handle `a:br` as `"\n"`.
- **Expected gain:** **8–15× faster** `1000s extract_text` (131 ms → **< 15 ms**), **> 95% reduction in allocations** (3.10M → **< 50K allocs**), peak RSS stays flat at **~12–15 MB** even on `text_heavy_100` and `std_1000`.
- **Risk:** Low–Medium. Must match DOM `extract_text` output exactly on all existing unit tests and fixtures (including tables, grouped shapes, `<a:fld>`, and entity decoding).
- **Before/after:** `std_1000` and `text_heavy_100` `extract_text` wall time, peak RSS, and `blood profile --alloc`.

#### Candidate D: Incremental Dirty-Part Flush + Streaming ZIP Passthrough
- **Real API check:**
  - `pkg/zip/zip.blood` **already** does raw compressed passthrough in memory (`Entry.raw_compressed` is written verbatim by `write_local_buf` without inflate/deflate, and `Archive.put_entry` inserts precompressed bytes).
  - **What is missing:** (1) `Presentation` currently writes `[Content_Types].xml`, `.rels`, and new slide XMLs eagerly into `zip.Archive` on every mutation instead of batching dirty parts in `flush()`; (2) `pkg/zip` has no streaming file reader/writer, so opening/saving a 400 MB deck copies 400 MB × 2–3 in RAM and hits `DEFAULT_MAX_ARCHIVE_BYTES` (256 MiB).
- **Change:**
  - Defer all XML part writes (`presentation.xml`, `[Content_Types].xml`, dirty `.rels`, dirty slides) to `flush()`.
  - Build `src/zip_stream.blood` (~350 lines, pure Blood, `caps: []` core + `needs { std.sys.Fs }` file adapter) using `std.sys.Fs.open` + `read_at` (`pread`) + `write_all` + `std.compress.deflate` + `std.hash.crc32_from` (detailed in §4.2). Untouched entries copy raw compressed bytes directly from source `Fd` to destination `Fd` in 64 KiB chunks (`std.sys.COPY_CHUNK`) with **zero inflate, zero deflate, and zero full-entry heap buffer**.
  - Keep `pkg/zip` for `Presentation.from_bytes` / `to_bytes` (with raised `Options` limits) and small in-memory round-trips.
- **Expected gain:** **4–10× faster** `img_heavy` `open`/`save`, enables 400 MB+ decks (previously failing), cuts `img50x2mb` RSS from **204 MB → ~18 MB** and `mem_budget_1000x400mb` RSS to **< 45 MB**.
- **Risk:** Medium (ZIP64 local/central header edge cases, data descriptors bit 3, CRC/offset verification). Mitigate by reusing the exact header layout tested in `pkg/zip/zip.blood` and fuzz/round-trip testing against `pkg/zip`, `python-pptx`, and LibreOffice.
- **Before/after:** `img_heavy_200x2mb` and `mem_budget_1000x400mb` `open`, `save`, `create` wall time & peak RSS.

#### Candidate E: Cheaper Preview Raster & Text Pipeline
- **Real API check:** `pkg/svg/raster.blood` **already** implements an analytic anti-aliased scanline rasterizer with AVX2 8-wide SIMD span blending and zero-allocation scratch! Writing a second scanline rasterizer from scratch would duplicate `pkg/svg` for minimal gain. The real preview costs (confirmed by `blood profile --alloc`) are in `blood_pptx.preview` itself:
  1. `text_layout.blood:147`: per-character `Bytes.new()` (70.6K allocs/slide!) → slice UTF-8 bytes directly from `r.text` without allocating per codepoint.
  2. `compositor.blood:71-81`: `solid_image` unreserved `Vec` (8.0 MiB churn) → `Vec.with_capacity(w * h * 4)` or better, use `svg.render_with_background` on the first vector batch so no `solid_image` allocation is needed at all!
  3. `compositor.blood:30-49`: `blend_pixel` uses `f64` divisions per pixel → integer premultiplied/straight alpha-over (`(sc * sa + dc * (255 - sa) + 127) / 255`) with opaque fast-path (`if sa == 255 { copy 4 bytes }`).
  4. **Font & glyph outline cache:** Parse `carlito_regular` / `carlito_bold` once into a `PreviewCache` struct passed across slides; cache `(face_id, glyph_id) -> normalized SVG path commands` (or pre-transformed `d` string per `(face, gid, size_bucket)`) so repeated glyphs (e.g. `'e'`, `'a'`, `'t'`) don't re-walk `glyf` contours and re-format `f64` strings hundreds of times per slide.
  5. **Direct SVG canvas reuse:** Use `svg.svg_context_new()` + `svg.canvas_try_new(w, h)` + `svg.render_svg_into(...)` instead of allocating a new `Surface` per Z-order batch.
- **Expected gain:** **2.5–4× faster** `preview_1` (25.5 ms → **< 10 ms** for 1280×720), **> 80% fewer preview allocations** (74.5K → **< 10K**).
- **Risk:** Low. Verify pixel-level equivalence with `image.diff` against v0.1 golden frames (`max_channel_diff <= 1`).
- **Before/after:** `std_10` and `text_heavy_100` `preview_1` wall time, peak RSS, `blood profile --alloc`.

#### Candidate F: Flat Arena XML DOM + Interned Names/IDs
- **Real API:** `std.arena.Arena<NodeId, XmlNodeRec>` (`std/arena.blood`) + `@derive(std.arena.Ordinal)` typed `u32` IDs (`NodeId`, `AttrId`, `SymId`) + `std.Map<str, SymId>` string interner + single `std.bytes.Bytes` text/value arena.
- **Change:** Replace the recursive heap-cloned `XmlElem { name: str, attrs: Vec<XmlAttr>, children: Vec<XmlNode> }` internally with a flat `XmlArena`:
  - `nodes: Arena<NodeId, NodeRec>` (fixed 24–32 byte structs with `first_child`, `next_sibling`, `first_attr`, `attr_count`, `name: SymId`, `text_off`/`text_len`).
  - Pre-intern the ~80 hot OOXML names (`p:sld`, `p:sp`, `a:p`, `a:r`, `a:t`, `r:id`, `cx`, `cy`, etc.) as compile-time `SymId` constants so tag/attr matching is a single `u32 == u32` compare instead of `qn_local(c.name.clone()) == "sp"`.
  - Parse directly from `xml.Scanner` into `XmlArena` in one pass (eliminating `Vec<FlatTok>` completely!).
  - In-place mutation (`set_attr`, `replace_child`, `remove_child`) updates integer links with zero subtree cloning!
  - Keep the public `XmlDoc`/`XmlElem` value API as a thin compatibility wrapper (or materialize on demand for callers using advanced XML APIs).
- **Expected gain:** **4–8× faster** DOM parse/edit/serialize, **~10× fewer allocations** on DOM-heavy ops (`replace-text`, `text_heavy_100` edit, `create`), **3–4× smaller** in-memory DOM footprint.
- **Risk:** Medium–High (touches `xml_dom.blood` and all internal DOM consumers in `slide.blood`, `shape.blood`, `text.blood`, `table.blood`, `chart.blood`). Worth doing cleanly in its own milestone after quick wins A–E land.
- **Before/after:** `text_heavy_100` `edit_one_run` & `save`, `std_1000` `replace-text`, `blood profile --alloc`.

### 2.4 Optimization Priority Order (Ranked by Gain per Effort)

| Rank | Candidate | Effort | Expected Gain | Risk |
|---:|---|---|---|---|
| 1 | **A. Index maps (`std.Map`) for OPC, rels, content-types, layouts, media** | Low | 5–15× on `create`/`open`/`info`; kills `O(S²)` | Low |
| 2 | **B. Lazy part parsing (`SlideState.doc: Option<XmlDoc>`)** | Low | 10–40× on `open`; 3–15× on single-slide `edit`/`preview` | Low |
| 3 | **C. Streaming SAX `extract_text` over `pkg/xml` + `bytes_at_into`** | Low–Med | 8–15× on `extract_text`; −95% allocs | Low–Med |
| 4 | **E. Preview allocation fixes + integer compositor + glyph/font cache** | Low–Med | 2.5–4× on `preview_1`; −80% allocs | Low |
| 5 | **D. Deferred dirty-part flush + streaming ZIP passthrough (`zip_stream`)** | Medium | Enables 400 MB+ decks; 4–10× on media `save`; **−90% RSS** | Medium |
| 6 | **F. Flat `std.arena.Arena` XML DOM + `SymId` interning** | Med–High | 4–8× on DOM-heavy `edit`/`replace-text`; 3–4× smaller DOM | Med–High |

---

## 3. Declarative Deck Spec (For Humans AND LLMs)

### 3.1 Format Comparison & Recommendation

| Criterion | Markdown-like (`.deck.md`) | JSON (`.deck.json`) |
|---|---|---|
| Human readability & authoring | **Excellent** — natural headings, bullets, pipe tables, slide breaks `---` | Verbose; quoting/escaping hurts prose and speaker notes |
| LLM token efficiency & one-shot reliability | **~35–45% fewer tokens**, mirrors training data, fewer syntax errors (no trailing commas/quote escapes) | Strict syntax; LLMs occasionally drop commas/braces on 50-slide decks |
| Programmatic generation & schema validation | Requires a dedicated parser | Native in every language; Blood `std.json` parses it directly |
| Exact error spans (`line:col`) | Easy in a hand-written recursive-descent parser | Requires span-tracking JSON parser (Blood `std.json` reports byte offset) |

**Recommendation:** Make **Markdown-like `.deck.md` the primary format**, and support a **1:1 lossless JSON AST (`.deck.json`)** targeting the exact same `DeckSpec` IR (parsed via `std.json`). `bppt new spec.md -o deck.pptx` auto-detects `.md` vs `.json` (overridable via `--format md|json`).

### 3.2 Built-in Standard Layouts (for `Presentation.new()` & Spec Validation)
v0.1's `Presentation.new()` only ships 1 layout (`Blank`). For v0.2, expand `Presentation.new()`'s master to ship 6 standard spec-shaped layouts (all pure Blood in `src/template.blood`, keeping `layout 0 = blank` or providing named lookup so v0.1's `add_slide(0)` stays 100% compatible — specifically: keep index `0 = blank` for v0.1 compatibility, and add `1 = title`, `2 = title-body`, `3 = two-column`, `4 = section`, `5 = title-only`!):

| Layout Name | Index | Placeholders (`type`, `idx`) |
|---|---:|---|
| `blank` | 0 | *(none — preserves v0.1 `add_slide(0)` behavior)* |
| `title` | 1 | `ctrTitle` (0), `subTitle` (1) |
| `title-body` | 2 | `title` (0), `body` (1) |
| `two-column` | 3 | `title` (0), `body` (1, left), `body` (2, right) |
| `section` | 4 | `title` (0), `body` (1, subtitle) |
| `title-only` | 5 | `title` (0) |

### 3.3 Grammar (EBNF for `.deck.md`)
```ebnf
deck         = [ frontmatter ] , slide , { slide_sep , slide } , EOF ;
frontmatter  = "---" , NL , { fm_entry } , "---" , NL ;
fm_entry     = key , ":" , space , value , NL
             | "theme:" , NL , { "  " , theme_key , ":" , space , value , NL } ;
theme_key    = "bg" | "fg" | "accent" | "accent2" | "muted"
             | "font_title" | "font_body" | "size" ;

slide_sep    = "---" , NL ;
slide        = { directive } , { block } ;
directive    = "@" , ident , ":" , space , rest_of_line , NL ;
               (* @layout: title-body | @bg: #111827 | @slot: right *)

block        = heading | bullet_list | image | table | chart | notes | paragraph ;
heading      = ( "#" | "##" ) , space , inline_text , NL ;
bullet_list  = { indent , ( "-" | "*" | digit+ , "." ) , space , inline_text , NL } ;
               (* 2 spaces per indent level; level = indent / 2, max 8 *)
image        = "![" , alt_text , "](" , path , ")" , [ "{" , kv_list , "}" ] , NL ;
               (* kv: x=1in y=2in w=4in h=3in fit=contain|cover *)
table        = table_row , NL , table_sep , NL , { table_row , NL } ;
table_row    = "|" , cell , { "|" , cell } , "|" ;
table_sep    = "|" , sep_cell , { "|" , sep_cell } , "|" ;
chart        = "```chart" , space , chart_kind , [ space , kv_list ] , NL
             , { chart_line } , "```" , NL ;
chart_kind   = "bar" | "column" | "line" | "pie" ;
chart_line   = "title:" , space , text , NL
             | "categories:" , space , csv_values , NL
             | "series" , space , quoted_or_word , ":" , space , csv_numbers , NL ;
notes        = ":::notes" , NL , { any_line } , ":::" , NL ;
paragraph    = inline_text , NL ;

inline_text  = { plain | "**" , text , "**" | "*" , text , "*" | "`" , text , "`" } ;
color        = "#" , hex6 | "$" , theme_token ;
```

### 3.4 Full Example (`quarterly.deck.md`)
```markdown
---
title: Q4 Engineering Review
author: Platform Team
size: 16:9
theme:
  bg: #0F172A
  fg: #F8FAFC
  accent: #38BDF8
  accent2: #818CF8
  font_title: Carlito
  font_body: Carlito
---
@layout: title
# Q4 Engineering Review
## Latency, Memory & Shipping Velocity

:::notes
Welcome everyone. Keep intro under 2 minutes.
:::
---
@layout: title-body
# Key Highlights

- Cut p50 extract-text latency by **8x**
  - Replaced linear ZIP scans with SIMD `std.Map`
  - Added zero-DOM SAX scanner over `pkg/xml`
- Kept 400 MB media decks under **50 MB RSS**
  - Streamed untouched ZIP entries in 64 KiB chunks

:::notes
Point out that all gains are 100% pure Blood with zero C deps.
:::
---
@layout: two-column
# Benchmarks & Architecture

@slot: left
| Deck | v0.1 (ms) | v0.2 (ms) |
|---|---:|---:|
| 10 slides | 1.6 | 0.9 |
| 100 slides | 8.7 | 2.1 |
| 1,000 slides | 131.3 | 12.4 |

@slot: right
```chart column title="Extract-Text Latency (ms)"
categories: 10s, 100s, 1000s
series "v0.1": 1.6, 8.7, 131.3
series "v0.2": 0.9, 2.1, 12.4
```
---
@layout: title-only
# System Diagram

![Pipeline architecture](./diagram.png){x=1.5in y=1.8in w=10in fit=contain}
```

### 3.5 Error Model & Validation
All spec parse and validation errors return `Vec<SpecError>` (collecting all diagnostics in one pass rather than stopping at the first error):

```blood
pub struct SpecSpan { pub line: u32, pub col: u32, pub len: u32 }
pub enum SpecErrorCode {
    SyntaxError, UnknownDirective, UnknownThemeToken, InvalidColor, InvalidUnit,
    UnknownLayout, MissingPlaceholder, RaggedTable, InvalidChartData, MissingImage,
    DuplicateKey, BulletLevelTooDeep
}
pub struct SpecError {
    pub code: SpecErrorCode
    pub span: SpecSpan
    pub slide: Option<u32>   // 1-based slide number
    pub message: str
    pub hint: Option<str>
}
```
- **Validation checks enforced before emission:**
  - Unknown `@layout:` name → `UnknownLayout` with list of valid layout names.
  - Using `# Title` on `@layout: blank` (no `title`/`ctrTitle` placeholder) or `@slot: right` on `@layout: title-body` (only 1 body placeholder) → `MissingPlaceholder` naming the layout and its available placeholders.
  - Table row with cell count ≠ header cell count → `RaggedTable` at the offending row's `line:col`.
  - Chart series length ≠ `categories` length, non-numeric value, or `pie` with >1 series → `InvalidChartData`.
  - `![alt](path)` pointing to nonexistent or unreadable file (relative to `--base-dir` / spec file dir) → `MissingImage`.
  - Invalid hex color or unknown `$token` → `InvalidColor` / `UnknownThemeToken`.
- **CLI rendering:** `spec.md:42:5: error[RaggedTable]: row has 2 cells, expected 3 (from header on line 39)` with source line + `^^^` caret.

### 3.6 Determinism Contract (Byte-Identical Output)
Running `bppt new spec.md -o a.pptx` and `bppt new spec.md -o b.pptx` twice (even on different dates/machines) MUST produce **SHA-256 identical** `.pptx` files:
1. **ZIP timestamps & flags:** Fixed DOS date `1980-01-01` (`33u16`) and time `00:00:00` (`0u16`), UTF-8 flag only (`pkg/zip/zip.blood:522` already does this; `zip_stream` matches it verbatim).
2. **ZIP entry order:** Canonical deterministic order: `[Content_Types].xml`, `_rels/.rels`, `docProps/app.xml`, `docProps/core.xml`, `ppt/presentation.xml`, `ppt/_rels/presentation.xml.rels`, `ppt/presProps.xml`, `ppt/viewProps.xml`, `ppt/tableStyles.xml`, `ppt/theme/theme1.xml`, `ppt/slideMasters/...`, `ppt/slideLayouts/...`, `ppt/notesMasters/...` (if any), then `ppt/slides/slide1..N.xml` + their `.rels`, `ppt/notesSlides/...`, `ppt/charts/...`, `ppt/embeddings/...`, `ppt/media/image1..M.<ext>` in slide-encounter order.
3. **IDs:** Sequential deterministic `sldId` (`256, 257, ...`), `rId` (`rId1, rId2, ...`), shape IDs (`2, 3, ...`), and chart/media numbers.
4. **Metadata:** `docProps/core.xml` omits `dcterms:created`/`dcterms:modified` unless explicitly provided in frontmatter (never calls wall-clock `std.time.now()`).
5. **No hash-order iteration:** All XML attributes and map-derived outputs are emitted in deterministic insertion or sorted key order.

### 3.7 Fluent Builder API (Alongside `python-pptx`-Style API)
Keep the existing `Presentation` / `Slide` API untouched, and layer a zero-cost fluent builder in `src/builder.blood` (used internally by the spec compiler too):

```blood
let prs = blood_pptx.DeckBuilder.new()
    .size_16_9()
    .title("Q4 Review")
    .theme(ThemeTokens { bg: rgb(0x0F172A), fg: rgb(0xF8FAFC), accent: rgb(0x38BDF8), .. })
    .slide("title", |s| {
        s.title("Q4 Engineering Review")
         .subtitle("Latency, Memory & Velocity")
         .notes("Keep intro under 2 min.")
    })
    .slide("title-body", |s| {
        s.title("Key Highlights")
         .bullet(0, "Cut extract-text latency by 8x")
         .bullet(1, "Added zero-DOM SAX scanner")
         .table(["Deck", "v0.1", "v0.2"], [["1000s", "131ms", "12ms"]], rect)
         .chart(.Column, chart_data, rect2)
    })
    .build()?
```
*(Note: Blood 0.0.28 ownership rule 15 allows passing a capturing closure directly to a call, or for non-closure ergonomics we also provide `let mut s = b.add_slide("title-body")?; s.title(...).bullet(...).done()`.)*

### 3.8 CLI Command: `bppt new`
```sh
bppt new <spec.md|spec.json> -o <out.pptx> [--format md|json] [--base-dir DIR] [--check] [--json-errors]
```
- `-o` / `--out`: required unless `--check` (validate-only dry run, exit 0 if valid, exit 1 with diagnostics if invalid).
- `--base-dir`: root directory for resolving relative image paths (defaults to parent directory of the spec file).
- `--json-errors`: emit machine-readable JSON array of `SpecError` for LLM self-repair loops.

### 3.9 LLM Prompt Card (33 Lines — Ready to Copy-Paste)
```text
# blood-pptx Deck Spec (.deck.md) — LLM Prompt Card
Emit a single UTF-8 document. Separate slides with `---` on its own line.
Optional YAML-like frontmatter at top (between `---` lines):
  title, author, size (`16:9` | `4:3`), and `theme:` (2-space indented keys:
  `bg`, `fg`, `accent`, `accent2`, `muted`, `font_title`, `font_body`).
  Colors are `#RRGGBB` or `$token` (e.g. `$accent`).

Slide directives (top of slide, optional):
  @layout: blank | title | title-body | two-column | section | title-only
  @bg: #RRGGBB | $token
  @slot: left | right   (valid only on `two-column`)

Blocks:
  # Slide Title         (requires a layout with a title placeholder)
  ## Subtitle           (valid on `title` or `section` layouts)
  Plain paragraph text with **bold**, *italic*, `code`.
  - Bullet level 0      (indent 2 spaces per level, max level 8; `1.` for numbered)
  ![alt](path.png){x=1in y=2in w=5in fit=contain}  (units: in, cm, pt, px)
  | Col A | Col B |     (standard pipe table; every row must match header column count)
  |---|---:|
  | Val 1 | 42 |
  ```chart bar|column|line|pie title="Chart Title"
  categories: Q1, Q2, Q3
  series "Revenue": 10, 20, 35
  ```                   (series count must match categories; `pie` allows 1 series)
  :::notes
  Speaker notes text.
  :::

Rules:
- Never use `# Title` on `@layout: blank`.
- Never use `@slot: right` unless `@layout: two-column`.
- Keep all table rows equal width and all chart series equal length to `categories`.
```
*(Exact count: 33 lines.)*

---

## 4. Memory Architecture & `< 100 MB RSS` Budget Analysis

### 4.1 Measurement Plan (Peak RSS vs Deck Size)
Add a dedicated memory sweep mode to `bench/run.py --memory-sweep`:
- Sweep slide count: `10, 100, 500, 1,000` slides (fixed minimal media).
- Sweep media payload: `10, 50, 100, 200, 400 MB` (5 to 200 × 2 MiB stored PNGs) on 1,000 slides.
- Record **Peak RSS (`ru_maxrss` via `os.wait4`)** and **`VmHWM`** for every op (`open`, `extract_text`, `edit_one_run`, `save`, `create`, `preview_1`).
- Also run `blood profile --alloc --heap-live` on `std_1000` and `mem_budget_1000x400mb` to verify live heap stays bounded rather than ratcheting up with slide/media count.

### 4.2 Streaming Architecture (Zero Whole-File Buffers)

#### A. Streaming ZIP Reader & Writer (`src/zip_stream.blood`)
Why `pkg/zip` cannot meet the `< 100 MB` budget:
- `pkg/zip/zip.blood:74-78` caps `DEFAULT_MAX_ARCHIVE_BYTES = 256 MiB` and `DEFAULT_MAX_INFLATED_BYTES = 128 MiB`.
- `pkg/zip/zip.blood:242` (`let raw = zip_copy(data[start..entry_end])`) copies **every** entry's compressed bytes onto the heap during `from_bytes_with`.
- `pkg/zip/zip.blood:608` (`let out: Vec<u8> = Vec.with_capacity<u8>(total)`) allocates **one contiguous `Vec<u8>`** for the entire output archive.

**v0.2 Streaming Design (100% pure Blood using `std.sys.Fs`):**
1. **Open (`ZipReader` over `std.os.Fd`):**
   - Open file with `std.sys.Fs.open(path, .Read)` and query `std.sys.Fs.size(fd)` (`std/sys/fs.blood:187, 210`).
   - Read only the tail (last `min(size, 65_557 + 98)` bytes) via `std.sys.Fs.read_at(fd, at, len, mut buf)` (`pread`, `std/sys/fs.blood:214`) to locate EOCD + ZIP64 EOCD locator/record.
   - Read only the Central Directory slice (`cd_size` bytes — ~150 KB for 1,200 entries) via `Fs.read_at`.
   - Store compact `Vec<ZipEntryMeta>` (`path`, `method`, `crc32`, `compressed_size`, `uncompressed_size`, `local_header_offset`, `data_offset`, `external_attrs`) + `std.Map<str, u64>` lowercase OPC index. **Total open memory for 1,000 slides + 400 MB media: ~350 KB!**
   - Read individual XML parts on demand via `Fs.read_at(fd, data_offset, compressed_size, mut scratch_raw)` + `std.compress.deflate.inflate_consumed_with_scratch_into` (`std/compress/deflate/lib.blood:93`) into a reusable `Vec<u8>` buffer.
2. **Save (`ZipStreamWriter` over `std.os.Fd`):**
   - Open sibling temp file with `Fs.open(tmp_path, .WriteCreateTrunc)` and stream entries sequentially with `Fs.write_all(out_fd, chunk)` (`std/sys/fs.blood:193`), then atomically `Fs.rename(tmp_path, dest_path)` (`std/sys/fs.blood:164`) and `Fs.close(move out_fd)`.
   - **Untouched entries (raw passthrough):** Copy compressed bytes directly from `src_fd` to `out_fd` in 64 KiB chunks (`std.sys.COPY_CHUNK`, `std/sys/fs.blood:344`) using one reusable 64 KiB `std.bytes.Bytes` buffer — **zero inflate, zero deflate, zero entry-sized allocation**.
   - **New/dirty XML parts:** Serialize one part at a time into a reusable buffer, compress via `std.compress.deflate.deflate_with_scratch_into`, compute `std.hash.crc32`, write local header + payload via `Fs.write_all`, then **drop/clear the part's XML arena immediately**.
   - **New media files (streaming passthrough):** Add `add_picture_file(path: str, rect)` (used by `bppt new` and `create` benchmarks):
     - Read only the first 64 KiB with `Fs.read_at` to run `image.inspect` (PNG/JPEG/GIF/WebP dimensions & format — **zero pixel decode**).
     - Stream the file in 64 KiB chunks computing `std.hash.crc32_from(crc, chunk)` (`std/hash_fast.blood:71`) for CRC deduplication, then stream directly into `out_fd` as `.Stored` (PNG/JPEG/GIF/WebP) with 64 KiB RAM!
   - Write Central Directory + ZIP64 EOCD at the end from the compact `Vec<WrittenEntryMeta>` (~150 KB).

#### B. Per-Part XML DOM Arena & Deallocation
- Each parsed XML part owns its own `XmlArena` (`std.arena.Arena<NodeId, NodeRec>` + `std.bytes.Bytes` text pool).
- During streaming `create` / `bppt new` / `extract-text` / `replace-text`, only **one slide's `XmlArena`** is live at a time: once a slide is written to `ZipStreamWriter` (or flushed as compressed bytes for dirty slides), its `XmlArena` is dropped (owner goes out of scope per Blood ownership rule 1, `docs/features/ownership-spec.md:17`).
- For temporary parse/serialize scratch buffers inside a single part's processing, wrap in `provide { std.mem.Arena } { ... }` (`std/mem.blood:1-14`) so bump-allocated scratch slices are freed together on block exit with zero allocator overhead.
- After bulk operations (e.g., finishing a large flush or dropping a slide batch), optionally call `std.mem.trim_heap()` (`std/mem.blood:83-90`, calls `malloc_trim(0)` on Linux glibc) so freed glibc arenas return pages to the OS and don't inflate RSS.

### 4.3 What Blood 0.0.28 Ownership, Regions & Allocators Actually Allow (With Source Citations)
Verified directly against `anomalyco/blood@v0.0.28`:

| Mechanism | Source Citation | What It Allows in `blood-pptx` | Limitation / Caveat |
|---|---|---|---|
| **Single-owner deterministic drop** | `docs/features/ownership-spec.md:17-19` | Every `XmlArena` / `Vec<u8>` is freed immediately after its last use (even before block end) — no GC pauses or delayed reclamation. | Moving out of a `Vec` element requires `std.mem.take` / `std.mem.replace` (`std/mem.blood:60-81`) rather than `move v[i]` (rule 10). |
| **Scoped bump regions (`provide { std.mem.Arena }`)** | `std/mem.blood:1-14`, `docs/features/ownership-spec.md:111-116` | Zero-free-cost bump allocation over task scratch; freed in O(1) on every block exit; uncounted by `buffer_copy_budget` (`docs/blood-defaults.md:96`). | Arena-allocated `[T]` slices **cannot escape** the `provide` block (`region_escape_return`, rule 12). Great for per-part parse/format scratch; cannot store a long-lived `Presentation` DOM. |
| **Typed dense arenas (`std.arena.Arena<Id, T>`)** | `std/arena.blood:1-250` | Contiguous `buf<T>` storage with `@derive(std.arena.Ordinal)` `u32` IDs; zero pointer chasing; whole arena freed in one `free()` when dropped. | No per-slot reclamation without a free-list (unnecessary for per-part arenas that are dropped whole after write). |
| **Linear file handles & positional I/O (`std.sys.Fs`)** | `std/sys/fs.blood:187-278` | `open` → linear `std.os.Fd`, `read_at` (`pread`), `write_all`, `size`, `rename`, `close`, plus `mmap_ro_fd` (`std.ReadMap`). | `mmap_ro_fd` maps file pages into the process's resident set as touched (Linux counts mapped file pages in `VmRSS`/`ru_maxrss`!), so **use `read_at` with a 64 KiB buffer**, NOT `mmap_ro_fd`, to keep `ru_maxrss` < 100 MB on 400 MB files! |
| **Incremental CRC32 & scratch-reusing DEFLATE** | `std/hash_fast.blood:71`, `std/compress/deflate/lib.blood:93` | `crc32_from(crc, chunk)` hashes 64 KiB chunks with zero allocs; `inflate_consumed_with_scratch_into` / `deflate_with_scratch_into` reuse one scratch buffer across all parts. | `std.compress.deflate` compresses one whole part slice at a time (fine for XML parts which are 5–500 KB; media parts are `.Stored` and never deflated). |
| **Heap trimming (`std.mem.trim_heap`)** | `std/mem.blood:83-90` | Calls `malloc_trim(0)` on Linux glibc to release freed heap pages back to the OS. | Best-effort no-op on musl/WASM; glibc-only on Linux. |
| **Custom global/per-container allocators** | *(absent in `std`)* | Not available as a generic `Allocator` trait on `Vec<T>` in Blood 0.0.28. | Not needed: `std.arena.Arena<Id, T>` + `provide { std.mem.Arena }` + reusable buffers + streaming `Fd` I/O achieve the exact memory bound. |

### 4.4 Verdict on the `< 100 MB RSS` Target (1,000 Slides + 400 MB Media)
- **Is `< 100 MB RSS` reachable?** **YES — comfortably reachable for all file-backed operations (`Presentation.open`, `extract_text`, `edit_one_run`, `save`, `bppt new`, `preview_1`), with projected Peak RSS of ~25–45 MB.**
- **Memory budget breakdown (1,000 slides + 400 MB media):**
  - Binary text + Blood runtime + glibc baseline: **~11.5 MB** (measured)
  - `ZipReader` Central Directory + `Vec<ZipEntryMeta>` (1,210 entries) + `opc_index`: **~0.5 MB**
  - `presentation.xml` + `[Content_Types].xml` + cached `.rels` + layouts: **~0.5 MB**
  - Reusable inflate/deflate scratch + 64 KiB I/O copy buffer + active slide `XmlArena`: **~1.5 MB**
  - Dirty slide cache (1–50 edited slides; or 0 if flushed/streamed on `create`/`bppt new`): **~0.5–5 MB**
  - Preview 1 slide (1280×720 RGBA canvas + 1 decoded 2 MB image + Carlito TTFs): **~15–20 MB**
  - **Total Peak RSS:** **~15–20 MB** (open/extract/edit-1/save/create) and **~30–40 MB** (preview-1) — **2.5× to 5× below the 100 MB ceiling**.
- **Explicit caveat (in-memory API):** `Presentation.from_bytes(bytes: [u8])` and `prs.to_bytes() -> Vec<u8>` necessarily require the caller to hold the 400 MB slice/vector in RAM (~415–820 MB RSS). The `< 100 MB` budget applies to the file-backed streaming API (`Presentation.open`, `Presentation.save`, `Presentation.open_streaming` / `bppt`), and we should document this clearly.

---

## 5. Build Milestones (With Measurable Done Checks)

| Milestone | Scope | Measurable Done Check |
|---|---|---|
| **M1: Benchmark Suite (`bench/`)** | `gen_decks.py`, `run.py`, `blood_pptx_bench.blood`, `python-pptx` + `pptxgenjs` + Apache POI adapters, JSON + Markdown output, v0.1 baseline snapshot. | `python3 bench/run.py --tag v0.1` runs end-to-end, generates all 6 decks (incl. 400 MB), produces valid JSON + MD comparison table, and `tools/check_no_external_deps.py` passes. |
| **M2: Index Maps & Lazy Parsing (Opts A + B)** | `std.Map` OPC/rels/content-types/media-dedup caches, cached layouts, lazy `SlideState.doc`, deferred `flush()`. | All 38+ unit tests pass; `std_1000` `open` < 10 ms, `edit_one_run` < 15 ms, `create 1000s` > 5× faster than v0.1. |
| **M3: Streaming SAX `extract_text` (Opt C)** | Zero-DOM `xml.Scanner` + `bytes_at_into` text extractor (matching DOM output on slides, titles, tables, notes). | Output byte-identical to DOM extractor on all fixtures; `std_1000` `extract_text` < 15 ms (≥ 8× faster than 131 ms baseline) and < 100K allocs (`blood profile --alloc`). |
| **M4: Preview Optimization (Opt E)** | Fix `text_layout.blood` per-char allocs, `solid_image` / `svg.render_with_background`, integer `composite_over`, `PreviewCache` (parsed faces + glyph outline cache). | `std_10` `preview_1` < 10 ms (≥ 2.5× faster than 25.5 ms), allocs < 15K, `image.diff` vs v0.1 goldens `max_channel_diff <= 1`. |
| **M5: Streaming ZIP & `< 100 MB` Memory (Opt D)** | `src/zip_stream.blood` (`pread` CD-only open, 64 KiB raw passthrough write, ZIP64, streaming `add_picture_file`), `std.mem.trim_heap()`. | `mem_budget_1000x400mb` (1,000 slides + 400 MB media) succeeds for `open`, `extract_text`, `edit_one_run`, `save`, `create`, and `preview_1` with **Peak RSS < 100 MB** on every op; output opens cleanly in `python-pptx` and LibreOffice (`verify_interop.py`). |
| **M6: Flat Arena XML DOM & Interning (Opt F)** | `std.arena.Arena<NodeId, NodeRec>` + `SymId` interner + one-pass parse + in-place mutation; preserve public `XmlDoc`/`XmlElem` compatibility. | `text_heavy_100` `edit_one_run` + `save` ≥ 3× faster; `blood profile --alloc` shows ≥ 5× fewer DOM allocations; all round-trip & unknown-part preservation tests pass. |
| **M7: Declarative Spec, Builder & `bppt new`** | 6 standard layouts in `template.blood`, `.deck.md` parser + `.deck.json` loader, full validator with `line:col` `SpecError`, deterministic emitter, `DeckBuilder` fluent API, `bppt new` CLI, LLM prompt card in README/docs. | `bppt new` passes unit tests for every block type + every `SpecErrorCode`; two runs produce identical SHA-256; LibreOffice + `python-pptx` interop passes; LLM prompt card validated by generating a multi-slide deck and compiling cleanly. |
| **M8: Final Benchmark Report & CI Gate** | Re-run full `bench/run.py --tag v0.2`, publish v0.1 vs v0.2 vs competitors table, verify `blood check`, `blood lint`, `blood test`, `check_no_external_deps.py --self-test`, and `verify_interop.py`. | Zero lint/test/policy failures; all v0.2 targets met and recorded in `bench/results/v0.2.md`. |

---

## 6. Risks & Mitigations

1. **ZIP64 & data-descriptor compatibility in `zip_stream.blood`:** PowerPoint, LibreOffice, and Keynote emit varied ZIP flags (bit 3 data descriptors, ZIP64 extra fields on >4 GiB or >65,535 entries). *Mitigation:* Mirror `pkg/zip/zip/directory.blood`'s proven header parser, add fuzz/round-trip tests against `pkg/zip`, `python-pptx`, and LibreOffice, and fail closed on encrypted/split archives.
2. **Linux `mmap` RSS trap:** Using `std.sys.Fs.mmap_ro_fd` to read 400 MB `.pptx` files causes the kernel to charge touched page-cache pages to `ru_maxrss`, blowing the 100 MB budget even with zero heap allocations. *Mitigation:* Use `Fs.read_at` (`pread`) into a fixed 64 KiB buffer exclusively.
3. **SAX vs DOM `extract_text` drift:** Subtle differences on grouped shapes, `<a:fld>` fields, or table cell separators could break compatibility. *Mitigation:* Run differential tests asserting exact equality between SAX and DOM `extract_text` across all fixtures and `text_heavy_100`.
4. **Arena DOM refactor churn (M6):** `src/slide.blood`, `shape.blood`, `text.blood`, `table.blood`, and `chart.blood` currently rely on value-cloned `XmlElem` helpers (`blood-lint.json` allows `clone_in_loop`). *Mitigation:* Sequence M6 *after* M2–M5 so high-ROI wins land early without blocking; keep public `XmlDoc`/`XmlElem` signatures stable.
5. **Determinism regressions in `bppt new`:** Any accidental `std.Map` iteration order or wall-clock timestamp breaks byte-identical output. *Mitigation:* Dedicated determinism test in CI hashing two independent runs (with different temp paths) and asserting equal SHA-256.
6. **Java/Node availability in CI for `bench/`:** Downloading Apache POI jars or `pptxgenjs` in CI can be flaky. *Mitigation:* Make `bench/` an opt-in/scheduled workflow (not blocking PR unit tests), cache Maven/npm artifacts, and allow `bench/run.py --only blood,python` when Node/Java aren't installed.

---

## 7. Out of Scope for v0.2
- **Parallel/multi-threaded slide parsing or rendering** (single-threaded optimizations already exceed targets; multi-threading can wait for v0.3).
- **Full OOXML layout/theme inheritance engine** (master/layout cascade for arbitrary third-party PowerPoint themes in preview, SmartArt, animations, transitions, audio/video playback, EMF/WMF/SVG picture decoding).
- **CJK/RTL/complex script text shaping** (`pkg/text/font` has no GSUB/GPOS).
- **Live watch mode (`bppt new --watch`) or GUI viewer.**
- **Upstream modifications to `anomalyco/blood` `std` or `pkg/zip`** (v0.2 works strictly on stock Blood `0.0.28`).
