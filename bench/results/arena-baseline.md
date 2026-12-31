# blood-pptx bench results (arena-baseline)

- git: `47800bf` · 2026-12-31T16:02:40Z · Linux-6.12.120+-x86_64-with-glibc2.39 (x86_64)
- toolchains: {"blood_pptx_cli": "?", "python": "Python 3.12.3", "node": "v24.24.0", "java": "openjdk version \"21.0.13.1\" 2026-11-17", "poi_classpath_ready": true, "pptxgenjs_ready": false}
- bppt: `bin/bppt`

Median wall time (ms) / median peak RSS (MB) per op. `N/A` = library cannot do the op; `skip` = toolchain not installed.

## std_10

Deck bytes: 27805

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 1.15 / 16.2 | 120.04 / 35.7 | — | 707.73 / 128.5 | 104.66x |
| save | 1.64 / 16.2 | 123.96 / 36.1 | — | 786.28 / 139.0 | 75.40x |
| replace_text_all | 3.35 / 16.2 | 128.18 / 36.0 | — | 822.42 / 139.2 | 38.31x |

## std_100

Deck bytes: 219362

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 1.81 / 16.2 | 143.11 / 41.3 | — | 968.23 / 159.0 | 79.20x |
| save | 3.13 / 16.2 | 179.78 / 41.7 | — | 1168.75 / 178.0 | 57.46x |
| replace_text_all | 16.78 / 16.4 | 197.10 / 41.7 | — | 1201.17 / 176.6 | 11.74x |

## std_1000

Deck bytes: 2143261

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 9.96 / 16.4 | 380.62 / 96.1 | — | 2117.26 / 347.4 | 38.20x |
| save | 23.75 / 16.4 | 761.42 / 98.9 | — | 2946.94 / 501.9 | 32.07x |
| replace_text_all | 154.85 / 24.6 | 947.62 / 99.3 | — | 3132.69 / 537.7 | 6.12x |

## text_heavy_100

Deck bytes: 300786

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 5.64 / 19.4 | 201.29 / 77.2 | — | 1189.34 / 233.2 | 35.66x |
| save | 8.12 / 19.4 | 269.34 / 77.5 | — | 1608.69 / 332.4 | 33.18x |
| replace_text_all | 241.20 / 24.6 | 436.50 / 77.7 | — | 1725.08 / 350.9 | 1.81x |

## img_heavy_200x2mb

Deck bytes: 420567155

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 3.05 / 19.4 | 679.36 / 449.5 | — | 1758.97 / 753.0 | 222.74x |
| save | 481.60 / 19.4 | 10244.28 / 455.2 | — | 11517.77 / 803.3 | 21.27x |
| replace_text_all | 1363.33 / 809.9 | 10136.72 / 455.4 | — | 11574.65 / 807.3 | 7.44x |

## mem_budget_1000x400mb

Deck bytes: 422277258

| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |
|---|---:|---:|---:|---:|---:|
| edit_one_run | 10.47 / 19.4 | 862.46 / 498.9 | — | 3134.52 / 1361.1 | 82.33x |
| save | 530.74 / 19.4 | 10750.33 / 501.6 | — | 13377.81 / 1646.0 | 20.26x |
| replace_text_all | 1445.91 / 826.3 | 10869.80 / 501.8 | — | 13516.32 / 1587.3 | 7.52x |

## Memory budget (mem_budget_1000x400mb, blood-pptx)

| Op | median ms | peak RSS MB (median) | peak RSS MB (max) | status |
|---|---:|---:|---:|---|
| edit_one_run | 10.475 | 19.38 | 19.38 | ok |
| save | 530.737 | 19.38 | 19.38 | ok |
| replace_text_all | 1445.907 | 826.26 | 826.32 | ok |
