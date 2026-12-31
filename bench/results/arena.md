# Arena edit-path results

Per-part arena DOM (`src/xml_arena.blood`) replacing the clone-heavy value DOM
on the edit path, plus `bppt replace-text` on `open_streaming`.
Plan: `docs/PLAN-arena.md`. Raw data: `arena-baseline.{json,md}` (before) and
`arena-v0.2.{json,md}` (after), same harness/decks/machine (Linux x86_64,
Blood 0.0.28 `--release`, median of 5 runs / 3 for >50 MB decks, median
`ru_maxrss`). The baseline reproduces the plan's §1 profile almost exactly
(mem_budget replace_text_all 826.26 MB RSS here vs 826.13 MB in the plan;
text_heavy_100 allocs 3.12M/471.2 MiB identical), which validates the harness.

## Wall time / peak RSS (blood-pptx, median)

| Deck | Op | Before | After | Speedup |
|---|---|---:|---:|---:|
| std_10 | replace_text_all | 3.35 ms / 16.2 MB | 1.72 ms / 16.0 MB | 1.9x |
| std_100 | replace_text_all | 16.78 / 16.4 | 6.77 / 16.2 | 2.5x |
| std_1000 | edit_one_run | 9.96 / 16.4 | 8.80 / 16.2 | 1.1x |
| std_1000 | save | 23.75 / 16.4 | 22.99 / 16.2 | 1.0x |
| std_1000 | replace_text_all | 154.85 / 24.6 | 59.50 / 19.3 | 2.6x |
| text_heavy_100 | edit_one_run | 5.64 / 19.4 | 2.86 / 19.3 | 2.0x |
| text_heavy_100 | save | 8.12 / 19.4 | 4.93 / 19.3 | 1.6x |
| text_heavy_100 | replace_text_all | 241.20 / 24.6 | 31.67 / 19.3 | **7.6x** |
| mem_budget_1000x400mb | edit_one_run | 10.47 / 19.4 | 9.64 / 19.3 | 1.1x |
| mem_budget_1000x400mb | save | 530.74 / 19.4 | 481.43 / 19.3 | 1.1x |
| mem_budget_1000x400mb | replace_text_all | 1445.91 / **826.3** | 549.81 / **19.3** | 2.6x, **43x less RSS** |

`edit_one_run`/`save` were already streaming+lazy on this base, so their
remaining cost is dominated by `Slide.shapes` read conversion + zip
inflate/deflate; the arena win there is modest (see allocations). The
catastrophic paths (bulk replace, non-streaming replace-text open) are fixed.

## Allocations (`blood profile --release --alloc`, 1 run)

| Op | Before | After |
|---|---|---|
| text_heavy_100 replace_text_all | 3.12M allocs / 471.2 MiB / 2.77M buf-copies | 191.4K / 33.4 MiB / 32 |
| text_heavy_100 edit1-nosave | 64.5K / 10.4 MiB / 53.6K | 17.0K / 3.6 MiB / 9.8K |
| std_1000 replace_text_all | 2.11M / 347.9 MiB / 1.87M | 299.7K / 53.8 MiB / 32 |
| mem_budget replace_text_all | (plan: 2.15M / 1,921.6 MiB) | 306.9K / 57.8 MiB / 37 |

## Competitors on replace_text_all (after run, unchanged tools)

| Deck | blood-pptx | python-pptx | Apache POI |
|---|---:|---:|---:|
| text_heavy_100 | 31.7 ms / 19.3 MB | 504.5 ms / 77.8 MB | 1,789.6 ms / 339.4 MB |
| mem_budget_1000x400mb | 549.8 ms / 19.3 MB | 10,896 ms / 501.9 MB | 13,295.5 ms / 1,661.4 MB |

pptxgenjs: N/A (write-only).

## Plan targets: assessment

- text_heavy_100 replace_text_all ~7x faster: **met (7.6x)**. 20-25x fewer
  allocs: **missed — 16.3x fewer allocs, 14.1x fewer bytes** (buf-copies
  2.77M → 32). Remaining allocs are per-slide fixed costs: zip inflate/deflate
  internals, scanner buffer copy, name interning, rels loads. No
  `clone<Buf_XmlNode>`/`clone<Buf_XmlAttr>` remains on this path.
- mem_budget_1000x400mb replace_text_all ≤ 19 MB RSS: **19.3 MB median**
  (target met within measurement noise; the deck's media parts stay
  disk-backed via `open_streaming`, and per-slide arenas are dropped after
  writing, so the floor is the streaming runtime baseline, not DOM retention).
- edit_one_run allocs: 64.5K → 17.0K (3.8x), not the plan's hoped <6K —
  `Slide.shapes` still converts arena subtrees to `XmlElem` for the existing
  read parsers. Arena-native shape readers are the remaining limit; edits
  themselves (`set_shape_text` etc.) are fully in-place.

## Correctness evidence

- `blood test`: 51 passed (43 pre-existing + 8 arena golden tests:
  byte-identical round-trips incl. comments/CDATA/PIs/entities/quote style/
  `mc:AlternateContent`, BOM, malformed XML, in-place edit/detach/insert).
- `bench/verify_checks.py`: on std_10, python_pptx fixture and the 400 MB
  deck, `--slide 1` replace changes exactly `ppt/slides/slide1.xml`
  (SHA-256 per entry; all other entries identical) and two runs are
  byte-identical (deterministic).
- Interop: `tools/verify_interop.py` 6/6 PASS (python-pptx + LibreOffice),
  `tools/verify_spec.py --require-libreoffice` ok.
