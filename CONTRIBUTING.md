# Contributing

## Hard rule: fully native Blood

`blood-pptx` and `bppt` are 100% pure Blood. Runtime dependencies are limited
to Blood `std` and Anomaly's first-party `pkg/` packages (`source: .Blood`):
`zip`, `xml`, `image`, `svg`, `text.font`. No C, no FFI/`extern`, no
third-party Blood packages, and no process spawning — the CLI deliberately
has no `.Process` capability.

`tools/check_no_external_deps.py` is the CI gate enforcing this. Run it
locally before submitting:

```sh
python3 tools/check_no_external_deps.py
python3 tools/check_no_external_deps.py --self-test
```

python-pptx, LibreOffice, Node/pptxgenjs and Apache POI may be used in the
test/benchmark harness (`tools/`, `bench/`), but never at runtime.

## Develop

Requires the Blood version pinned in `workspace.blood` (0.0.30).

```sh
blood check
blood lint
blood test
blood build --release bppt.main -o bin/bppt
```

Tests live beside the code as `*_tests.blood`. Add regression tests for
malformed-input fixes — hostile-input cases belong in
`src/zip_stream_tests.blood`, `src/xml_dom_tests.blood`,
`src/xml_arena_tests.blood` and `src/preview/preview_tests.blood`.

## Pull requests

- Keep the dependency gate green; do not add manifests mentioning FFI or
  `.Process`.
- Update `CHANGELOG.md` under "Unreleased" for user-visible changes.
- Keep README benchmark numbers honest: state the method and caveats next to
  any claim, and do not copy numbers between machines.
- Security issues: follow `SECURITY.md` (private reporting), not a public PR.
