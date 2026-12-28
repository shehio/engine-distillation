"""One poll of infra-eks/daemons/wm-autoeval-daemon.sh against a stubbed aws."""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

DAEMON = Path(__file__).resolve().parents[2] / "infra-eks" / "daemons" / "wm-autoeval-daemon.sh"

AWS_STUB = r"""#!/bin/bash
case "$1 $2" in
    "s3 ls")
        if [ "$4" = --recursive ]; then
            for i in 0 1 2 3 4 5 6 7; do echo "d t 1 checkpoints/net-20x256/run/distilled_epoch00$i.pt"; done
        else
            [ -n "$CLAIM" ] && [[ "$3" == *.claimed-eval-* ]]
        fi ;;
    "s3 cp")  if [ "$3" = - ]; then cat >> "$CLAIMS_WRITTEN"; else echo "$CLAIM"; fi ;;
    "ec2 describe-instances") echo "$RUNNING_PER_REGION" ;;
    "ec2 run-instances")      echo launch >> "$LAUNCHES"; echo i-1 ;;
esac
"""


def _poll(tmp_path, running_per_region: str = "0", claim: str = "") -> tuple[int, str]:
    """Returns (instances launched, claim markers written)."""
    script = tmp_path / "daemon.sh"
    script.write_text(DAEMON.read_text().replace("/tmp/", f"{tmp_path}/"))
    for name, body in {"aws": AWS_STUB, "sleep": "#!/bin/bash\nkill $PPID\n"}.items():
        (tmp_path / name).write_text(body)
        (tmp_path / name).chmod(0o755)
    launches, claims = tmp_path / "launches", tmp_path / "claims"
    launches.touch()
    claims.touch()
    subprocess.run(
        ["bash", str(script)], capture_output=True, timeout=60,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "CLAIM": claim,
             "RUNNING_PER_REGION": running_per_region,
             "LAUNCHES": str(launches), "CLAIMS_WRITTEN": str(claims)},
    )
    return len(launches.read_text().splitlines()), claims.read_text()


def _claim(age_hours: float, attempt: int = 1) -> str:
    return f"claimed-by=mac at=x epoch={int(time.time() - age_hours * 3600)} attempt={attempt}"


def test_launches_stop_at_the_cap(tmp_path):
    launched, claims = _poll(tmp_path)
    assert launched == 4
    assert claims.count("attempt=1") == 4


def test_running_instances_count_towards_the_cap(tmp_path):
    # One already running in each of the two launch regions.
    assert _poll(tmp_path, running_per_region="1")[0] == 2


def test_nothing_launches_when_the_count_is_unknown(tmp_path):
    assert _poll(tmp_path, running_per_region="error")[0] == 0


def test_live_and_unreadable_claims_are_respected(tmp_path):
    assert _poll(tmp_path, claim=_claim(age_hours=1))[0] == 0
    assert _poll(tmp_path, claim="claimed-by=mac at=2026-05-26T10:50:00Z")[0] == 0


def test_abandoned_claim_is_retried_a_limited_number_of_times(tmp_path):
    launched, claims = _poll(tmp_path, claim=_claim(age_hours=7))
    assert launched == 4
    assert "attempt=2" in claims
    (tmp_path / "launches").unlink()
    assert _poll(tmp_path, claim=_claim(age_hours=7, attempt=3))[0] == 0
