# blood-pptx bench results (arena-v0.2)

- git: `088f05b` · 2026-12-31T16:14:28Z · Linux-6.12.120+-x86_64-with-glibc2.39 (x86_64)
- toolchains: {"blood_pptx_cli": "?", "python": "Python 3.12.3", "node": "v24.24.0", "java": "openjdk version \"21.0.13.1\" 2026-11-17", "poi_classpath_ready": true, "pptxgenjs_ready": false}
- bppt: `bin/bppt`

Median wall time (ms) / median peak RSS (MB) per op. `N/A` = library cannot do the op; `skip` = toolchain not installed.

## std_10

Deck bytes: 27805

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 1.08 / 15.8 | 118.15 / 35.8 | — | 710.37 / 127.8 | 108.89x |
| save | 1.50 / 15.8 | 124.16 / 36.1 | — | 806.64 / 139.3 | 82.89x |
| replace_text_all | 1.72 / 16.0 | 126.72 / 36.1 | — | 811.13 / 139.5 | 73.84x |

## std_100

Deck bytes: 219362

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 1.72 / 16.0 | 142.37 / 41.3 | — | 974.95 / 157.9 | 82.77x |
| save | 3.04 / 16.0 | 182.37 / 41.7 | — | 1165.74 / 176.1 | 60.07x |
| replace_text_all | 6.77 / 16.2 | 198.64 / 41.7 | — | 1194.38 / 176.5 | 29.32x |

## std_1000

Deck bytes: 2143261

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 8.80 / 16.2 | 378.24 / 96.1 | — | 2134.10 / 347.9 | 43.00x |
| save | 22.99 / 16.2 | 762.36 / 98.8 | — | 2939.54 / 496.8 | 33.17x |
| replace_text_all | 59.50 / 19.3 | 961.88 / 99.4 | — | 3091.17 / 522.8 | 16.17x |

## text_heavy_100

Deck bytes: 300786

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 2.86 / 19.3 | 194.49 / 77.2 | — | 1200.69 / 233.7 | 68.10x |
| save | 4.93 / 19.3 | 331.29 / 77.5 | — | 1758.96 / 329.8 | 67.14x |
| replace_text_all | 31.67 / 19.3 | 504.50 / 77.8 | — | 1789.60 / 339.4 | 15.93x |

## img_heavy_200x2mb

Deck bytes: 420567155

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 2.82 / 19.3 | 594.20 / 449.6 | — | 1808.05 / 714.9 | 210.41x |
| save | 546.50 / 19.3 | 10239.49 / 455.3 | — | 11518.18 / 799.1 | 18.74x |
| replace_text_all | 477.49 / 19.3 | 10132.01 / 455.4 | — | 11697.13 / 812.9 | 21.22x |

## mem_budget_1000x400mb

Deck bytes: 422277258

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 9.64 / 19.3 | 804.35 / 498.9 | — | 2911.71 / 1355.2 | 83.47x |
| save | 481.43 / 19.3 | 10619.56 / 501.6 | — | 13166.91 / 1670.5 | 22.06x |
| replace_text_all | 549.81 / 19.3 | 10896.20 / 501.9 | — | 13295.52 / 1661.4 | 19.82x |

## Memory budget (mem_budget_1000x400mb, blood-pptx)

| Op | median ms | peak RSS MB (median) | peak RSS MB (max) | status |
|---|---:|---:|---:|---|
| edit_one_run | 9.636 | 19.27 | 19.27 | ok |
| save | 481.432 | 19.27 | 19.27 | ok |
| replace_text_all | 549.811 | 19.27 | 19.27 | ok |
