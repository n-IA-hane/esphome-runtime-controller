"""Verify the host CI pin for the supported ESPHome release."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_host_matrix_uses_the_pinned_esphome_2026_12_source():
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    job = workflow["jobs"]["contract"]
    matrix = job["strategy"]["matrix"]["include"]
    assert matrix == [{
        "esphome": "2026.12.0",
        "requirement": "esphome @ git+https://github.com/esphome/esphome.git@96ac1ea5ace2297abaa705608b70e30861b324ae",
    }]
    install = next(step for step in job["steps"] if step.get("name") == "Install test dependencies")
    assert '"${{ matrix.requirement }}"' in install["run"]
    assert all("esphome compile" not in step.get("run", "") for step in job["steps"])
