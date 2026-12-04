# ImportPulse

> **Startup Latency Flame-Profiler & Unused Dependency Auditor for Python & Node**  
> *Measure real `importtime` bottlenecks, prune dead dependencies in `requirements.txt` / `pyproject.toml` / `package.json`, and enforce startup budgets in CI.*

<div align="center">
  <img src="assets/demo.gif" width="100%" alt="ImportPulse Live Demo"/>
</div>

---

## Why ImportPulse?

CLIs, FastAPI backends, and serverless handlers get slower over time from silent dependency creep:
- **Hidden Top-Level Import Latency:** A single eager `import pandas` or heavy SDK at module import time adds hundreds of milliseconds to every CLI command or cold start.
- **Unused Dependencies in Manifests:** Old libraries linger in `requirements.txt`, `pyproject.toml`, and `package.json` long after code refactors, inflating Docker images and CI installs.
- **No CI Latency Gate:** Performance regressions ship silently without a `--budget-ms` threshold check.

**ImportPulse** runs pure Python 3.9+ standard library (`0` runtime dependencies) using `python -X importtime` + AST analysis across Python and JS/TS codebases.

---

## Key Capabilities

- **Real Startup Profiler (`--entry`):** Captures `python -X importtime` microsecond timings, builds parent-child import trees, and estimates lazy-import savings.
- **Multi-Ecosystem Unused Dependency Auditor:** Cross-checks `requirements*.txt` / `pyproject.toml` (mapping PyPI aliases like `pillow -> PIL`, `pyyaml -> yaml`, `scikit-learn -> sklearn`) and `package.json` against actual AST/source imports.
- **Lazy-Import Refactor Suggestions (`--heavy-ms`):** Pinpoints exact `file:line` top-level imports exceeding your latency threshold.
- **CI Budget Gate & Interactive HTML Flame Report (`--budget-ms`, `--html`, `--json`):** Generates self-contained flame bars + filterable audit cards and exits non-zero when startup exceeds budget.

---

## Installation & Quickstart

```bash
git clone https://github.com/Rishabhraj06/ImportPulse.git
cd ImportPulse
pip install -e .
```

### Usage

```bash
# Profile a module entrypoint & audit Python/Node dependencies
importpulse scan . --entry myservice.api

# Generate interactive HTML flame report & enforce 120ms startup budget
importpulse scan . --entry mycli.py --heavy-ms 20 --budget-ms 120 --html importpulse-report.html

# Machine-readable JSON report
importpulse scan . --entry mypkg --json
```

---

## Verification

```bash
python -m pytest tests -v
# 3 passed
```

---

## Author & License

- **Author:** Rishabh Raj ([@Rishabhraj06](https://github.com/Rishabhraj06))
- **License:** MIT
