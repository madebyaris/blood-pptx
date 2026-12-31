# blood-pptx bench results (spot3)

- git: `69376fa` · 2026-12-31T13:21:54Z · Linux-6.12.120+-x86_64-with-glibc2.39 (x86_64)
- toolchains: {"blood_pptx_cli": "?", "python": "Python 3.12.3", "node": "v24.24.0", "java": "openjdk version \"21.0.13.1\" 2026-11-17", "poi_classpath_ready": false, "pptxgenjs_ready": false}
- bppt: `/agent/repos/blood-pptx/bench/.bin/bppt`

Median wall time (ms) / median peak RSS (MB) per op. `N/A` = library cannot do the op; `skip` = toolchain not installed.

## std_1000

Deck bytes: 2176686

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| create | 3986.77 / 29.1 | — | — | — | — |
| open | 131.83 / 18.4 | — | — | — | — |
| save | 14.79 / 18.4 | — | — | — | — |

## Memory budget (mem_budget_1000x400mb, blood-pptx)

| Op | median ms | peak RSS MB (median) | peak RSS MB (max) | status |
|---|---:|---:|---:|---|
