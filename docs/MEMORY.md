# Memory architecture — what Blood 0.0.28 allows (verified against the toolchain)

All signatures below were checked with `blood map/show` on Blood 0.0.28
(`#de7e0ab5`). The library is `caps: []`; only `bppt` provides
`std.sys.Host` (`[.Fs, .Stdio, .Env]`).

## Mechanisms blood-pptx actually uses

| Mechanism | Verified API | How v0.2 uses it | Measured effect |
|---|---|---|---|
| Single-owner deterministic drop | ownership rules (`blood guide ownership`): params borrow unless `mut`/`move`; values drop at last use | Each slide part's XML is a `Vec<u8>`/`str` owned by its `Part`; after `save_file` drains parts with `std.mem.replace`, buffers are freed before exit | No GC tail; RSS returns to baseline between ops |
| O(1) index maps | `std.Map<K,V>` (`Map.new/insert/lookup`, insertion-ordered) | `Presentation.index: Map<str,u64>` (lowercased OPC path → part index) + `media_dedup: Map<u64,str>` ((crc32,size) → media path) | Kills the v0.1 `O(S²)` linear `opc_find` scan; `open` on 1,000 slides ≈ 15 ms |
| Streaming file I/O | `std.sys.Fs.open/size/read_at(fd, at, len, mut Bytes)/write_all/rename` (`pread`, appends into a reusable `Bytes`) | `zip_central_from_file` reads only the EOCD tail + central directory (~150 KB for 1,210 entries); untouched entries copy raw-compressed in 64 KiB chunks (`zip_copy_entry_streaming`); new media streams from disk files in two 64 KiB passes (CRC, then copy) | 1,000 slides + 400 MB media: **19–22 MB peak RSS** for open/extract/edit/save/preview/create (bench/results/v0.2.json) |
| Scratch-reusing DEFLATE | `std.compress.deflate.deflate_with_scratch_into`, `inflate_raw` | One `CompressScratch` reused per archive write; XML parts inflated per-part on demand | No per-part scratch churn |
| Incremental CRC32 | `std.hash.crc32_from(crc, chunk)` | Media-file CRC computed over 64 KiB chunks without loading the file | File-backed media dedup + Stored entries at ~15 MB RSS |
| Typed dense arenas | `std.arena.Arena<Id,T>` + `@derive(std.arena.Ordinal)` (`Arena.new/alloc/at`) | **Available but not needed**: v0.2 keeps no recursive DOM at all — slide XML stays as per-part byte strings, read via the `xml.Scanner` SAX path and dropped after use. A flat arena DOM (plan candidate F) would only matter if a mutable DOM were retained; eliminating the DOM achieves the same allocation bound with less code. | SAX extract: 0 DOM allocations (vs 3.10M allocs / 317.7 MiB churn measured for the DOM design in PLAN-v0.2 §0) |
| Heap trim | `std.mem.trim_heap() -> bool` (glibc `malloc_trim`; best-effort no-op elsewhere) | Available to embedders; `bppt` does not need it because per-op buffers are already dropped deterministically and the process is short-lived | — |

## What Blood 0.0.28 does *not* give us (also verified)

- No generic `Allocator` parameter on `Vec<T>`/`Map` — pools are hand-rolled
  (reusable `Bytes` chunks, `DecodeScratch`-style scratch structs).
- `std.sys.Fs.mmap_ro_fd` exists but maps file pages into RSS on Linux as
  they are touched — deliberately **not** used for 400 MB decks; `read_at`
  into a fixed 64 KiB buffer is the bounded path.
- Scoped bump regions (`provide { std.mem.Arena }`) cannot escape their
  block, so they suit per-part scratch only, not a retained deck DOM.

## RSS budget accounting (mem_budget_1000x400mb, measured)

| Component | Approx |
|---|---:|
| bppt binary + Blood runtime baseline | ~15.8 MB |
| Central directory + entry metas + index map (~1,210 entries) | ~0.5 MB |
| presentation.xml / rels / content-types / layouts (small XML parts) | ~0.5 MB |
| One slide part inflated at a time (+ notes) | ~0.2 MB |
| 64 KiB copy chunk + deflate scratch | ~0.3 MB |
| Preview canvas 1280×720 RGBA (only for preview_1) | ~3.7 MB |
| **Observed peak (all ops incl. create)** | **19.2–21.6 MB** |

Caveat (unchanged from the plan): the in-memory API
(`Presentation.from_bytes` / `to_bytes`) necessarily holds the caller's
byte slice — the <100 MB budget applies to the file-backed path
(`Presentation.open` → `save_file`, and `bppt new` with file-backed
images), which is what `bppt` and the bench exercise. Authoring many
in-memory media parts via `add_media(bytes, …)` also holds those bytes;
`add_media_file(path, …)` keeps them on disk instead.
