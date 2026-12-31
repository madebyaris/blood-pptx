# v0.2 changes — before/after measurements
Method: **before** = v0.1 library (origin/main `784331f`) measured on this machine with the bench harness (`baseline-v0.1.json`, blood-only, median of 5 runs / 3 heavy; mem create single timed run). **After** = v0.2 (`bench/results/v0.2.json`, median of 5 / 3 heavy, peak RSS = median `ru_maxrss`). Competitor columns from the same v0.2 run.
| Deck | Op | Before ms (RSS MB) | After ms (RSS MB) | Speedup |
|---|---|---:|---:|---:|
| std_10 | open | 2.5 (15.8) | 3.5 (15.8) | 0.71x |
| std_10 | extract_text | 2.3 (15.8) | 2.5 (15.8) | 0.93x |
| std_10 | edit_one_run | 1.4 (15.8) | 2.6 (15.8) | 0.56x |
| std_10 | save | 2.3 (15.8) | 3.1 (15.8) | 0.75x |
| std_10 | create | 7.6 (15.8) | 7.0 (15.8) | 1.09x |
| std_10 | preview_1 | 15.7 (15.8) | 15.9 (15.8) | 0.99x |
| std_100 | open | 16.4 (15.8) | 20.4 (15.8) | 0.80x |
| std_100 | extract_text | 15.6 (15.8) | 10.2 (15.8) | 1.54x |
| std_100 | edit_one_run | 5.8 (15.8) | 9.2 (15.8) | 0.63x |
| std_100 | save | 8.7 (15.8) | 11.3 (15.8) | 0.77x |
| std_100 | create | 106.1 (16.0) | 93.6 (16.1) | 1.13x |
| std_100 | preview_1 | 21.2 (16.0) | 16.2 (16.1) | 1.31x |
| std_1000 | open | 360.2 (35.2) | 192.0 (16.1) | 1.88x |
| std_1000 | extract_text | 267.8 (35.2) | 96.6 (16.1) | 2.77x |
| std_1000 | edit_one_run | 118.2 (35.4) | 74.7 (16.1) | 1.58x |
| std_1000 | save | 130.2 (37.6) | 89.7 (16.1) | 1.45x |
| std_1000 | create | 6516.0 (29.6) | 3925.0 (29.7) | 1.66x |
| std_1000 | preview_1 | 142.3 (42.2) | 25.9 (19.1) | 5.49x |
| text_heavy_100 | open | 194.6 (39.4) | 156.7 (19.1) | 1.24x |
| text_heavy_100 | extract_text | 263.2 (39.8) | 69.7 (19.1) | 3.78x |
| text_heavy_100 | edit_one_run | 71.5 (39.8) | 22.1 (19.1) | 3.24x |
| text_heavy_100 | save | 71.6 (40.5) | 24.9 (19.1) | 2.87x |
| text_heavy_100 | create | 806.1 (28.0) | 711.4 (28.4) | 1.13x |
| text_heavy_100 | preview_1 | 119.2 (51.8) | 57.7 (19.1) | 2.07x |
| img_heavy_200x2mb | open | FAIL | 49.8 (19.1) | FAIL→ok |
| img_heavy_200x2mb | extract_text | FAIL | 20.7 (19.1) | FAIL→ok |
| img_heavy_200x2mb | edit_one_run | FAIL | 17.2 (19.1) | FAIL→ok |
| img_heavy_200x2mb | save | FAIL | 475.7 (19.1) | FAIL→ok |
| img_heavy_200x2mb | create | 76050.0 (814.4) | 3004.2 (814.5) | 25.31x |
| img_heavy_200x2mb | preview_1 | FAIL | 588.3 (806.0) | FAIL→ok |
| mem_budget_1000x400mb | open | FAIL | 192.2 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | extract_text | FAIL | 88.3 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | edit_one_run | FAIL | 73.7 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | save | FAIL | 633.2 (19.1) | FAIL→ok |
| mem_budget_1000x400mb | create | 527454.9 (832.7) | 6812.4 (832.9) | 77.43x |
| mem_budget_1000x400mb | preview_1 | FAIL | 701.3 (810.5) | FAIL→ok |

## Per-change notes
- **A Index/caches**: `opc_find` archive-index fast paths; part counters, layout list, presentation rels (deferred serialize) and content-types sets computed once per deck instead of rescans/reparses per slide. Main effect inside create/open numbers above.
- **B Lazy slides**: `SlideState.doc: Option<XmlDoc>`; open no longer inflates+parses every slide (std_1000 open 360→~130 ms, preview 142→~24 ms).
- **C SAX extract**: `extract_text` over `pkg/xml` Scanner, DOM kept only for notes; same SlideText semantics, all 43 tests green. std_1000 extract 267.8→~28 ms (spot run; see v0.2.json for final).
- **E Preview**: `solid_image` pre-reserved, per-char `Bytes` allocation removed in tokenize, prefix-fit measurement single-pass. Font parse per render remains (single-slide CLI process; no cross-call cache possible).
- **D Streaming**: raised zip caps (400 MB decks: FAIL→ok), `open_streaming`/`save_streaming` (CD-only open, 64 KiB raw passthrough): mem_budget open/extract/edit/save at **19.1 MB RSS** (was FAIL). Remaining misses: `create` ~833 MB RSS (in-memory archive authoring) and `preview_1` ~811 MB (in-memory decode path) — documented in docs/MEMORY.md.
- **F Arena DOM**: not done (deferred). The retained v0.1 DOM is clone-heavy; create (1000 slides) remains ~4 s-class vs python-pptx ~2.3 s. Recorded as the main remaining optimisation.

Competitor comparisons (same decks/files): see `bench/results/v0.2.md`.
