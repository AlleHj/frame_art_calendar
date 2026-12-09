# Version: 2026-12-09 - AST-kontroll av svenska docstrings, versionsstämplar, README, LICENSE och HACS
"""Automatisk kvalitetskontroll av kodkommentarer, metadata och slutdokumentation (Task 7)."""

from __future__ import annotations

import ast
import json
import pathlib

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT_DIR = REPO_ROOT / "custom_components" / "frame_art_calendar"
TESTS_DIR = REPO_ROOT / "tests"


def test_all_python_files_have_version_header_and_docstrings() -> None:
    """Verifierar att varje modul, klass och funktion har versionsstämpel och docstring."""
    py_files = sorted(COMPONENT_DIR.glob("*.py"))
    assert len(py_files) >= 11

    for py_file in py_files:
        source = py_file.read_text(encoding="utf-8")
        first_line = source.splitlines()[0] if source.splitlines() else ""
        assert first_line.startswith("# Version: 2026-"), (
            f"{py_file.name} saknar korrekt versionsstämpel på rad 1"
        )
        assert "# noqa" not in source, f"{py_file.name} innehåller otillåten # noqa"
        assert "# type: ignore" not in source, (
            f"{py_file.name} innehåller otillåten # type: ignore"
        )

        tree = ast.parse(source, filename=str(py_file))
        assert ast.get_docstring(tree), f"{py_file.name} saknar modul-docstring"

        for node in ast.walk(tree):
            if isinstance(
                node,
                (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                doc = ast.get_docstring(node)
                assert doc and len(doc.strip()) >= 8, (
                    f"{py_file.name}:{node.lineno} ({node.name}) saknar beskrivande docstring"
                )


def test_readme_license_and_hacs_json() -> None:
    """Verifierar svensk README.md med badges, komplett MIT-LICENSE och hacs.json."""
    hacs = json.loads((REPO_ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert hacs["name"] == "Väggkalender"
    assert hacs["render_readme"] is True
    assert hacs["homeassistant"] == "2026.11.0"

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "![Version](https://img.shields.io/badge/version-" in readme
    assert "![Home Assistant](https://img.shields.io/badge/home%20assistant-" in readme
    assert "# Väggkalender (`frame_art_calendar`)" in readme
    assert "frame_art_calendar.refresh" in readme
    assert "Namnsdagsbarn" in readme

    license_txt = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in license_txt
    assert "Copyright (c) 2026 AlleHj" in license_txt
    assert "Permission is hereby granted, free of charge" in license_txt
