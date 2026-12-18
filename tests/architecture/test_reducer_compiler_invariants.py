"""Repository-wide architectural invariants for Layer 3 ed-reducer-compiler (ADR 0008)."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RULES_DIR = REPO_ROOT / "tools" / "ed-reducer-compiler" / "rules" / "reducers"
GEN_REDUCERS_DIR = REPO_ROOT / "src" / "ed_state_client" / "_generated" / "reducers"


def test_inv_red_05_yaml_registry_hygiene() -> None:
    """INV-RED-05: rules/reducers/ may contain only valid *.yaml reducer specs."""
    assert RULES_DIR.is_dir(), f"Missing YAML registry directory: {RULES_DIR}"
    yaml_files = []
    violations: list[str] = []
    for entry in sorted(RULES_DIR.iterdir()):
        if entry.name.startswith("."):
            continue
        if not entry.is_file() or entry.suffix != ".yaml":
            violations.append(f"Unexpected non-YAML entry in rules/reducers/: {entry.name}")
            continue
        yaml_files.append(entry)
    assert yaml_files, "rules/reducers/ must contain at least one *.yaml reducer spec"
    assert not violations, "INV-RED-05 violated:\n" + "\n".join(violations)


def test_inv_red_02_and_06_generated_reducers_banners_and_no_orphans() -> None:
    """INV-RED-02 & INV-RED-06: Every generated reducer has a banner and matching YAML spec."""
    assert GEN_REDUCERS_DIR.is_dir(), f"Missing generated reducers directory: {GEN_REDUCERS_DIR}"

    expected_stems = {p.stem for p in RULES_DIR.glob("*.yaml")}
    violations: list[str] = []

    for py_file in sorted(GEN_REDUCERS_DIR.glob("*.py")):
        head = py_file.read_text(encoding="utf-8")[:200]
        if "DO NOT EDIT BY HAND" not in head:
            rel = py_file.relative_to(REPO_ROOT).as_posix()
            violations.append(f"{rel} missing 'DO NOT EDIT BY HAND' banner")

        if py_file.name != "__init__.py" and py_file.stem not in expected_stems:
            rel = py_file.relative_to(REPO_ROOT).as_posix()
            violations.append(f"Orphan generated reducer without YAML spec: {rel}")

        # Verify valid Python AST and zero tools/* imports (INV-RED-03)
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                root_mod = node.module.split(".", 1)[0]
                if root_mod in {"ed_reducer_compiler", "tools", "yaml"}:
                    rel = py_file.relative_to(REPO_ROOT).as_posix()
                    violations.append(f"{rel} illegally imports '{node.module}'")

    assert not violations, "INV-RED-02 / INV-RED-03 / INV-RED-06 violated:\n" + "\n".join(
        violations
    )


def test_inv_comp_01_no_hand_authored_reducers_in_core_domain() -> None:
    """INV-COMP-01: core/domain/ must not define hand-authored reduce_* functions."""
    domain_dir = REPO_ROOT / "src" / "ed_state_client" / "core" / "domain"
    violations: list[str] = []
    for py_file in sorted(domain_dir.glob("*.py")):
        if py_file.name == "game_state.py":
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("reduce_"):
                rel = py_file.relative_to(REPO_ROOT).as_posix()
                violations.append(f"{rel}:{node.lineno} defines {node.name}()")
    assert not violations, "INV-COMP-01 violated:\n" + "\n".join(violations)


def test_inv_comp_04_every_generated_reducer_is_wired() -> None:
    """INV-COMP-04: Every YAML reducer is wired into GameState and StateClient.slices."""
    import dataclasses

    import yaml

    from ed_state_client import GameState, create_state_client

    gs_fields = {f.name for f in dataclasses.fields(GameState)}
    client_slices = set(create_state_client().slices.keys())
    violations: list[str] = []

    for yaml_path in sorted(RULES_DIR.glob("*.yaml")):
        spec = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        mod_name = spec.get("module_name")
        slice_name = spec.get("slice_name")
        if mod_name not in gs_fields:
            violations.append(f"{yaml_path.name}: module_name={mod_name!r} missing from GameState")
        if slice_name not in client_slices:
            violations.append(
                f"{yaml_path.name}: slice_name={slice_name!r} missing from StateClient.slices"
            )

    assert not violations, "INV-COMP-04 violated:\n" + "\n".join(violations)


def test_inv_comp_05_exploration_slice_advances_game_state() -> None:
    """INV-COMP-05: FSSDiscoveryScan must mutate GameState.exploration and advance sequence."""
    from ed_models.core.domain.events.exploration.fss_discovery_scan import FSSDiscoveryScan

    from ed_state_client import create_state_client

    client = create_state_client()
    initial_seq = client.state.sequence
    ev = FSSDiscoveryScan(
        timestamp="2026-12-18T04:47:40Z",
        event="FSSDiscoveryScan",
        Progress=0.25,
        BodyCount=20,
        NonBodyCount=0,
        SystemName="Wregoe VP-O b22-0",
        SystemAddress=123456,
    )
    client.apply(ev)
    assert client.state.sequence == initial_seq + 1
    assert client.exploration.body_count == 20
    assert client.exploration.non_body_count == 0
    assert client.exploration.progress == 0.25
