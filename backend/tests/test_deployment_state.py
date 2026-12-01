import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.deployment_state import (  # noqa: E402
    DeploymentError,
    DeploymentState,
    needs_update,
    read_state,
    write_state,
)


def test_deployment_state_round_trip(tmp_path):
    path = tmp_path / "data" / "deployment-state.json"
    state = DeploymentState(
        deployed_commit="69efee6",
        deployed_image_id="sha256:old",
        target_commit="abc1234",
        candidate_image_id="sha256:new",
        backup_id="20261201T120000Z-1234abcd",
        phase="verifying",
    )

    write_state(path, state)
    loaded = read_state(path)

    assert loaded is not None
    assert loaded.phase == "verifying"
    assert loaded.backup_id == "20261201T120000Z-1234abcd"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1


def test_needs_update_detects_failed_phase_and_commit_mismatch():
    healthy = DeploymentState("abc", "sha256:1", phase="healthy")
    assert not needs_update(healthy, "abc", "sha256:1")
    assert needs_update(healthy, "def", "sha256:1")
    assert needs_update(DeploymentState("abc", "sha256:1", phase="failed"), "abc", "sha256:1")
    assert needs_update(None, "abc", "sha256:1")


def test_read_state_rejects_unknown_fields_and_schema(tmp_path):
    path = tmp_path / "deployment-state.json"
    path.write_text(json.dumps({"schema_version": 999}), encoding="utf-8")

    with pytest.raises(DeploymentError):
        read_state(path)
