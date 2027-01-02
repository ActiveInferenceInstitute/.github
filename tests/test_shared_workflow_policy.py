"""Guard all shared workflows, including ones added after this test."""

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
FILES = sorted(p for p in WORKFLOWS.iterdir() if p.suffix in {".yaml", ".yml"})


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_shared_workflow_contract(path: Path) -> None:
    # Keep 'on' a string even under PyYAML's YAML 1.1 rules.
    workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    if path.name == "self-ci.yml":
        assert set(workflow["on"]) == {"pull_request", "push"}
        assert workflow["on"]["push"]["branches"] == ["main"]
    else:
        assert set(workflow["on"]) == {"workflow_call"}
    assert workflow["permissions"]
    assert "cancel-in-progress" in workflow["concurrency"]
    for name, job in workflow["jobs"].items():
        if "uses" in job:
            assert "timeout-minutes" not in job, name
            continue
        assert job.get("timeout-minutes"), name
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step.get("with", {}).get("persist-credentials") == "false", name
