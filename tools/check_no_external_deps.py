#!/usr/bin/env python3
"""CI policy gate for the hard dependency rule (see README "Dependencies").

Fails (exit 1) when:
  * any package.blood / workspace.blood declares a dependency whose source is
    not `.Blood` (Anomaly pkg) or `.Path` (workspace member);
  * any manifest mentions ffi / allow_ffi / allow_callbacks / .Process;
  * package.lock references any Git URL other than anomalyco/blood;
  * any shipped .blood source (comments and string literals stripped) uses
    extern service, @export/@c_fn/@indirect/@objc, std.os.Libc, std.ffi,
    std.Unsafe, or std.sys.Process.

Usage: python3 tools/check_no_external_deps.py [ROOT] [--self-test]
"""
import pathlib
import re
import shutil
import sys
import tempfile

MANIFESTS = ["package.blood", "workspace.blood", "cli/package.blood", "examples/package.blood"]
SOURCE_DIRS = ["src", "cli/src", "examples/src"]
ALLOWED_LOCK_URL = "https://github.com/anomalyco/blood.git"

FORBIDDEN_SOURCE = [
    (r"\bextern\s+service\b", "extern service"),
    (r"@export\b", "@export"),
    (r"@c_fn\b", "@c_fn"),
    (r"@indirect\b", "@indirect"),
    (r"@objc\b", "@objc"),
    (r"@objc_block\b", "@objc_block"),
    (r"std\.os\.Libc\b", "std.os.Libc"),
    (r"std\.ffi\b", "std.ffi"),
    (r"std\.Unsafe\b", "std.Unsafe"),
    (r"std\.sys\.Process\b", "std.sys.Process"),
]

FORBIDDEN_MANIFEST = ["ffi:", "allow_ffi", "allow_callbacks"]


def strip_strings_and_comments(text: str) -> str:
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        # raw string r#"..."# / r"..."
        if c == "r" and i + 1 < n and text[i + 1] == '"':
            j = text.find('"', i + 2)
            if j == -1:
                break
            out.append(" ")
            i = j + 1
            continue
        if c == "r" and i + 2 < n and text[i + 1] == "#" and text[i + 2] == '"':
            j = text.find('"#', i + 3)
            if j == -1:
                break
            out.append(" ")
            i = j + 2
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            if j == -1:
                break
            out.append("\n")
            i = j + 1
            continue
        if c == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == '"':
                    break
                j += 1
            out.append(" ")
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def find_blocks(text: str, keyword: str):
    """Yield the {...} block following each `keyword` (for Dep {..} / Grant {..})."""
    for m in re.finditer(rf"\b{keyword}\s*\{{", text):
        start = m.end()
        depth = 1
        i = start
        while i < len(text) and depth > 0:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        yield text[start:i - 1]


def check_manifest(path: pathlib.Path, errors: list[str]) -> None:
    # Drop full-line comments so prose may mention forbidden words without
    # triggering the gate; code lines (incl. https:// URLs) are kept intact.
    text = "\n".join(
        line for line in path.read_text().splitlines()
        if not line.lstrip().startswith("//")
    )
    for bad in FORBIDDEN_MANIFEST:
        if bad in text:
            errors.append(f"{path}: manifest contains forbidden '{bad}'")
    if re.search(r"\.Process\b", text):
        errors.append(f"{path}: manifest grants .Process capability")
    for block in list(find_blocks(text, "Dep")) + list(find_blocks(text, "Grant")):
        m = re.search(r"source:\s*(\.Blood|\.Path|\.Git|\S+)", block)
        if m is None:
            continue  # no source: workspace member by name, allowed
        src = m.group(1)
        if src not in (".Blood", ".Path"):
            errors.append(f"{path}: dependency source '{src}' is not .Blood or .Path: {{{block.strip()[:80]}}}")


def check_lockfile(root: pathlib.Path, errors: list[str]) -> None:
    lock = root / "package.lock"
    if not lock.exists():
        return
    for url in re.findall(r'url:\s*"([^"]+)"', lock.read_text()):
        if url != ALLOWED_LOCK_URL:
            errors.append(f"package.lock: unexpected dependency URL {url}")


def check_sources(root: pathlib.Path, errors: list[str]) -> None:
    for d in SOURCE_DIRS:
        base = root / d
        if not base.exists():
            continue
        for f in sorted(base.rglob("*.blood")):
            cleaned = strip_strings_and_comments(f.read_text())
            for pattern, label in FORBIDDEN_SOURCE:
                if re.search(pattern, cleaned):
                    errors.append(f"{f.relative_to(root)}: forbidden construct '{label}'")


def run_check(root: pathlib.Path) -> list[str]:
    errors: list[str] = []
    for name in MANIFESTS:
        p = root / name
        if p.exists():
            check_manifest(p, errors)
    check_lockfile(root, errors)
    check_sources(root, errors)
    return errors


def self_test(root: pathlib.Path) -> int:
    print("self-test: clean tree must pass")
    clean = run_check(root)
    if clean:
        print(f"self-test FAILED: clean tree reported errors: {clean}")
        return 1
    print("self-test: clean tree passes (ok)")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="bpptx-gate-"))
    try:
        for name in MANIFESTS:
            src = root / name
            if src.exists():
                dst = tmp / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(src.read_text())
        for d in SOURCE_DIRS:
            src_dir = root / d
            if src_dir.exists():
                shutil.copytree(src_dir, tmp / d)
        print("self-test: injecting a .Git dependency (must fail)")
        pkg = tmp / "package.blood"
        pkg.write_text(pkg.read_text().replace(
            "deps: [",
            'deps: [\n        Dep { name: "evil", source: .Git { url: "https://github.com/example/evil", tag: "v1" } }',
            1,
        ))
        bad1 = run_check(tmp)
        for e in bad1:
            print(f"  rejected: {e}")
        if not bad1:
            print("self-test FAILED: .Git dependency was not rejected")
            return 1
        pkg.write_text((root / "package.blood").read_text())
        print("self-test: injecting a process spawn in source (must fail)")
        evil = tmp / "src" / "evil_spawn.blood"
        evil.write_text('namespace blood_pptx\n\npub fn boom() {\n    let p = std.sys.Process\n    let _ = p\n}\n')
        bad2 = run_check(tmp)
        for e in bad2:
            print(f"  rejected: {e}")
        if not bad2:
            print("self-test FAILED: std.sys.Process was not rejected")
            return 1
        print("self-test: gate correctly rejects both bad cases (ok)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    root = pathlib.Path(args[0]).resolve() if args else pathlib.Path(__file__).resolve().parent.parent
    if "--self-test" in argv:
        return self_test(root)
    errors = run_check(root)
    if errors:
        print("FAIL: dependency policy violations:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("OK: no non-std/non-Anomaly dependencies, no FFI/extern, no process spawn")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
