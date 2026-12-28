"""Runs infra-eks/entrypoint.sh gen and merge end to end, without the cloud.

`aws` is a stub that keeps "S3" in a local directory, and `uv` is a stub that
writes chunks instead of running Stockfish. merge_chunks.py runs for real.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
RUN = "d15-test"

AWS_STUB = """#!{python}
import fnmatch, os, shutil, sys
from pathlib import Path

S3 = Path(os.environ["FAKE_S3"])
local = lambda p: S3 / p[len("s3://"):] if p.startswith("s3://") else Path(p)
args = sys.argv[2:]
paths = [a for i, a in enumerate(args[1:], 1)
         if not a.startswith("--") and not args[i - 1].startswith(("--exclude", "--include"))]
rules = [(args[i], args[i + 1]) for i in range(len(args)) if args[i] in ("--exclude", "--include")]
root = local(paths[0])
if args[0] == "ls":
    sys.exit(0 if root.exists() else 1)
if args[0] == "rm":
    shutil.rmtree(root, ignore_errors=True)
if args[0] == "sync":
    for f in [p for p in root.rglob("*") if p.is_file()]:
        rel = str(f.relative_to(root))
        keep = True
        for flag, pattern in rules:
            if fnmatch.fnmatch(rel, pattern):
                keep = flag == "--include"
        if keep:
            dst = local(paths[1]) / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dst)
"""

UV_STUB = """#!{python}
import os, sys
from pathlib import Path
import numpy as np

args = sys.argv[1:]
if any(a.endswith("merge_chunks.py") for a in args):
    script = next(i for i, a in enumerate(args) if a.endswith("merge_chunks.py"))
    os.execv(sys.executable, [sys.executable, *args[script:]])
if "--finalize-only" not in args:
    pod = int(os.environ["JOB_COMPLETION_INDEX"])
    chunks = Path(args[args.index("--library-root") + 1]) / "sf-15.1/d15/g1/chunks"
    chunks.mkdir(parents=True, exist_ok=True)
    np.savez(chunks / "worker_00_chunk_0000.npz",
             states=np.zeros((2, 1)), moves=np.array([pod, pod]),
             multipv_indices=np.zeros((2, 8)), multipv_logprobs=np.zeros((2, 8)),
             zs=np.zeros(2))
    (chunks / "worker_00.pgn").write_text('[Event "x"]\\n')
"""


@pytest.fixture
def entrypoint(tmp_path):
    """Returns run(mode, pod); each run gets a clean container filesystem."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in {"aws": AWS_STUB, "uv": UV_STUB, "nproc": "#!/bin/sh\necho 4\n"}.items():
        (bin_dir / name).write_text(body.replace("{python}", sys.executable))
        (bin_dir / name).chmod(0o755)

    def run(mode: str, pod: int = 0) -> None:
        scratch = tmp_path / f"{mode}-{pod}"
        scratch.mkdir()
        script = scratch / "entrypoint.sh"
        script.write_text(
            (REPO_ROOT / "infra-eks" / "entrypoint.sh").read_text()
            .replace("/tmp/", f"{scratch}/").replace("/work/", f"{REPO_ROOT}/")
        )
        subprocess.run(
            ["bash", str(script), mode], check=True,
            env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
                 "FAKE_S3": str(tmp_path / "s3"), "S3_BUCKET": "bucket",
                 "S3_PREFIX": RUN, "JOB_COMPLETION_INDEX": str(pod),
                 "PARTIAL_SYNC_INTERVAL": "1"},
        )

    run.s3 = tmp_path / "s3" / "bucket" / RUN
    return run


def _merged_moves(entrypoint) -> list[int]:
    with np.load(entrypoint.s3 / "merged" / "data.npz") as d:
        return d["moves"].tolist()


def test_merge_after_every_gen_pod_succeeded(entrypoint):
    entrypoint("gen", 0)
    entrypoint("gen", 1)
    assert not list((entrypoint.s3 / "shards_partial").glob("*"))
    entrypoint("merge")
    assert _merged_moves(entrypoint) == [0, 0, 1, 1]


def test_merge_takes_unfinished_pods_and_counts_no_chunk_twice(entrypoint):
    entrypoint("gen", 0)
    entrypoint("gen", 1)
    # Pod 0 also left its partial copy behind; pod 1 never uploaded a final one.
    partial = entrypoint.s3 / "shards_partial"
    partial.mkdir(exist_ok=True)
    subprocess.run(["cp", "-R", entrypoint.s3 / "shards" / "pod-0", partial], check=True)
    (entrypoint.s3 / "shards" / "pod-1").rename(partial / "pod-1")
    entrypoint("merge")
    assert _merged_moves(entrypoint) == [0, 0, 1, 1]
