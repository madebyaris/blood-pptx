# Changelog

All notable changes to `blood-pptx` are recorded here. Versions follow
semver-ish increments while Blood is pre-alpha; the `version` in
`package.blood` and the git tag are kept in sync.

## Unreleased

### Security hardening for public release

- ZIP central-directory parsing (in-memory and streaming) is bounds- and
  overflow-checked: truncated name/extra/comment fields, ZIP64 records with
  overflowing offsets/sizes, and entry counts that cannot fit the central
  directory are rejected with a typed error instead of trapping.
- Entry names that are absolute, contain `..` segments, or are duplicated
  within an archive are rejected.
- Compression methods other than Stored (0) and Deflate (8) are rejected on
  open instead of being silently relabelled on save.
- XML nesting is capped at 256 levels and XML parts at 64 MiB inflated, in
  both the value DOM and the arena DOM.
- Preview rendering rejects frames over 16384 px per side or 64 megapixels.
- `bppt` writes output via a `CreateNew` temp file (no symlink following)
  and removes it on failure.
- ZIP64 local headers now always carry the real CRC32.

### Packaging

- Library package now declares `caps: [.Fs]` so external consumers can grant
  file access (`Dep { caps: [.Fs] }`); README install line updated
  accordingly (`--name blood_pptx --caps .Fs`).
- Toolchain pin raised to Blood 0.0.30 (`blood pkg update` lockfile refresh).
- `bppt --version` added.
- Benchmark-only CLI commands (`edit1`, `edit1-nosave`, `gen-create`) moved
  out of `bppt` into the harness-only `bppt-bench` binary under `bench/`.

## 0.2.0 — 2026-12-31

- Streaming open/save with file-backed media (constant ~19 MB RSS on the
  400 MB media-budget deck), direct-writer create path, SAX text extraction.
- Declarative deck spec (`.deck.md` / `.deck.json`) with `bppt new`/`check`.
- Per-part arena DOM edit path (`replace_text_all`).
- Benchmark results under `bench/results/` (Blood 0.0.28 measurements).

## 0.1.0 — 2026-12-31

- Initial pure-Blood `.pptx` create/read/edit/lossless round-trip/preview
  library modeled on python-pptx, plus the `bppt` CLI.
