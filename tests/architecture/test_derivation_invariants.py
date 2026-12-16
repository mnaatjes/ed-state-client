"""Automated architectural enforcement for RFC 0001/0002 derivation invariants (ADR 0001)."""

from __future__ import annotations

import ast
import json
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src" / "ed_state_client"
TOOLS_DIR = REPO_ROOT / "tools"
DATA_DERIVED_DIR = REPO_ROOT / "data" / "derived"
DOCS_DERIVED_DIR = REPO_ROOT / "docs" / "reference" / "derived"

KNOWN_TOOLS_MODULES: frozenset[str] = frozenset(
    {
        "ed_data_sync",
        "ed_schema_catalog",
        "ed_corpus_miner",
        "ed_fidelity_matrix",
        "ed_mutex_resolver",
        "ed_hydration_mapper",
        "ed_reducer_compiler",
        "tools",
    }
)

FORBIDDEN_LOCAL_KEYS: frozenset[str] = frozenset(
    {"origin_uri", "origin_path", "pulled_at_utc", "relative_path", "etag"}
)

REQUIRED_ENVELOPE_KEYS: frozenset[str] = frozenset(
    {
        "schema_version",
        "pipeline_name",
        "upstream_versions",
        "input_fingerprints",
        "source_evidence",
        "payload",
    }
)

FORBIDDEN_NON_DET_CALLS: frozenset[tuple[str, str]] = frozenset(
    {
        ("datetime", "now"),
        ("datetime", "utcnow"),
        ("time", "time"),
        ("time", "monotonic"),
        ("uuid", "uuid4"),
        ("uuid", "uuid1"),
        ("random", "random"),
        ("random", "randint"),
        ("random", "choice"),
    }
)

FORBIDDEN_SYNTH_IMPORTS: frozenset[str] = frozenset({"sqlite3", "tomllib", "httpx", "requests"})
FORBIDDEN_EXTERNAL_PULL_IMPORTS: frozenset[str] = frozenset({"httpx", "requests", "urllib"})


def _iter_python_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(p for p in root.rglob("*.py") if ".venv" not in p.parts)


def _iter_tool_package_dirs() -> list[Path]:
    if not TOOLS_DIR.exists():
        return []
    return sorted(p for p in TOOLS_DIR.iterdir() if p.is_dir() and not p.name.startswith("."))


def _iter_imported_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".", 1)[0])
    return roots


def _iter_imported_full_paths(tree: ast.AST) -> set[str]:
    paths: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                paths.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            paths.add(node.module)
    return paths


def test_inv_bnd_01_runtime_never_imports_tools() -> None:
    """INV-BND-01: src/ed_state_client/ must never import any tools/* package."""
    discovered_tools = {p.name.replace("-", "_") for p in _iter_tool_package_dirs()}
    forbidden = KNOWN_TOOLS_MODULES | discovered_tools

    violations: list[str] = []
    for py_file in _iter_python_files(SRC_DIR):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        bad = _iter_imported_roots(tree) & forbidden
        if bad:
            violations.append(f"{py_file.relative_to(REPO_ROOT)} imports {sorted(bad)}")

    assert not violations, "INV-BND-01 violated:\n" + "\n".join(violations)


def test_inv_bnd_02_no_cross_pipeline_imports() -> None:
    """INV-BND-02: Sibling tools/* packages must never import each other directly."""
    tool_dirs = _iter_tool_package_dirs()
    all_tool_pkgs = {p.name.replace("-", "_") for p in tool_dirs} | (
        KNOWN_TOOLS_MODULES - {"tools"}
    )

    violations: list[str] = []
    for tool_dir in tool_dirs:
        own_pkg = tool_dir.name.replace("-", "_")
        forbidden = all_tool_pkgs - {own_pkg}
        for py_file in _iter_python_files(tool_dir / "src"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            bad = _iter_imported_roots(tree) & forbidden
            if bad:
                violations.append(f"{py_file.relative_to(REPO_ROOT)} imports {sorted(bad)}")

    assert not violations, "INV-BND-02 violated:\n" + "\n".join(violations)


def test_inv_top_01_tools_directory_hygiene() -> None:
    """INV-TOP-01: tools/ must contain only valid UV workspace packages."""
    if not TOOLS_DIR.exists():
        return

    violations: list[str] = []
    for entry in sorted(TOOLS_DIR.iterdir()):
        if entry.name == ".gitkeep" or entry.name.startswith("."):
            continue
        if not entry.is_dir():
            violations.append(f"Loose file in tools/: {entry.name}")
            continue
        if entry.name == "lib":
            violations.append("Forbidden junk-drawer directory: tools/lib/")
            continue
        pyproject = entry / "pyproject.toml"
        if not pyproject.exists():
            violations.append(f"tools/{entry.name} missing pyproject.toml")
            continue
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        scripts = data.get("project", {}).get("scripts", {})
        if not scripts:
            violations.append(f"tools/{entry.name}/pyproject.toml missing [project.scripts] CLI")
        expected_mod = entry.name.replace("-", "_")
        if not (entry / "src" / expected_mod).is_dir():
            violations.append(f"tools/{entry.name} missing src/{expected_mod}/")

    assert not violations, "INV-TOP-01 violated:\n" + "\n".join(violations)


def test_inv_top_03_and_inv_det_03_data_derived_hygiene_and_envelope() -> None:
    """INV-TOP-03 & INV-DET-03: data/derived/ layout, canonical JSON sort, and zero local keys."""
    if not DATA_DERIVED_DIR.exists():
        return

    valid_pipelines = {p.name.replace("-", "_") for p in _iter_tool_package_dirs()}
    violations: list[str] = []

    for entry in sorted(DATA_DERIVED_DIR.iterdir()):
        if entry.name == ".gitkeep" or entry.name.startswith("."):
            continue
        if not entry.is_dir():
            violations.append(f"Stray file directly in data/derived/: {entry.name}")
            continue
        if entry.name not in valid_pipelines:
            violations.append(f"data/derived/{entry.name}/ has no matching package in tools/")
        for artifact in sorted(entry.rglob("*")):
            if artifact.is_dir() or artifact.name == ".gitkeep":
                continue
            if artifact.suffix != ".json":
                violations.append(
                    f"Non-JSON artifact in data/derived/: {artifact.relative_to(REPO_ROOT)}"
                )
                continue
            raw_text = artifact.read_text(encoding="utf-8")
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                violations.append(f"{artifact.relative_to(REPO_ROOT)} root must be JSON object")
                continue
            missing = REQUIRED_ENVELOPE_KEYS - set(parsed.keys())
            if missing:
                violations.append(
                    f"{artifact.relative_to(REPO_ROOT)} missing envelope keys: {sorted(missing)}"
                )
            canonical = json.dumps(parsed, indent=2, sort_keys=True) + "\n"
            if raw_text != canonical:
                violations.append(
                    f"{artifact.relative_to(REPO_ROOT)} is not canonically formatted (sort_keys)"
                )
            _check_forbidden_keys(parsed, artifact.relative_to(REPO_ROOT), violations)

    assert not violations, "INV-TOP-03 / INV-DET-03 violated:\n" + "\n".join(violations)


def _check_forbidden_keys(obj: object, rel_path: Path, violations: list[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_LOCAL_KEYS:
                violations.append(f"{rel_path} leaks forbidden local-only key: '{k}'")
            _check_forbidden_keys(v, rel_path, violations)
    elif isinstance(obj, list):
        for item in obj:
            _check_forbidden_keys(item, rel_path, violations)


def test_inv_det_02_and_inv_uni_03_synthesizer_purity() -> None:
    """INV-DET-02 & INV-UNI-03: Stage 4 synthesizer.py must be pure and deterministic."""
    violations: list[str] = []
    for tool_dir in _iter_tool_package_dirs():
        if tool_dir.name == "ed-data-sync":
            continue
        for synth_file in _iter_python_files(tool_dir / "src"):
            if synth_file.name != "synthesizer.py":
                continue
            tree = ast.parse(synth_file.read_text(encoding="utf-8"), filename=str(synth_file))
            rel = synth_file.relative_to(REPO_ROOT)

            bad_roots = _iter_imported_roots(tree) & FORBIDDEN_SYNTH_IMPORTS
            if bad_roots:
                violations.append(f"{rel} imports forbidden modules: {sorted(bad_roots)}")

            for imp_path in _iter_imported_full_paths(tree):
                parts = imp_path.split(".")
                if "extractors" in parts or "resolvers" in parts:
                    violations.append(
                        f"{rel} violates Stage 3/4 separation via import '{imp_path}'"
                    )

            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    owner = node.func.value
                    if isinstance(owner, ast.Name):
                        pair = (owner.id, node.func.attr)
                        if pair in FORBIDDEN_NON_DET_CALLS:
                            call_name = f"{owner.id}.{node.func.attr}()"
                            violations.append(f"{rel}:{node.lineno} non-deterministic {call_name}")

    assert not violations, "INV-DET-02 / INV-UNI-03 violated:\n" + "\n".join(violations)


def test_inv_uni_04_no_adhoc_stage_execution() -> None:
    """INV-UNI-04: Internal stage modules must never contain if __name__ == '__main__'."""
    violations: list[str] = []
    for tool_dir in _iter_tool_package_dirs():
        for py_file in _iter_python_files(tool_dir / "src"):
            if py_file.name in {"cli.py", "__main__.py"}:
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            rel = py_file.relative_to(REPO_ROOT)
            for node in ast.walk(tree):
                if isinstance(node, ast.If) and _is_main_guard(node.test):
                    violations.append(f"{rel}:{node.lineno} has forbidden __main__ guard")

    assert not violations, "INV-UNI-04 violated:\n" + "\n".join(violations)


def _is_main_guard(test_node: ast.expr) -> bool:
    if not isinstance(test_node, ast.Compare) or len(test_node.comparators) != 1:
        return False
    left = test_node.left
    right = test_node.comparators[0]
    return (
        isinstance(left, ast.Name)
        and left.id == "__name__"
        and isinstance(right, ast.Constant)
        and right.value == "__main__"
    )


def test_inv_det_05_derived_markdown_banner() -> None:
    """INV-DET-05: Every docs/reference/derived/*.md must carry the generated banner."""
    if not DOCS_DERIVED_DIR.exists():
        return
    violations: list[str] = []
    for md_file in sorted(DOCS_DERIVED_DIR.glob("*.md")):
        head = md_file.read_text(encoding="utf-8")[:400]
        if "DO NOT EDIT BY HAND" not in head:
            rel = md_file.relative_to(REPO_ROOT)
            violations.append(f"{rel} missing 'DO NOT EDIT BY HAND' generated banner")
    assert not violations, "INV-DET-05 violated:\n" + "\n".join(violations)


def test_inv_stg_05_derivation_pipelines_never_pull_externally() -> None:
    """INV-STG-05: Derivation packages must never import HTTP clients or call .backup()."""
    violations: list[str] = []
    for tool_dir in _iter_tool_package_dirs():
        if tool_dir.name == "ed-data-sync":
            continue
        for py_file in _iter_python_files(tool_dir / "src"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            rel = py_file.relative_to(REPO_ROOT)
            bad = _iter_imported_roots(tree) & FORBIDDEN_EXTERNAL_PULL_IMPORTS
            if bad:
                violations.append(f"{rel} imports forbidden external pull module(s): {sorted(bad)}")
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "backup"
                ):
                    violations.append(
                        f"{rel}:{node.lineno} calls .backup() (reserved for ed-data-sync)"
                    )

    assert not violations, "INV-STG-05 violated:\n" + "\n".join(violations)
