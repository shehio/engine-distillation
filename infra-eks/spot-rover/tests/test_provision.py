"""Provisioning tests with every eksctl/aws/kubectl call faked."""
from __future__ import annotations

import sys
from pathlib import Path

from spot_rover import provision
from spot_rover.capacity import CapacityProbe

ROVER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROVER / "scripts"))

import rove  # noqa: E402


def _fake_run(monkeypatch, kubectl_rc: int) -> list[list[str]]:
    calls: list[list[str]] = []

    def run(cmd, log, dry_run):
        calls.append(cmd)
        return kubectl_rc if cmd[0] == "kubectl" else 0

    monkeypatch.setattr(provision, "_run", run)
    return calls


def test_kubectl_uses_the_context_we_created(monkeypatch, tmp_path):
    calls = _fake_run(monkeypatch, kubectl_rc=0)
    provision.apply("", "", "wm-x-use1", "us-east-1", dry_run=False, work_dir=tmp_path)
    kubeconfig = next(c for c in calls if c[0] == "aws")
    kubectl = next(c for c in calls if c[0] == "kubectl")
    assert (kubeconfig[kubeconfig.index("--alias") + 1]
            == kubectl[kubectl.index("--context") + 1] == "wm-x-use1")


def test_cluster_is_recorded_when_the_job_fails_to_apply(monkeypatch, tmp_path, capsys):
    _fake_run(monkeypatch, kubectl_rc=1)
    monkeypatch.setattr(rove, "probe", lambda **_: [CapacityProbe(
        region="us-east-1", az="us-east-1a", instance_type="c7a.8xlarge",
        spot_price=0.30, on_demand_price=1.50, price_stddev_7d=0.01,
        interrupt_band="<5%", vcpus=32, tier=1,
    )])
    recorded = []
    monkeypatch.setattr(rove, "upsert", lambda d, **_: recorded.append(d) or "s3://state")
    monkeypatch.setattr(sys, "argv", [
        "rove.py", "--execute", "--out-dir", str(tmp_path),
        "--config", str(ROVER / "configs" / "chess-d15-250k.yaml")])
    assert rove.main() == 1
    assert [d.region for d in recorded] == ["us-east-1"]
    assert "not applied" in recorded[0].notes
    assert "eksctl delete cluster --name" in capsys.readouterr().out
