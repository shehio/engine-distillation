"""Runs infra-eks/run.sh with every cloud command replaced by a logging stub."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

INFRA = Path(__file__).resolve().parents[2] / "infra-eks"

STUB = r"""#!/bin/bash
name=$(basename "$0")
echo "$name $*" >> "$CALLS"
case "$name $*" in
    "aws sts"*)                             echo 111122223333 ;;
    "aws iam get-policy"*)                  exit 1 ;;
    "aws iam list-attached-role-policies"*) echo "$ATTACHED_POLICY" ;;
    "eksctl get nodegroup"*)                echo '[{"Name": "workers", "DesiredCapacity": 8}]' ;;
    "kubectl get serviceaccount"*)          echo "arn:aws:iam::111122223333:role/runner" ;;
    "kubectl get job wm-chess-gen"*)        echo "$GEN_CONDITION" ;;
    "kubectl get job"*)                     echo Complete ;;
    "kubectl apply"*)                       cat >> "$APPLIED" ;;
esac
"""


@pytest.fixture
def run_sh(tmp_path):
    shutil.copytree(INFRA / "k8s", tmp_path / "repo" / "infra-eks" / "k8s")
    script = tmp_path / "repo" / "infra-eks" / "run.sh"
    script.write_text((INFRA / "run.sh").read_text().replace("/tmp/", f"{tmp_path}/"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("aws", "docker", "eksctl", "kubectl", "sleep", "uv"):
        (bin_dir / name).write_text(STUB)
        (bin_dir / name).chmod(0o755)

    def run(**env):
        calls, applied = tmp_path / "calls", tmp_path / "applied"
        defaults = {"BUCKET": "b", "GEN_CONDITION": "Complete",
                    "ATTACHED_POLICY": "arn:aws:iam::111122223333:policy/wm-chess-s3-rw-b"}
        proc = subprocess.run(
            ["bash", str(script)], capture_output=True, text=True, timeout=60,
            env={**os.environ, **defaults, **env, "CALLS": str(calls), "APPLIED": str(applied),
                 "PATH": f"{bin_dir}:{os.environ['PATH']}"},
        )
        return proc.returncode, calls.read_text(), applied.read_text()

    return run


def test_config_reaches_the_job_manifests(run_sh):
    rc, _, applied = run_sh(DEPTH="10", MULTIPV="4", T="0.5", GAMES_PER_POD="7",
                            BASE_SEED="99", N_PODS="3")
    assert rc == 0
    assert "PLACEHOLDER_" not in applied
    assert "parallelism: 3\n  completions: 3\n" in applied
    for name, value in {"DEPTH": "10", "MULTIPV": "4", "T_PAWNS": "0.5", "N_PODS": "3",
                        "GAMES_PER_POD": "7", "BASE_SEED": "99"}.items():
        assert f'name: {name}\n              value: "{value}"' in applied


def test_failed_gen_job_tears_down_when_asked(run_sh):
    rc, calls, _ = run_sh(GEN_CONDITION="Failed", TEARDOWN_AFTER="1")
    assert rc == 1
    assert calls.count("eksctl delete cluster") == 1


def test_no_teardown_unless_asked(run_sh):
    assert "eksctl delete" not in run_sh()[1]
    assert "eksctl delete" not in run_sh(GEN_CONDITION="Failed")[1]


def test_policy_follows_the_bucket(run_sh):
    _, calls, _ = run_sh()
    assert "--policy-name wm-chess-s3-rw-b " in calls
    assert "eksctl update iamserviceaccount" not in calls
    # The cluster last ran with another bucket whose name starts the same way.
    _, calls, _ = run_sh(ATTACHED_POLICY="arn:aws:iam::111122223333:policy/wm-chess-s3-rw-b-eu")
    assert "eksctl update iamserviceaccount" in calls
