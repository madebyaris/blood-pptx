# blood-pptx bench results (spot1)

- git: `69376fa` · 2026-12-31T13:20:36Z · Linux-6.12.120+-x86_64-with-glibc2.39 (x86_64)
- toolchains: {"blood_pptx_cli": "?", "python": "Python 3.12.3", "node": "v24.24.0", "java": "openjdk version \"21.0.13.1\" 2026-11-17", "poi_classpath_ready": false, "pptxgenjs_ready": false}
- bppt: `/agent/repos/blood-pptx/bench/.bin/bppt`

Median wall time (ms) / median peak RSS (MB) per op. `N/A` = library cannot do the op; `skip` = toolchain not installed.

## std_1000

Deck bytes: 2176686

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| open | 126.33 / 15.8 | — | — | — | — |
| extract_text | 155.80 / 15.8 | — | — | — | — |
| edit_one_run | 8.74 / 15.8 | — | — | — | — |
| save | 12.84 / 15.8 | — | — | — | — |
| create | 4776.21 / 29.4 | — | — | — | — |
| preview_1 | 22.01 / 18.4 | — | — | — | — |

## Memory budget (mem_budget_1000x400mb, blood-pptx)

| Op | median ms | peak RSS MB (median) | peak RSS MB (max) | status |
|---|---:|---:|---:|---|
