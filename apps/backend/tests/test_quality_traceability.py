import json
import os
from pathlib import Path
import subprocess


def test_AC_QUAL_10_gate_reports_open_debt_without_a_named_test(tmp_path):
    launcher = (Path(__file__).resolve().parents[3] /
                ".specify/extensions/specassay-check/scripts/check-traceability.sh")
    acceptance_id = "AC-QUAL-10"
    (tmp_path / "registry.md").write_text(f"- {acceptance_id} — Track missing proof. **Authorship**: design\n")
    (tmp_path / "spec.md").write_text(f"{acceptance_id}: Track missing proof.\n")
    tasks = tmp_path / "tasks.md"
    tasks.write_text(f"- [ ] T001 Add a test. **Carries**: {acceptance_id}\n")
    config = tmp_path / "config.yml"
    config.write_text(
        'registry: "registry.md"\nspecs: "spec.md"\ntasks: "tasks.md"\n'
        'manifest_path: "trace-manifest.json"\ntest_globs:\n  - "tests/**"\n'
    )
    environment = os.environ | {
        "SPECASSAY_PROJECT_ROOT": str(tmp_path),
        "SPECASSAY_CONFIG": str(config),
    }

    def run_gate():
        run = subprocess.run(["bash", str(launcher)], cwd=tmp_path, env=environment,
                             capture_output=True, text=True, timeout=30)
        manifest = json.loads((tmp_path / "trace-manifest.json").read_text())
        return run, manifest

    run, manifest = run_gate()
    assert run.returncode == 0, run.stdout + run.stderr
    row, = manifest["rows"]
    assert row["id"] == acceptance_id and row["status"] == "tracked-debt"
    assert row["proofs"] == []
    assert Path(row["carryingTasks"][0]["path"]) == Path("tasks.md")

    tasks.write_text(f"- [x] T001 Add a test. **Carries**: {acceptance_id}\n")
    run, manifest = run_gate()
    assert run.returncode != 0
    assert not manifest["gate"]["ok"]
    assert manifest["rows"][0]["status"] == "GAP"
