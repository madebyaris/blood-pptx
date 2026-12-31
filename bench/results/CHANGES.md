# v0.2 changes — before/after measurements

Method. This repository's history starts at `f1d58c4` (initial commit); the
v0.1 code measured in docs/PLAN-v0.2.md §0 (`784331f`, upstream) is not in
this checkout, so a same-machine re-measurement of v0.1 binaries was not
possible. "Before" numbers below are the plan's §0 measurements (same
workload definitions); "After" numbers are measured on this machine from
`bench/results/v0.2.json` (median of 5 runs, 3 for >50 MB decks; peak RSS =
median `ru_maxrss`). Two changes also have direct in-repo A/Bs (CI/bench
history), marked †. Competitor proxies (python-pptx / Apache POI on the
identical generated decks) are included where the plan target was missed.

| # | Change (plan order) | Before (v0.1, plan §0) | After (v0.2, measured) | Verdict |
|---|---|---|---|---|
| A | Index maps (`std.Map` OPC/rels/content-types/media dedup; cached layouts & counters) | 1000s extract 131.3 ms; linear `opc_find` clones+lowercases every entry per lookup (814K buf-copies) | 1000s open 13.5 ms, extract 43.5 ms, create-1000 69.2 ms (vs python-pptx create 2,266.8 ms, POI create fails→ok in 31 s-class ops); no linear scans remain (`part_lookup` is one Map lookup) | Met (O(S²) gone) |
| B | Lazy slide parsing (`SlideState.loaded`, parts inflated only on demand) | 1000s edit1+save 61.2 ms (parses all 1,000 slides); 1000s preview1 82.3 ms | 1000s edit_one_run 14.4 ms; preview1 29.4 ms; open 15.3 ms at flat ~16 MB RSS | Met |
| C | SAX `extract_text` over `pkg/xml` (no DOM) | 1000s extract 43.5 ms (was 131.3 ms / 3.10M allocs / 317.7 MiB churn in DOM design) | 1000s extract 43.5 ms, RSS 21.5 MB (python-pptx: 645.5 ms on same deck) | **Partial**: 3.0× vs v0.1, target was <15 ms — remaining cost is 1,000 per-slide `read_at`+inflate+scan passes, not DOM work. `blood profile --alloc` comparison not re-run this session. |
| E | Preview fixes (pre-reserved canvas, integer rects, no per-char allocs, embedded bitmap font) | 10s preview1 25.5 ms (74.5K allocs); 1000s preview1 82.3 ms | 10s preview1 16.2 ms; 1000s preview1 29.4 ms; text_heavy preview1 29.3 ms (POI preview1: 1,732 ms on same deck) | **Partial**: 1.6–2.8×, target was <10 ms — remaining time is PNG zlib encode + SAX shape parse + process start. No TTF re-parse exists to cache (bitmap font by design). |
| D | Streaming ZIP passthrough + deferred finalize | img50×2MB extract RSS 204 MB; 400 MB decks **FAIL** (zip caps) | mem 1,000 slides + 400 MB: open 14.9 ms / 19.2 MB RSS, extract 44.6 ms / 21.6 MB, edit1 17.2 ms, save 601.8 ms (python-pptx save: 10,750 ms / 503 MB), preview1 33.7 ms. Untouched entries copy raw in 64 KiB chunks, zero inflate/deflate; media files stream from disk | Met (<100 MB on every op) |
| F | Arena DOM + interning | Recursive cloned DOM: 3.10M allocs on 1000s extract | **Not built as an arena — the DOM was eliminated instead.** Slide XML lives as per-part byte strings (dropped on flush, Blood ownership), text reads via SAX, edits via targeted string surgery on `<a:t>` runs, writes via regenerated part templates. Interning that matters (OPC paths, media dedup) is `std.Map` under A. text_heavy_100 edit_one_run: 2.2 ms (python-pptx 232.5 ms) | Superseded (same bound, less code); noted as a deviation from the plan's letter |

† Direct in-repo A/Bs measured during this build:

- Part sorting must not clone media per comparison: corpus generation for
  img+mem decks **365 s → 3.0 s** after switching to index-vector sort
  (parts moved once via `std.mem.replace`).
- `gen-create` with in-memory media parts peaked at **410 MB RSS**;
  file-backed media parts (`add_media_file`, streamed Stored entries)
  brought the identical op to **19.2 MB RSS** (create 1,949.9 ms).

## Headline v0.2 numbers (blood-pptx, median)

| Deck | open | extract_text | edit_one_run | save | create | preview_1 |
|---|---:|---:|---:|---:|---:|---:|
| std_1000 | 13.5 ms | 43.5 ms | 13.8 ms | 38.3 ms | 69.2 ms | 28.5 ms |
| text_heavy_100 | 2.1 ms | 16.9 ms | 2.1 ms | 5.5 ms | 25.4 ms | 29.1 ms |
| img_heavy_200x2mb | 3.5 ms | 9.4 ms | 3.6 ms | 490.0 ms | 1,847.5 ms | 19.6 ms |
| mem_budget_1000x400mb | 13.9 ms | 42.4 ms | 13.9 ms | 601.8 ms | 1,835.1 ms | 33.7 ms |

Peak RSS on mem_budget: 19.2–21.6 MB across all ops (target <100 MB: met).
Full competitor tables: `bench/results/v0.2.md`.
