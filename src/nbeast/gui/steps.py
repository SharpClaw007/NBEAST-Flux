"""Guided steps: their keys and labels, and the state of each derived from a snapshot
of the window. Pure — no Qt widgets — so the rules are tested without a window."""

from __future__ import annotations

from dataclasses import dataclass

STEPS: tuple[tuple[str, str], ...] = (
    ("template", "Template"),
    ("materials", "Materials"),
    ("geometry", "Geometry"),
    ("settings", "Run settings"),
    ("run", "Run"),
    ("results", "Results"),
    ("analyze", "Analyze"),
)

_KEYS = tuple(key for key, _ in STEPS)
_LABELS = dict(STEPS)


@dataclass(frozen=True)
class Snapshot:
    """What the step states depend on, read off the window."""

    is_cad: bool
    cad_imported: bool
    missing_materials: tuple[str, ...]   # labels of selected materials without data
    build_error: str | None
    freshness: str                       # a MainWindow._FRESHNESS key
    has_result: bool


@dataclass(frozen=True)
class StepState:
    key: str
    label: str
    status: str    # "done" | "attention" | "todo" | "unavailable"
    reason: str    # tooltip sentence; empty when there is nothing to say


def _materials(s: Snapshot) -> tuple[str, str]:
    if s.is_cad:
        if s.cad_imported:
            return "done", ""
        return "attention", "Import a CAD file to assign materials."
    if s.missing_materials:
        return "attention", "Needs cross-section data: " + ", ".join(s.missing_materials)
    return "done", ""


def _run(s: Snapshot) -> tuple[str, str]:
    if s.freshness == "fresh":
        return "done", ""
    if s.freshness == "stale":
        return "attention", "The model changed since the last run."
    return "todo", ""


def derive_states(s: Snapshot) -> dict[str, StepState]:
    """Every step's state, keys in ``STEPS`` order."""
    rules = {
        "template": ("done", ""),
        "materials": _materials(s),
        "geometry": ("done", "") if s.build_error is None else ("attention", s.build_error),
        "settings": ("done", ""),
        "run": _run(s),
        "results": ("todo", "") if s.has_result
        else ("unavailable", "Run the simulation to see results."),
        "analyze": ("todo", "") if s.build_error is None
        else ("unavailable", "Fix the model on the Geometry step first."),
    }
    return {key: StepState(key, _LABELS[key], *rules[key]) for key in _KEYS}


def neighbours(key: str) -> tuple[str | None, str | None]:
    """The (previous, next) step keys of ``key``; ``None`` at the ends."""
    i = _KEYS.index(key)
    prev = _KEYS[i - 1] if i > 0 else None
    nxt = _KEYS[i + 1] if i + 1 < len(_KEYS) else None
    return prev, nxt
