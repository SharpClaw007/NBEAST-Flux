"""Which analyses apply to the current model, and what each gallery card says.

Pure: no Qt widgets. ``MainWindow.analysis_context()`` gathers the facts into an
:class:`AnalysisContext`; :func:`card_states` turns them into one :class:`CardState`
per analysis kind. The Analyze gallery and the expert tree's Add-study list both
read it, so availability is decided in one place.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from nbeast.core.studies import STUDY_KINDS

ANALYSIS_KINDS: tuple[str, ...] = tuple(k for k in STUDY_KINDS if k != "keff")

QUESTIONS: dict[str, str] = {
    "sweep": "How does k change as one parameter varies?",
    "search": "What value of a parameter makes the model exactly critical?",
    "moderation": "How does k respond from voided to flooded?",
    "poisoning": "How much reactivity do Xe-135 and Sm-149 cost?",
    "mgxs": "What few-group constants does this model collapse to?",
    "depletion": "How does k change as the fuel burns?",
    "excursion": "What happens in a prompt-critical burst?",
    "activation": "How hot and how radioactive is it after shutdown?",
}

ICONS: dict[str, str] = {
    "sweep": "chart-line", "search": "target", "moderation": "droplets",
    "poisoning": "flask-conical", "mgxs": "table", "depletion": "flame",
    "excursion": "zap", "activation": "radiation",
}

REASON_CAD = "This analysis works on a parametric template, not an imported CAD model."
REASON_FIXED_SOURCE = ("This analysis needs an eigenvalue (criticality) model; a "
                       "fixed-source problem has no k-effective.")
REASON_NEEDS_MODERATOR = "This analysis needs a moderator, and this model is a bare assembly."
REASON_BARE_ONLY = ("A moderated lattice has no expansion feedback, so the burst model "
                    "does not apply. Use a bare metal assembly.")


@dataclass(frozen=True)
class AnalysisContext:
    is_cad: bool
    fixed_source: bool
    moderated: bool
    poisons_ready: bool
    depletion_ready: bool
    decay_ready: bool
    saved: dict = field(default_factory=dict)     # kind -> number of saved studies


@dataclass(frozen=True)
class CardState:
    kind: str
    label: str
    question: str
    icon: str
    status: str          # ready | saved | needs_data | needs_addon | not_applicable
    status_text: str
    reason: str
    action: str          # setup | new | download | install | why
    action_text: str


def _state(kind: str, ctx: AnalysisContext) -> CardState:
    spec = STUDY_KINDS[kind]

    def make(status, status_text, action, action_text, reason=""):
        return CardState(kind, spec.label, QUESTIONS[kind], ICONS[kind], status,
                         status_text, reason, action, action_text)

    def not_applicable(reason):
        return make("not_applicable", "Not for this model", "why", "Why?", reason)

    if ctx.is_cad:
        return not_applicable(REASON_CAD)
    if ctx.fixed_source and spec.eigenvalue_only:
        return not_applicable(REASON_FIXED_SOURCE)
    if spec.needs_moderator and not ctx.moderated:
        return not_applicable(REASON_NEEDS_MODERATOR)
    if spec.bare_only and ctx.moderated:
        return not_applicable(REASON_BARE_ONLY)
    if kind == "activation" and not ctx.decay_ready:
        return make("needs_addon", "Needs add-on", "install", "How to install",
                    "Needs the optional radioactivedecay package.")
    if kind == "depletion" and not ctx.depletion_ready:
        return make("needs_data", "Needs chain data", "download", "Download…",
                    "Needs a depletion chain file.")
    if kind == "poisoning" and not ctx.poisons_ready:
        return make("needs_data", "Needs Xe/Sm data", "download", "Download…",
                    "Needs Xe-135 and Sm-149 cross sections.")
    n = int(ctx.saved.get(kind, 0))
    if n > 0:
        return make("saved", f"{n} saved", "new", "New →")
    return make("ready", "Ready", "setup", "Set up →")


def card_states(ctx: AnalysisContext) -> dict[str, CardState]:
    """One card state per analysis kind, in registry order."""
    return {kind: _state(kind, ctx) for kind in ANALYSIS_KINDS}


def none_apply(ctx: AnalysisContext) -> str | None:
    """The one sentence shown above a gallery where no analysis applies."""
    if ctx.is_cad:
        return ("These analyses work on a parametric template. Pick one on the "
                "Template step to use them.")
    if ctx.fixed_source:
        return ("These analyses need an eigenvalue model. This is a fixed-source "
                "problem, so there is no k-effective to study.")
    return None
