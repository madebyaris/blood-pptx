# v0.2 changes — before/after measurements
Method: **before** = v0.1 library (origin/main `784331f`) measured on this machine with the bench harness (`baseline-v0.1.json`, blood-only run, median of 5 / 3 heavy; mem create single timed run). **After** = v0.2 on the same decks (`bench/results/v0.2.json`). POI cells merged from the v0.2-poi run on identical decks (competitor code unchanged between runs).
| Deck | Op | Before ms (RSS MB) | After ms (RSS MB) | Speedup |
|---|---|---:|---:|---:|
| std_10 | open | 2.5 (15.8) | 2.7 (15.8) | 0.94x |
| std_10 | extract_text | 2.3 (15.8) | 1.1 (15.8) | 2.06x |
| std_10 | edit_one_run | 1.4 (15.8) | 1.2 (15.8) | 1.16x |
| std_10 | save | 2.3 (15.8) | 1.7 (15.8) | 1.35x |
| std_10 | create | 7.6 (15.8) | 7.4 (15.8) | 1.04x |
| std_10 | preview_1 | 15.7 (15.8) | 18.4 (15.9) | 0.85x |
| std_100 | open | 16.4 (15.8) | 14.2 (15.9) | 1.15x |
| std_100 | extract_text | 15.6 (15.8) | 3.5 (15.9) | 4.42x |
| std_100 | edit_one_run | 5.8 (15.8) | 2.1 (15.9) | 2.74x |
| std_100 | save | 8.7 (15.8) | 4.0 (15.9) | 2.19x |
| std_100 | create | 106.1 (16.0) | 84.4 (16.2) | 1.26x |
| std_100 | preview_1 | 21.2 (16.0) | 18.4 (16.2) | 1.15x |
| std_1000 | open | 360.2 (35.2) | 137.4 (16.2) | 2.62x |
| std_1000 | extract_text | 267.8 (35.2) | 27.9 (16.2) | 9.61x |
| std_1000 | edit_one_run | 118.2 (35.4) | 10.5 (16.2) | 11.26x |
| std_1000 | save | 130.2 (37.6) | 28.4 (16.2) | 4.59x |
| std_1000 | create | 6516.0 (29.6) | 4086.1 (29.7) | 1.59x |
| std_1000 | preview_1 | 142.3 (42.2) | 26.5 (19.2) | 5.37x |
| text_heavy_100 | open | 194.6 (39.4) | 150.1 (19.2) | 1.30x |
| text_heavy_100 | extract_text | 263.2 (39.8) | 55.5 (19.2) | 4.74x |
| text_heavy_100 | edit_one_run | 71.5 (39.8) | 7.4 (19.2) | 9.71x |
| text_heavy_100 | save | 71.6 (40.5) | 9.9 (19.2) | 7.21x |
| text_heavy_100 | create | 806.1 (28.0) | 723.2 (28.4) | 1.11x |
| text_heavy_100 | preview_1 | 119.2 (51.8) | 54.2 (19.2) | 2.20x |
| img_heavy_200x2mb | open | FAIL | 31.0 (19.2) | FAIL→ok |
| img_heavy_200x2mb | extract_text | FAIL | 6.8 (19.2) | FAIL→ok |
| img_heavy_200x2mb | edit_one_run | FAIL | 3.4 (19.2) | FAIL→ok |
| img_heavy_200x2mb | save | FAIL | 683.3 (19.2) | FAIL→ok |
| img_heavy_200x2mb | create | 76050.0 (814.4) | 3176.8 (814.5) | 23.94x |
| img_heavy_200x2mb | preview_1 | FAIL | 714.8 (806.0) | FAIL→ok |
| mem_budget_1000x400mb | open | FAIL | 189.2 (19.2) | FAIL→ok |
| mem_budget_1000x400mb | extract_text | FAIL | 28.3 (19.2) | FAIL→ok |
| mem_budget_1000x400mb | edit_one_run | FAIL | 11.4 (19.2) | FAIL→ok |
| mem_budget_1000x400mb | save | FAIL | 719.5 (19.2) | FAIL→ok |
| mem_budget_1000x400mb | create | 527454.9 (832.7) | 7376.5 (832.8) | 71.50x |
| mem_budget_1000x400mb | preview_1 | FAIL | 649.3 (810.7) | FAIL→ok |

## Per-change notes
- **A Index/caches**: `opc_find` archive-index fast paths; part counters, layout list, presentation rels (deferred serialize) and content-types sets computed once per deck instead of rescans/reparses per slide.
- **B Lazy slides**: `SlideState.doc: Option<XmlDoc>`; open no longer inflates+parses every slide (std_1000 preview 142→~26 ms class; see table).
- **C SAX extract**: `extract_text` over `pkg/xml` Scanner (DOM only for notes), same SlideText semantics, all 43 tests green.
- **E Preview**: `solid_image` pre-reserved; per-char `Bytes` allocation removed in tokenize; prefix-fit measurement single-pass. Font parse per render remains (single-slide CLI process).
- **D Streaming**: raised zip caps (400 MB decks: FAIL→ok), `open_streaming`/`save_streaming` CD-only open + 64 KiB raw passthrough + raw-compressed archive entries (no inflate/deflate cycle at open). Remaining misses: `create` ~833 MB RSS (in-memory archive while authoring) and `preview_1` ~811 MB (in-memory decode path) — see docs/MEMORY.md.
- **F Arena DOM**: not done (deferred). The retained v0.1 DOM is clone-heavy (51M allocs profiling gen-create); create remains slower than python-pptx. Main remaining optimisation.

Competitor comparisons (same decks/files): see `bench/results/v0.2.md`.
