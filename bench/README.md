# bench/

Benchmark suite for blood-pptx v0.2 (harness-only; python-pptx, pptxgenjs and
Apache POI live here and never in the shipped library/CLI).

## Corpus

`gen_decks.py` generates deterministic decks into `bench/.decks/` (gitignored)
using `bppt-bench gen-create` (bench/bench_cli; fixed ZIP timestamps + LCG media, so bytes are
identical across runs):

| Deck | Slides | Profile |
|---|---:|---|
| std_10 / std_100 / std_1000 | 10 / 100 / 1,000 | title + 5 bullets (+notes) per slide |
| text_heavy_100 | 100 | 40 paragraphs (bold/italic runs) + 10x6 table + notes |
| img_heavy_200x2mb | 200 | one ~2 MiB PNG per slide (~400 MB) |
| mem_budget_1000x400mb | 1,000 | 1,000 slides + 200 x 2 MiB media (~400 MB) |

## Run

```sh
blood build bppt.main -o bench/.bin/bppt --release   # or BPPT=/path/to/bppt
blood build --release bppt_bench.main -o bench/.bin/bppt-bench   # harness-only bench commands
cd bench && npm install pptxgenjs@4.0.1 (pinned in bench/package.json)  # optional
bash bench/adapters/poi_bench/build.sh                # optional (POI)
BPPT=$PWD/bench/.bin/bppt BPPT_BENCH=$PWD/bench/.bin/bppt-bench python3 bench/run.py --tag v0.2
python3 bench/run.py --tag smoke --only blood,python --decks std_10,std_1000
```

`run.py` times every (deck x op x tool) in isolated child processes:
1 warmup + N measured runs (default 5, heavy decks 3), reporting median/min/
max/IQR wall time, median+max peak RSS (`ru_maxrss` via `os.wait4`), and
output bytes. After `save`/`create` it smoke-checks slide count; after
`preview_1` it checks the PNG magic + dimensions. Results land in
`bench/results/<tag>.json` + `<tag>.md`.

Ops: `open`, `extract_text`, `edit_one_run` (open + replace one run, no
save), `save` (edit + write file), `create` (from scratch), `preview_1`
(slide 1 to 1280x720 PNG). Unsupported cells are reported as N/A with the
reason (pptxgenjs is write-only; python-pptx has no renderer). Missing
optional toolchains are reported as `skip`.

The committed reference snapshot is `results/baseline-v0.1.json` (the v0.1
measurements recorded in docs/PLAN-v0.2.md section 0, on the same workload
definitions). See `results/CHANGES.md` for per-change before/after notes.
