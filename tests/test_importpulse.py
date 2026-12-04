"""End-to-end tests for ImportPulse profiler, dependency auditor & HTML/CLI."""

import json
from pathlib import Path

from importpulse.cli import main as cli_main
from importpulse.profiler import ImportPulseAnalyzer, parse_importtime_output


def test_parse_importtime_tree_builds_parents_and_ms():
    sample_stderr = (
        "import time: self [us] | cumulative | imported package\n"
        "import time:       250 |        250 |   _frozen_importlib_external\n"
        "import time:     33000 |      33000 |   heavy_pkg.submod\n"
        "import time:     12000 |      45000 | heavy_pkg\n"
    )
    nodes = parse_importtime_output(sample_stderr)
    assert len(nodes) == 3
    parent_node = next(n for n in nodes if n.module == "heavy_pkg")
    child_node = next(n for n in nodes if n.module == "heavy_pkg.submod")
    assert parent_node.cumulative_ms == 45.0
    assert parent_node.depth == 0
    assert child_node.parent == "heavy_pkg"
    assert child_node.depth == 1


def test_audits_unused_python_and_node_dependencies(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("requests>=2.31\npillow>=10.0\npyyaml>=6.0\n", encoding="utf-8")
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "web", "dependencies": {"zod": "^3.0.0", "lodash": "^4.17.21"}}),
        encoding="utf-8",
    )
    (tmp_path / "app.py").write_text("import requests\nfrom PIL import Image\n", encoding="utf-8")
    (tmp_path / "index.ts").write_text("import { z } from 'zod';\n", encoding="utf-8")

    report = ImportPulseAnalyzer(tmp_path).analyze()
    unused_pkgs = {f.package for f in report.findings if f.kind == "UNUSED_DEP"}
    assert "pyyaml" in unused_pkgs
    assert "lodash" in unused_pkgs
    assert "requests" not in unused_pkgs
    assert "pillow" not in unused_pkgs  # mapped via PIL alias!
    assert "zod" not in unused_pkgs


def test_real_importtime_profiling_heavy_module_and_budget_gate(tmp_path: Path, monkeypatch, capsys):
    (tmp_path / "slow_dep.py").write_text("import time\ntime.sleep(0.06)\nVALUE = 42\n", encoding="utf-8")
    (tmp_path / "service.py").write_text("import slow_dep\n\ndef run():\n    return slow_dep.VALUE\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("# clean\n", encoding="utf-8")

    html_out = tmp_path / "pulse.html"
    monkeypatch.setattr(
        "sys.argv",
        [
            "importpulse",
            "scan",
            str(tmp_path),
            "--entry",
            "service.py",
            "--heavy-ms",
            "20",
            "--budget-ms",
            "10",
            "--html",
            str(html_out),
            "--json",
        ],
    )
    rc = cli_main()
    data = json.loads(capsys.readouterr().out)

    assert rc == 1  # Exceeds 10ms budget because slow_dep slept 60ms at import!
    assert data["budget_passed"] is False
    assert data["total_startup_ms"] >= 40.0
    assert any(f["kind"] == "HEAVY_TOP_IMPORT" and f["package"] == "slow_dep" for f in data["findings"])
    assert html_out.exists() and "<svg" in html_out.read_text(encoding="utf-8")
