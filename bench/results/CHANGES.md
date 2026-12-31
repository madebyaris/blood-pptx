# v0.2 changes — before/after measurements
Method: **before** = v0.1 library (origin/main `784331f`) measured on this machine with the bench harness (`baseline-v0.1.json`, blood-only, median of 5 / 3 heavy; mem create single timed run). **After** = final v0.2 head (`bench/results/v0.2.json`, full matrix incl. pptxgenjs + POI on identical decks). Peak RSS = median `ru_maxrss`.
| Deck | Op | Before ms (RSS MB) | After ms (RSS MB) | Speedup |
|---|---|---:|---:|---:|
| std_10 | open | 2.5 (15.8) | 2.3 (15.8) | 1.08x |
| std_10 | extract_text | 2.3 (15.8) | 1.0 (15.8) | 2.28x |
| std_10 | edit_one_run | 1.4 (15.8) | 1.2 (15.8) | 1.23x |
| std_10 | save | 2.3 (15.8) | 1.6 (15.8) | 1.42x |
| std_10 | create | 7.6 (15.8) | 3.4 (15.8) | 2.25x |
| std_10 | preview_1 | 15.7 (15.8) | 15.8 (15.8) | 1.00x |
| std_100 | open | 16.4 (15.8) | 13.5 (15.8) | 1.21x |
| std_100 | extract_text | 15.6 (15.8) | 3.3 (15.8) | 4.76x |
| std_100 | edit_one_run | 5.8 (15.8) | 2.0 (15.8) | 2.92x |
| std_100 | save | 8.7 (15.8) | 3.4 (15.8) | 2.58x |
| std_100 | create | 106.1 (16.0) | 18.4 (16.0) | 5.75x |
| std_100 | preview_1 | 21.2 (16.0) | 16.1 (16.0) | 1.32x |
| std_1000 | open | 360.2 (35.2) | 126.2 (16.0) | 2.85x |
| std_1000 | extract_text | 267.8 (35.2) | 26.0 (16.0) | 10.31x |
| std_1000 | edit_one_run | 118.2 (35.4) | 10.2 (16.0) | 11.60x |
| std_1000 | save | 130.2 (37.6) | 24.4 (16.0) | 5.34x |
| std_1000 | create | 6516.0 (29.6) | 999.2 (19.0) | 6.52x |
| std_1000 | preview_1 | 142.3 (42.2) | 23.9 (19.1) | 5.95x |
| text_heavy_100 | open | 194.6 (39.4) | 135.4 (19.1) | 1.44x |
| text_heavy_100 | extract_text | 263.2 (39.8) | 50.3 (19.1) | 5.23x |
| text_heavy_100 | edit_one_run | 71.5 (39.8) | 5.6 (19.1) | 12.69x |
| text_heavy_100 | save | 71.6 (40.5) | 8.3 (19.1) | 8.59x |
| text_heavy_100 | create | 806.1 (28.0) | 93.9 (19.1) | 8.58x |
| text_heavy_100 | preview_1 | 119.2 (51.8) | 51.1 (19.1) | 2.33x |
| img_heavy_200x2mb | open | FAIL | 29.2 (19.1) | FAIL→ok |
| img_heavy_200x2mb | extract_text | FAIL | 6.3 (19.1) | FAIL→ok |
| img_heavy_200x2mb | edit_one_run | FAIL | 3.0 (19.1) | FAIL→ok |
| img_heavy_200x2mb | save | FAIL | 535.4 (19.1) | FAIL→ok |
| img_heavy_200x2mb | create | 76050.0 (814.4) | 2122.2 (19.1) | 35.84x |
| img_heavy_200x2mb | preview_1 | FAIL | 46.9 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | open | FAIL | 129.3 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | extract_text | FAIL | 26.6 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | edit_one_run | FAIL | 9.9 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | save | FAIL | 519.0 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | create | 527454.9 (832.7) | 3184.3 (19.4) | 165.64x |
| mem_budget_1000x400mb | preview_1 | FAIL | 52.9 (19.8) | FAIL→ok |

## Round-2 changes (direct writer, streaming create/preview)
- **Create path**: spec bridge emits slide XML directly (shape elements serialized + spliced into the template, one commit per slide; notes likewise from the template string; slide rels tracked in memory). Before (DOM bridge): std_1000 create 3,925 ms / 51M allocs (`blood profile --alloc`: 8,237 MiB churn). After: ~999 ms. Text-heavy create 633→94 ms.
- **Content-types doc cache**: `[Content_Types].xml` parsed once per deck and appended in memory (serialized once at flush) instead of parse+serialize+deflate per new part — this alone was ~2.3 ms/slide in gen-create (bisected).
- **File-backed media create**: `register_file_media` streams CRC (64 KiB chunks) and the ZIP writer streams the file; slide parts written from the in-memory archive (small XML only). mem_budget create: 833 MB → **19.4 MB RSS**, 7,376→3,184 ms.
- **Streaming preview**: `render_slide_png_fs` preloads only the requested slide's pictures (from the stream file when needed); `bppt preview` (PNG) opens via `open_streaming`. mem preview: 811 MB / 701 ms → **19.8 MB / 53 ms**. Old public render API unchanged.
- **pptxgenjs**: pinned `pptxgenjs@4.0.1` in `bench/package.json` (bench-only); create cells filled on std/text decks (media decks remain documented N/A: base64 embedding parity).

## Per-change notes (round 1)
- **A Index/caches**: `opc_find` archive-index fast paths; part counters, layout list, presentation rels (deferred serialize), content-types sets computed once per deck.
- **B Lazy slides**: `SlideState.doc: Option<XmlDoc>`; open no longer inflates+parses every slide.
- **C SAX extract**: `extract_text` over `pkg/xml` Scanner (DOM only for notes), same SlideText semantics, all 43 tests green.
- **E Preview**: `solid_image` pre-reserved; per-char `Bytes` allocation removed in tokenize; single-pass prefix-fit measurement. Font parse per render remains.
- **D Streaming**: raised zip caps (400 MB decks FAIL→ok), CD-only `open_streaming`, raw-compressed archive entries (no inflate/deflate cycle at open), 64 KiB raw passthrough save. `create`/`preview_1` initially missed RSS (833/811 MB); round 2 above fixes both (<20 MB).
- **F Arena DOM**: still not done as an arena; the round-2 direct writer bypasses DOM cloning for the create path instead (retained DOM remains for editing APIs). Remaining create cost is per-part deflate + rels serialization.

Competitor tables (blood vs python-pptx, pptxgenjs, Apache POI on identical decks): `bench/results/v0.2.md`.

## Arena edit path (docs/PLAN-arena.md, post-v0.2)

- **Arena DOM**: `src/xml_arena.blood` — per-part `ArenaDoc` (std.arena pools, interned names, source spans, copy-on-write texts). Slide edits, `replace_text_in`, `presentation.xml` and content-types ops run on it in place; dirty arenas are serialized and dropped at flush; bulk replace drops each uncached slide after writing it. `bppt replace-text` now uses `open_streaming`.
- **Bench**: new `replace_text_all` op (blood/python-pptx/Apache POI; pptxgenjs N/A write-only). Baseline (`arena-baseline.*`) reproduces the plan's §1 numbers almost exactly. After (`arena-v0.2.*`): text_heavy_100 replace_text_all 241.2 → 31.7 ms (7.6x, allocs 3.12M/471.2MiB/2.77M copies → 191K/33.4MiB/32); std_1000 replace 154.9 → 59.5 ms; mem_budget_1000x400mb replace_text_all 1445.9 ms / 826.3 MB → 549.8 ms / 19.3 MB. See `bench/results/arena.md` for the full table and target assessment.
