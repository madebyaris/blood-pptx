# blood-pptx bench results (spot5)

- git: `69376fa` · 2026-12-31T13:24:10Z · Linux-6.12.120+-x86_64-with-glibc2.39 (x86_64)
- toolchains: {"blood_pptx_cli": "?", "python": "Python 3.12.3", "node": "v24.24.0", "java": "openjdk version \"21.0.13.1\" 2026-11-17", "poi_classpath_ready": false, "pptxgenjs_ready": false}
- bppt: `/agent/repos/blood-pptx/bench/.bin/bppt`

Median wall time (ms) / median peak RSS (MB) per op. `N/A` = library cannot do the op; `skip` = toolchain not installed.

## std_1000

Deck bytes: 2176686

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| extract_text | 28.47 / 15.8 | — | — | — | — |
| preview_1 | 34.83 / 18.0 | — | — | — | — |
| open | 133.97 / 15.8 | — | — | — | — |

## text_heavy_100

Deck bytes: 304157

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| extract_text | 51.61 / 15.8 | — | — | — | — |
| preview_1 | 64.36 / 17.4 | — | — | — | — |
| open | 144.28 / 15.8 | — | — | — | — |

## Memory budget (mem_budget_1000x400mb, blood-pptx)

| Op | median ms | peak RSS MB (median) | peak RSS MB (max) | status |
|---|---:|---:|---:|---|
