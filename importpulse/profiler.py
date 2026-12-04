"""Startup import-time flame profiler, Python/Node dependency auditor & lazy-import advisor."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    ".next",
}

# Common PyPI package -> import module aliases
PYPI_TO_IMPORT = {
    "pillow": "pil",
    "pyyaml": "yaml",
    "scikit-learn": "sklearn",
    "beautifulsoup4": "bs4",
    "python-dotenv": "dotenv",
    "opencv-python": "cv2",
    "opencv-python-headless": "cv2",
    "pymupdf": "fitz",
    "python-telegram-bot": "telegram",
    "google-generativeai": "google",
    "google-genai": "google",
    "pydantic-settings": "pydantic_settings",
    "faiss-cpu": "faiss",
    "rank-bm25": "rank_bm25",
    "pytest-cov": "pytest_cov",
}

IMPORTTIME_RE = re.compile(r"^import time:\s+(\d+)\s*\|\s*(\d+)\s*\| (\s*)(\S+)\s*$")
BOOTSTRAP_PREFIXES = ("site", "_frozen_importlib", "__editable__", "encodings", "codecs", "zipimport")
REQ_NAME_RE = re.compile(r"^\s*([A-Za-z0-9_.\-]+)")
JS_IMPORT_RE = re.compile(
    r"""(?:import\s+(?:[^'"]+\s+from\s+)?|require\(\s*)['"]([^'"./][^'"]*)['"]"""
)

STDLIB_NAMES: Set[str] = set(getattr(sys, "stdlib_module_names", set())) | {
    "abc", "argparse", "ast", "asyncio", "base64", "collections", "contextlib",
    "copy", "csv", "dataclasses", "datetime", "email", "enum", "functools",
    "glob", "hashlib", "hmac", "html", "http", "importlib", "inspect", "io",
    "itertools", "json", "logging", "math", "os", "pathlib", "pickle", "platform",
    "re", "shutil", "signal", "socket", "sqlite3", "ssl", "stat", "string",
    "subprocess", "sys", "tempfile", "threading", "time", "traceback", "typing",
    "unittest", "urllib", "uuid", "warnings", "weakref", "xml", "zipfile",
}


@dataclass
class ImportNode:
    module: str
    self_ms: float
    cumulative_ms: float
    depth: int
    parent: Optional[str] = None
    is_stdlib: bool = False


@dataclass
class DependencyFinding:
    ecosystem: str  # "python" | "node"
    kind: str       # "UNUSED_DEP" | "MISSING_DEP" | "HEAVY_TOP_IMPORT"
    severity: str   # "HIGH" | "MEDIUM" | "INFO"
    package: str
    file_path: str
    line_number: Optional[int] = None
    impact_ms: float = 0.0
    message: str = ""
    recommendation: str = ""


@dataclass
class PulseReport:
    repo_root: str
    entrypoint: Optional[str]
    total_startup_ms: float
    estimated_lazy_savings_ms: float
    top_imports: List[ImportNode]
    all_imports: List[ImportNode]
    findings: List[DependencyFinding]
    python_declared: List[str]
    node_declared: List[str]
    budget_ms: Optional[float] = None
    budget_passed: bool = True

    def to_dict(self) -> Dict[str, object]:
        return {
            "repo_root": self.repo_root,
            "entrypoint": self.entrypoint,
            "total_startup_ms": self.total_startup_ms,
            "estimated_lazy_savings_ms": self.estimated_lazy_savings_ms,
            "top_imports": [asdict(n) for n in self.top_imports],
            "findings": [asdict(f) for f in self.findings],
            "python_declared": self.python_declared,
            "node_declared": self.node_declared,
            "budget_ms": self.budget_ms,
            "budget_passed": self.budget_passed,
        }


def parse_importtime_output(stderr_text: str) -> List[ImportNode]:
    """Parse post-order `python -X importtime` lines into ImportNode records with parent links."""
    nodes: List[ImportNode] = []
    pending: List[ImportNode] = []

    for raw in stderr_text.splitlines():
        m = IMPORTTIME_RE.match(raw)
        if not m:
            continue
        self_us = int(m.group(1))
        cum_us = int(m.group(2))
        depth = len(m.group(3)) // 2
        mod_name = m.group(4)
        root_pkg = mod_name.split(".", 1)[0]

        node = ImportNode(
            module=mod_name,
            self_ms=round(self_us / 1000.0, 3),
            cumulative_ms=round(cum_us / 1000.0, 3),
            depth=depth,
            parent=None,
            is_stdlib=root_pkg in STDLIB_NAMES,
        )
        # Python prints children before their parent closes; attach deeper pending nodes to this parent
        while pending and pending[-1].depth > depth:
            child = pending.pop()
            child.parent = mod_name
        pending.append(node)
        nodes.append(node)
    return nodes


def _norm_pkg(name: str) -> str:
    clean = name.strip().lower().replace("_", "-")
    return clean


def _import_aliases_for_pypi(pkg_name: str) -> Set[str]:
    norm = _norm_pkg(pkg_name)
    aliases = {norm.replace("-", "_"), norm.split("-")[0]}
    if norm in PYPI_TO_IMPORT:
        aliases.add(PYPI_TO_IMPORT[norm])
    return aliases


class ImportPulseAnalyzer:
    """Profiles real module startup latency and audits Python/Node dependencies."""

    def __init__(self, repo_root: Path, python_exe: Optional[str] = None):
        self.repo_root = Path(repo_root).resolve()
        self.python_exe = python_exe or sys.executable

    def profile_import(self, target: str) -> List[ImportNode]:
        """Measure actual import latency using `python -X importtime`."""
        target_path = Path(target)
        env = {**os.environ, "PYTHONPATH": str(self.repo_root)}
        if target_path.suffix == ".py" or (self.repo_root / target).is_file():
            script = target_path if target_path.is_absolute() else (self.repo_root / target)
            # Import via AST/module execution or runpy? Using compile-free module import if inside repo, else exec file
            rel = None
            try:
                rel = script.resolve().relative_to(self.repo_root)
            except ValueError:
                rel = None
            if rel and rel.stem != "__init__":
                mod = ".".join(rel.with_suffix("").parts)
                code = f"import {mod}"
            else:
                code = f"import runpy; runpy.run_path(r'{script}', run_name='__importpulse__')"
        else:
            code = f"import {target}"

        proc = subprocess.run(
            [self.python_exe, "-X", "importtime", "-c", code],
            cwd=self.repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=30,
            check=False,
        )
        return parse_importtime_output(proc.stderr)

    def analyze(
        self,
        entrypoint: Optional[str] = None,
        heavy_ms: float = 15.0,
        budget_ms: Optional[float] = None,
    ) -> PulseReport:
        all_nodes = self.profile_import(entrypoint) if entrypoint else []
        entry_root = Path(entrypoint).stem.split(".")[0] if entrypoint else ""
        non_boot = [n for n in all_nodes if not n.module.startswith(BOOTSTRAP_PREFIXES)]

        # Show direct children of entrypoint (or depth 0 non-bootstrap modules) as top bars
        top_nodes = sorted(
            [
                n
                for n in non_boot
                if (n.parent and n.parent.split(".")[0] == entry_root)
                or (n.depth == 0 and n.module.split(".")[0] != entry_root)
            ],
            key=lambda n: n.cumulative_ms,
            reverse=True,
        )
        if not top_nodes and non_boot:
            top_nodes = sorted(non_boot, key=lambda n: n.cumulative_ms, reverse=True)[:15]

        entry_nodes = [n for n in non_boot if n.module.split(".")[0] == entry_root and n.depth == 0]
        if entry_nodes:
            total_startup_ms = round(max(n.cumulative_ms for n in entry_nodes), 2)
        else:
            total_startup_ms = round(sum(n.cumulative_ms for n in non_boot if n.depth == 0), 2)

        findings: List[DependencyFinding] = []
        py_declared, py_findings = self._audit_python_deps()
        node_declared, node_findings = self._audit_node_deps()
        findings.extend(py_findings)
        findings.extend(node_findings)

        # Heavy top-level import suggestions across direct/top imports (excluding entrypoint root & bootstrap)
        top_level_imports = self._collect_python_top_imports()
        lazy_savings = 0.0
        seen_roots: Set[str] = set()
        for node in sorted(non_boot, key=lambda n: n.cumulative_ms, reverse=True):
            if node.cumulative_ms < heavy_ms:
                continue
            root_pkg = node.module.split(".", 1)[0]
            if root_pkg == entry_root or root_pkg in seen_roots:
                continue
            if root_pkg in STDLIB_NAMES and node.cumulative_ms < heavy_ms * 2:
                continue
            if root_pkg not in top_level_imports:
                continue
            seen_roots.add(root_pkg)
            loc_file, loc_line = top_level_imports[root_pkg]
            lazy_savings += max(0.0, node.cumulative_ms * 0.85)
            findings.append(
                DependencyFinding(
                    ecosystem="python",
                    kind="HEAVY_TOP_IMPORT",
                    severity="HIGH" if node.cumulative_ms >= heavy_ms * 2 else "MEDIUM",
                    package=node.module,
                    file_path=loc_file,
                    line_number=loc_line,
                    impact_ms=node.cumulative_ms,
                    message=f"Top-level import '{node.module}' adds {node.cumulative_ms:.1f} ms to startup.",
                    recommendation=f"Defer `{node.module}` into the function/command that needs it (saves ~{node.cumulative_ms * 0.85:.1f} ms).",
                )
            )

        budget_passed = True if budget_ms is None else total_startup_ms <= budget_ms

        return PulseReport(
            repo_root=self.repo_root.as_posix(),
            entrypoint=entrypoint,
            total_startup_ms=total_startup_ms,
            estimated_lazy_savings_ms=round(lazy_savings, 2),
            top_imports=top_nodes[:15],
            all_imports=all_nodes,
            findings=findings,
            python_declared=sorted(py_declared),
            node_declared=sorted(node_declared),
            budget_ms=budget_ms,
            budget_passed=budget_passed,
        )

    def _walk_files(self) -> List[Path]:
        found: List[Path] = []
        for root, dirs, files in os.walk(self.repo_root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for fn in files:
                found.append(Path(root) / fn)
        return found

    def _collect_python_top_imports(self) -> Dict[str, Tuple[str, int]]:
        """Map top-level imported root module name -> first (rel_path, lineno)."""
        mapping: Dict[str, Tuple[str, int]] = {}
        for fpath in self._walk_files():
            if fpath.suffix != ".py":
                continue
            rel = fpath.relative_to(self.repo_root).as_posix()
            try:
                tree = ast.parse(fpath.read_text(encoding="utf-8", errors="ignore"))
            except (OSError, SyntaxError):
                continue
            for node in tree.body:
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".", 1)[0]
                        mapping.setdefault(root, (rel, node.lineno))
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    root = node.module.split(".", 1)[0]
                    mapping.setdefault(root, (rel, node.lineno))
        return mapping

    def _audit_python_deps(self) -> Tuple[Set[str], List[DependencyFinding]]:
        declared: Dict[str, Tuple[str, int]] = {}
        files = self._walk_files()

        # 1. Read requirements*.txt
        for fpath in files:
            if re.match(r"^requirements.*\.txt$", fpath.name.lower()):
                rel = fpath.relative_to(self.repo_root).as_posix()
                for idx, line in enumerate(fpath.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
                    s = line.strip()
                    if not s or s.startswith(("#", "-r", "--")):
                        continue
                    m = REQ_NAME_RE.match(s)
                    if m:
                        declared.setdefault(_norm_pkg(m.group(1)), (rel, idx))

        # 2. Read pyproject.toml `[project] dependencies`
        pyproj = self.repo_root / "pyproject.toml"
        if pyproj.exists():
            txt = pyproj.read_text(encoding="utf-8", errors="ignore")
            m_deps = re.search(r"dependencies\s*=\s*\[(.*?)\]", txt, flags=re.DOTALL)
            if m_deps:
                for item in re.findall(r"""['"]([^'"]+)['"]""", m_deps.group(1)):
                    m_name = REQ_NAME_RE.match(item)
                    if m_name:
                        declared.setdefault(_norm_pkg(m_name.group(1)), ("pyproject.toml", 1))

        if not declared:
            return set(), []

        # Collect all imported Python modules across source & tests + local package stems
        local_modules: Set[str] = set()
        imported_roots: Set[str] = set()
        for fpath in files:
            if fpath.suffix == ".py":
                rel = fpath.relative_to(self.repo_root)
                local_modules.add(fpath.stem.lower())
                if len(rel.parts) > 1:
                    local_modules.add(rel.parts[0].lower())
                try:
                    tree = ast.parse(fpath.read_text(encoding="utf-8", errors="ignore"))
                except (OSError, SyntaxError):
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            imported_roots.add(alias.name.split(".", 1)[0].lower())
                    elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                        imported_roots.add(node.module.split(".", 1)[0].lower())

        findings: List[DependencyFinding] = []
        for pkg, (manifest, lineno) in sorted(declared.items()):
            # Runtime CLI tools like uvicorn/pytest may be invoked via CLI rather than imported
            if pkg in {"uvicorn", "gunicorn", "pytest", "setuptools", "wheel"}:
                continue
            aliases = _import_aliases_for_pypi(pkg)
            if not (aliases & imported_roots):
                findings.append(
                    DependencyFinding(
                        ecosystem="python",
                        kind="UNUSED_DEP",
                        severity="MEDIUM",
                        package=pkg,
                        file_path=manifest,
                        line_number=lineno,
                        message=f"Declared Python dependency '{pkg}' in {manifest} is never imported in source or tests.",
                        recommendation=f"Remove '{pkg}' from {manifest} to shrink install & container size.",
                    )
                )

        return set(declared.keys()), findings

    def _audit_node_deps(self) -> Tuple[Set[str], List[DependencyFinding]]:
        pkg_json = self.repo_root / "package.json"
        if not pkg_json.exists():
            return set(), []

        try:
            raw = json.loads(pkg_json.read_text(encoding="utf-8", errors="ignore"))
        except json.JSONDecodeError:
            return set(), []

        deps = set((raw.get("dependencies") or {}).keys())
        if not deps:
            return set(), []

        imported: Set[str] = set()
        for fpath in self._walk_files():
            if fpath.suffix.lower() not in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
                continue
            txt = fpath.read_text(encoding="utf-8", errors="ignore")
            for mod in JS_IMPORT_RE.findall(txt):
                if mod.startswith("@"):
                    parts = mod.split("/")
                    imported.add("/".join(parts[:2]))
                else:
                    imported.add(mod.split("/", 1)[0])

        findings: List[DependencyFinding] = []
        for pkg in sorted(deps):
            if pkg not in imported:
                findings.append(
                    DependencyFinding(
                        ecosystem="node",
                        kind="UNUSED_DEP",
                        severity="MEDIUM",
                        package=pkg,
                        file_path="package.json",
                        message=f"Declared Node dependency '{pkg}' in package.json has no matching import/require.",
                        recommendation=f"Prune '{pkg}' from package.json if not injected purely at runtime.",
                    )
                )
        return deps, findings
