# Memory architecture — what Blood 0.0.28 allows (verified against the toolchain)

All signatures below were checked with `blood map/show` on Blood 0.0.28
(`#de7e0ab5`). The library is `caps: []`; only `bppt` provides
`std.sys.Host` (`[.Fs, .Stdio, .Env]`).

## Two data paths

| Path | Entry points | Memory behaviour |
|---|---|---|
| In-memory (default, v0.1) | `Presentation.open` / `from_bytes`, `to_bytes`, `save` | Whole OPC package in a `zip.Archive` (untouched parts keep compressed bytes). Simple, lossless; RSS scales with file size (~2× file size transiently on open). |
| File-backed streaming (v0.2) | `Presentation.open_streaming`, `save_streaming` (and `save` delegates when streaming); `bppt info/extract-text/edit1` use it | Central directory only at open (~150 KB for 1,210 entries); media parts stay on disk and copy raw on save in 64 KiB chunks; small XML parts load into the archive. Measured: 1,000 slides + 400 MB media → **15.8 MB peak RSS** for open/extract/edit/save. |

## Mechanisms used (verified APIs)

| Mechanism | API | Use |
|---|---|---|
| Single-owner deterministic drop | ownership rules (`blood guide ownership`) | Per-part buffers freed at scope exit; no GC tail |
| Index maps | `std.Map<K,V>` (`insert/lookup/keys_view`) | OPC counters computed once at open; media dedup `(crc32,size)→path`; content-types override/default sets parsed once per deck (was: re-parsed + re-deflated on every `add_slide`); presentation-rels cached + serialized once at flush (was: per-slide) |
| Lazy parts | `Option<XmlDoc>` slide states (v0.2) | Slide XML inflates/parses only on first access; read-only accessors parse a temporary without mutating the cache |
| Streaming file I/O | `std.sys.Fs.open/size/read_at(fd,at,len,mut Bytes)/write_all/rename/stat` (`pread` into a reusable 64 KiB buffer) | `src/zip_stream.blood`: CD-only open, raw passthrough copy, media-file CRC via `std.hash.crc32_from` |
| Scratch-reusing DEFLATE | `std.compress.deflate.*_with_scratch_into`, `inflate_raw` | One scratch per archive write |
| Raised zip caps | `zip.Options.default()` fields via `zip_options_big()` | 400 MB decks no longer rejected by the 256 MiB/128 MiB defaults |
| Heap trim | `std.mem.trim_heap() -> bool` | Available (glibc `malloc_trim`); not needed — buffers drop deterministically and `bppt` is short-lived |
| Typed arenas | `std.arena.Arena<Id,T>` + `@derive(std.arena.Ordinal)` | **Available but not adopted**: the retained v0.1 DOM (`src/xml_dom.blood`) is clone-heavy by design (value semantics); an arena rewrite is plan candidate F, deferred — see bench/results/CHANGES.md. The SAX extract path avoids the DOM entirely for the hot read op. |

## Deliberately not used

- `std.sys.Fs.mmap_ro_fd` — mapped pages count toward RSS as touched on
  Linux; `read_at` into 64 KiB buffers is the bounded path.
- Scoped bump regions (`provide { std.mem.Arena }`) cannot escape their
  block; unsuitable for a retained deck.
- No generic `Allocator` parameter exists on `Vec<T>`/`Map` in 0.0.28 —
  pools are hand-rolled (reusable buffers, counters, dedup maps).

## Measured RSS (bench/results/v0.2.json, mem_budget_1000x400mb)

| Op (streaming path) | Peak RSS |
|---|---:|
| open / extract_text / edit_one_run / save | 15.8 MB |
| create (`bppt gen-create` / `bppt new` with file-backed images) | 19.4 MB — media registered file-backed (`register_file_media`: streaming CRC in 64 KiB chunks) and streamed into the ZIP at save; slide XML parts are small and held in the archive |
| preview_1 (`bppt preview` PNG path) | 19.8 MB — `render_slide_png_fs` preloads only the requested slide's pictures (from the stream file when the deck was opened streaming); the original public render API is unchanged |
