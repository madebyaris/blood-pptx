#!/usr/bin/env python3
"""Benchmark orchestrator.

Times each (deck x op x tool) in isolated child processes, reporting the
median wall time and median peak RSS (ru_maxrss via os.wait4) over N runs,
plus output size. Writes bench/results/<tag>.json and <tag>.md.

Usage:
  python3 bench/run.py --tag v0.2 [--only blood,python] [--decks std_10,...]
                       [--ops open,extract,...] [--runs 5] [--bppt PATH] [--bppt-bench PATH]
"""
import argparse
import json
import os
import platform
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from gen_decks import DECKS, CREATE_PARAMS  # noqa: E402

TOOLS = ["blood-pptx", "python-pptx", "pptxgenjs", "apache-poi"]
OPS = ["open", "extract_text", "edit_one_run", "save", "create", "preview_1", "replace_text_all"]

# Which ops each tool can perform (unsupported cells are reported, never faked).
SUPPORTED = {
    "blood-pptx": set(OPS),
    "python-pptx": {"open", "extract_text", "edit_one_run", "save", "create", "replace_text_all"},
    "pptxgenjs": {"create"},
    "apache-poi": {"open", "extract_text", "edit_one_run", "save", "create", "preview_1", "replace_text_all"},
}
NA_REASON = {
    ("python-pptx", "preview_1"): "python-pptx has no renderer",
    ("pptxgenjs", "open"): "pptxgenjs is write-only (cannot open .pptx)",
    ("pptxgenjs", "extract_text"): "pptxgenjs is write-only",
    ("pptxgenjs", "edit_one_run"): "pptxgenjs is write-only",
    ("pptxgenjs", "save"): "pptxgenjs is write-only",
    ("pptxgenjs", "preview_1"): "pptxgenjs has no renderer",
    ("pptxgenjs", "replace_text_all"): "pptxgenjs is write-only",
}


def slide_count_of(path):
    try:
        with zipfile.ZipFile(path) as z:
            return sum(1 for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
    except Exception:
        return -1


def png_dims(path):
    try:
        with open(path, "rb") as f:
            data = f.read(24)
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        w, h = struct.unpack(">II", data[16:24])
        return (w, h)
    except Exception:
        return None


def measure(argv, runs, heavy):
    """Run argv `runs` times in isolated children; return (times_ms, rss_mb_list, ok, stderr_tail)."""
    times = []
    rss = []
    err = ""
    n_runs = runs
    for _ in range(n_runs + 1):  # +1 warmup
        start = time.perf_counter_ns()
        with tempfile.TemporaryFile() as errf:
            proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=errf)
            _pid, status, rusage = os.wait4(proc.pid, 0)
            elapsed = (time.perf_counter_ns() - start) / 1e6
            proc.returncode = os.waitstatus_to_exitcode(status)
            errf.seek(0)
            err = errf.read().decode("utf-8", "replace")[-500:]
        if proc.returncode != 0:
            return [], [], False, err
        times.append(elapsed)
        # ru_maxrss is in KiB on Linux.
        rss.append(rusage.ru_maxrss / 1024.0)
    measured_times = times[1:]
    measured_rss = rss[1:]
    return measured_times, measured_rss, True, err


def poi_classpath():
    cache = os.path.join(HERE, ".cache", "poi")
    if not os.path.isdir(cache):
        return None
    jars = [os.path.join(cache, f) for f in os.listdir(cache) if f.endswith(".jar")]
    classes = os.path.join(HERE, "adapters", "poi_bench", "classes")
    if not jars or not os.path.isdir(classes):
        return None
    return classes + os.pathsep + os.pathsep.join(sorted(jars))


def build_argv(tool, op, deck_path, deck_name, out_path, png_path, bppt, bench_bin, create_params, poi_cp):
    params = create_params[deck_name][:]  # e.g. ["--slides", "100", ...]
    n_slides = params[params.index("--slides") + 1] if "--slides" in params else "10"
    if tool == "blood-pptx":
        if op == "open":
            return [bppt, "info", deck_path]
        if op == "extract_text":
            return [bppt, "extract-text", deck_path]
        if op == "edit_one_run":
            return [bench_bin, "edit1-nosave", deck_path, "BENCHEDIT"]
        if op == "save":
            return [bench_bin, "edit1", deck_path, "BENCHEDIT", "-o", out_path]
        if op == "create":
            return [bench_bin, "gen-create", out_path] + params
        if op == "preview_1":
            return [bppt, "preview", deck_path, "--slide", "1", "--out", png_path, "--width", "1280"]
        if op == "replace_text_all":
            return [bppt, "replace-text", deck_path, "--find", "slide", "--replace", "deck", "--out", out_path]
    if tool == "python-pptx":
        script = os.path.join(HERE, "adapters", "python_pptx_bench.py")
        py = sys.executable
        create_extra = params[2:] if len(params) > 2 else []
        mapping = {"open": "open", "extract_text": "extract", "edit_one_run": "edit1", "save": "save", "create": "create", "replace_text_all": "replace_all"}
        if op == "create":
            return [py, script, "create", deck_path, out_path, n_slides] + create_extra
        return [py, script, mapping[op], deck_path, out_path]
    if tool == "pptxgenjs":
        script = os.path.join(HERE, "adapters", "pptxgenjs_bench.mjs")
        return ["node", script, out_path, n_slides]
    if tool == "apache-poi":
        mapping = {"open": "open", "extract_text": "extract", "edit_one_run": "edit1", "save": "save", "create": "create", "preview_1": "preview1", "replace_text_all": "replace_all"}
        create_extra = params[2:] if len(params) > 2 else []
        argv = ["java", "-cp", poi_cp, "PoiBench", mapping[op], deck_path, out_path if op in ("save", "create", "replace_text_all") else png_path, n_slides] + create_extra
        return argv
    raise ValueError(tool)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="v0.2")
    ap.add_argument("--bppt", default=os.environ.get("BPPT", "bppt"))
    ap.add_argument("--bppt-bench", default=os.environ.get("BPPT_BENCH", "bppt-bench"))
    ap.add_argument("--only", default="")
    ap.add_argument("--decks", default="")
    ap.add_argument("--ops", default="")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--skip-poi-build-check", action="store_true")
    args = ap.parse_args()

    tools = args.only.split(",") if args.only else TOOLS
    alias = {"blood": "blood-pptx", "python": "python-pptx", "poi": "apache-poi", "pptxgenjs": "pptxgenjs"}
    tools = [alias.get(t.strip(), t.strip()) for t in tools]
    decks = args.decks.split(",") if args.decks else list(DECKS.keys())
    ops = args.ops.split(",") if args.ops else OPS

    decks_dir = os.path.join(HERE, ".decks")
    # Ensure corpus exists.
    subprocess.run([sys.executable, os.path.join(HERE, "gen_decks.py"), "--bppt", args.bppt_bench,
                    "--out-dir", decks_dir, "--only", ",".join(decks)], check=True)

    poi_cp = poi_classpath() if "apache-poi" in tools else None
    pptxgenjs_ok = os.path.isdir(os.path.join(HERE, "node_modules", "pptxgenjs")) or os.path.isdir(os.path.join(HERE, "adapters", "node_modules", "pptxgenjs"))

    try:
        pre_runs = subprocess.run([args.bppt, "--version"], capture_output=True, text=True, timeout=30)
        blood_version = pre_runs.stdout.strip() or "?"

        def _ver(cmd):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                return (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr) else "?"
            except Exception:
                return "unavailable"

        bench_version = _ver([getattr(args, "bppt_bench", args.bppt), "--version"]) if hasattr(args, "bppt_bench") else blood_version
        toolchains = {
            "blood_pptx_cli": blood_version,
            "blood_pptx_bench_cli": bench_version,
            "python": _ver([sys.executable, "--version"]),
            "node": _ver(["node", "--version"]),
            "java": _ver(["java", "-version"]),
            "poi_classpath_ready": bool(poi_cp),
            "pptxgenjs_ready": pptxgenjs_ok,
        }
    except Exception:
        toolchains = {}

    try:
        git_sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        git_sha = "?"

    cases = []
    for deck_name in decks:
        deck_path = os.path.join(decks_dir, f"{deck_name}.pptx")
        deck_bytes = os.path.getsize(deck_path) if os.path.exists(deck_path) else 0
        expected_slides = int(CREATE_PARAMS[deck_name][CREATE_PARAMS[deck_name].index("--slides") + 1])
        heavy = deck_bytes > 50_000_000
        runs = 3 if (heavy or args.runs == 3) else args.runs
        for op in ops:
            for tool in tools:
                if op not in SUPPORTED[tool]:
                    cases.append({
                        "deck": deck_name, "deck_bytes": deck_bytes, "op": op, "tool": tool,
                        "runs": 0, "median_ms": None, "min_ms": None, "max_ms": None, "iqr_ms": None,
                        "peak_rss_mb": None, "peak_rss_max_mb": None, "output_bytes": 0,
                        "status": "na", "error": NA_REASON.get((tool, op), "not supported"),
                    })
                    continue
                if tool == "pptxgenjs" and op == "create":
                    if not pptxgenjs_ok:
                        cases.append({
                            "deck": deck_name, "deck_bytes": deck_bytes, "op": op, "tool": tool,
                            "runs": 0, "median_ms": None, "min_ms": None, "max_ms": None, "iqr_ms": None,
                            "peak_rss_mb": None, "peak_rss_max_mb": None, "output_bytes": 0,
                            "status": "skip", "error": "pptxgenjs not installed (cd bench && npm install)",
                        })
                        continue
                    if "--media" in CREATE_PARAMS[deck_name]:
                        cases.append({
                            "deck": deck_name, "deck_bytes": deck_bytes, "op": op, "tool": tool,
                            "runs": 0, "median_ms": None, "min_ms": None, "max_ms": None, "iqr_ms": None,
                            "peak_rss_mb": None, "peak_rss_max_mb": None, "output_bytes": 0,
                            "status": "na", "error": "pptxgenjs embeds images as base64 data URIs; 2 MiB media parity not supported",
                        })
                        continue
                if tool == "apache-poi" and not poi_cp:
                    cases.append({
                        "deck": deck_name, "deck_bytes": deck_bytes, "op": op, "tool": tool,
                        "runs": 0, "median_ms": None, "min_ms": None, "max_ms": None, "iqr_ms": None,
                        "peak_rss_mb": None, "peak_rss_max_mb": None, "output_bytes": 0,
                        "status": "skip", "error": "POI not built (bash bench/adapters/poi_bench/build.sh) or Java unavailable",
                    })
                    continue
                with tempfile.TemporaryDirectory() as td:
                    out_path = os.path.join(td, "out.pptx")
                    png_path = os.path.join(td, "out.png")
                    argv = build_argv(tool, op, deck_path, deck_name, out_path, png_path, args.bppt, args.bppt_bench, CREATE_PARAMS, poi_cp)
                    times, rss_list, ok, err = measure(argv, runs, heavy)
                    output_bytes = 0
                    smoke_ok = True
                    smoke_note = ""
                    if ok:
                        if op in ("save", "create", "replace_text_all"):
                            output_bytes = os.path.getsize(out_path) if os.path.exists(out_path) else 0
                            got = slide_count_of(out_path)
                            want = expected_slides
                            smoke_ok = got == want
                            smoke_note = f"slide_count={got} want={want}"
                        elif op == "preview_1":
                            output_bytes = os.path.getsize(png_path) if os.path.exists(png_path) else 0
                            dims = png_dims(png_path)
                            smoke_ok = dims is not None
                            smoke_note = f"png_dims={dims}"
                    status = "ok" if (ok and smoke_ok) else "fail"
                    case = {
                        "deck": deck_name, "deck_bytes": deck_bytes, "op": op, "tool": tool,
                        "runs": len(times),
                        "median_ms": round(statistics.median(times), 3) if times else None,
                        "min_ms": round(min(times), 3) if times else None,
                        "max_ms": round(max(times), 3) if times else None,
                        "iqr_ms": round(statistics.quantiles(times, n=4)[2] - statistics.quantiles(times, n=4)[0], 3) if len(times) >= 2 else None,
                        "peak_rss_mb": round(statistics.median(rss_list), 2) if rss_list else None,
                        "peak_rss_max_mb": round(max(rss_list), 2) if rss_list else None,
                        "output_bytes": output_bytes,
                        "status": status,
                        "error": (err.strip()[-300:] if not ok else smoke_note if not smoke_ok else ""),
                    }
                    cases.append(case)
                    print(f"{deck_name:24s} {op:14s} {tool:12s} {status:5s} median={case['median_ms']}ms rss={case['peak_rss_mb']}MB out={output_bytes}", flush=True)

    results_dir = os.path.join(HERE, "results")
    os.makedirs(results_dir, exist_ok=True)
    doc = {
        "schema_version": 1,
        "tag": args.tag,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git_sha": git_sha,
        "host": {
            "os": platform.platform(),
            "machine": platform.machine(),
            "cpu": platform.processor() or "unknown",
            "python": sys.version.split()[0],
        },
        "toolchains": toolchains,
        "bppt": os.path.basename(args.bppt),
        "cases": cases,
    }
    json_path = os.path.join(results_dir, f"{args.tag}.json")
    with open(json_path, "w") as f:
        json.dump(doc, f, indent=2)

    md_path = os.path.join(results_dir, f"{args.tag}.md")
    with open(md_path, "w") as f:
        f.write(f"# blood-pptx bench results ({args.tag})\n\n")
        f.write(f"- git: `{git_sha}` · {doc['timestamp_utc']} · {doc['host']['os']} ({doc['host']['machine']})\n")
        f.write(f"- toolchains: {json.dumps(toolchains)}\n")
        f.write(f"- bppt: `{os.path.basename(args.bppt)}`\n\n")
        f.write("Median wall time (ms) / median peak RSS (MB) per op. `N/A` = library cannot do the op; `skip` = toolchain not installed.\n")
        for deck_name in decks:
            f.write(f"\n## {deck_name}\n\n")
            deck_bytes = next((c["deck_bytes"] for c in cases if c["deck"] == deck_name), 0)
            f.write(f"Deck bytes: {deck_bytes}\n\n")
            f.write("| Op | blood-pptx | python-pptx | pptxgenjs | Apache POI | blood vs python-pptx |\n")
            f.write("|---|---:|---:|---:|---:|---:|\n")
            for op in ops:
                cells = {}
                for tool in tools:
                    c = next((x for x in cases if x["deck"] == deck_name and x["op"] == op and x["tool"] == tool), None)
                    if c is None:
                        cells[tool] = "—"
                    elif c["status"] == "na":
                        cells[tool] = "N/A"
                    elif c["status"] == "skip":
                        cells[tool] = "skip"
                    elif c["status"] != "ok":
                        cells[tool] = f"FAIL ({c.get('error','')[:60]})"
                    else:
                        cells[tool] = f"{c['median_ms']:.2f} / {c['peak_rss_mb']:.1f}"
                b = next((x for x in cases if x["deck"] == deck_name and x["op"] == op and x["tool"] == "blood-pptx"), None)
                py = next((x for x in cases if x["deck"] == deck_name and x["op"] == op and x["tool"] == "python-pptx"), None)
                ratio = "—"
                if b and py and b.get("median_ms") and py.get("median_ms"):
                    ratio = f"{py['median_ms'] / b['median_ms']:.2f}x"
                f.write(f"| {op} | {cells.get('blood-pptx','—')} | {cells.get('python-pptx','—')} | {cells.get('pptxgenjs','—')} | {cells.get('apache-poi','—')} | {ratio} |\n")
        f.write("\n## Memory budget (mem_budget_1000x400mb, blood-pptx)\n\n")
        f.write("| Op | median ms | peak RSS MB (median) | peak RSS MB (max) | status |\n|---|---:|---:|---:|---|\n")
        for op in ops:
            c = next((x for x in cases if x["deck"] == "mem_budget_1000x400mb" and x["op"] == op and x["tool"] == "blood-pptx"), None)
            if c:
                f.write(f"| {op} | {c['median_ms']} | {c['peak_rss_mb']} | {c['peak_rss_max_mb']} | {c['status']} |\n")
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
