#!/usr/bin/env python3
"""Byte-identity + determinism checks for the arena edit path (harness only).

Usage: python3 bench/verify_checks.py <deck.pptx> <find> <replace>
Runs `bppt replace-text --slide 1` twice on <deck>, then asserts:
  * every ZIP entry except ppt/slides/slide1.xml is SHA-256-identical
    (decompressed bytes) to the input deck,
  * slide1.xml did change,
  * the two runs produce byte-identical output files (determinism).
"""
import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BPPT = os.path.join(ROOT, "bin", "bppt")
EDITED = "ppt/slides/slide1.xml"


def entry_shas(path):
    out = {}
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None, "corrupt zip: %s" % path
        for info in z.infolist():
            h = hashlib.sha256()
            with z.open(info.filename) as f:
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    h.update(chunk)
            out[info.filename] = h.hexdigest()
    return out


def main():
    deck, find, repl = sys.argv[1], sys.argv[2], sys.argv[3]
    outs = []
    with tempfile.TemporaryDirectory() as td:
        for i in (1, 2):
            out = os.path.join(td, "out%d.pptx" % i)
            subprocess.run([BPPT, "replace-text", deck, "--find", find, "--replace", repl,
                            "--slide", "1", "--out", out], check=True, capture_output=True)
            outs.append(out)
        with open(outs[0], "rb") as a, open(outs[1], "rb") as b:
            assert a.read() == b.read(), "non-deterministic output"
        print("determinism: two runs byte-identical (%d bytes)" % os.path.getsize(outs[0]))
        before, after = entry_shas(deck), entry_shas(outs[0])
        assert set(before) == set(after), "entry set changed"
        changed = []
        for name in sorted(before):
            if before[name] != after[name]:
                changed.append(name)
                assert name == EDITED, "unexpected changed entry: %s" % name
        assert changed == [EDITED], "expected exactly %s to change, got %r" % (EDITED, changed)
        print("byte-identity: %d/%d entries SHA-256-identical; changed: %s"
              % (len(before) - 1, len(before), EDITED))
    print("OK")


if __name__ == "__main__":
    main()
