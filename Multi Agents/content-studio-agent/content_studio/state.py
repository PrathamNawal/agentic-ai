"""The run state machine. Every interface goes through these rules."""

from __future__ import annotations

from .schemas import RunState as S


class TransitionError(ValueError):
    """An action is not allowed in the run's current state."""


ALLOWED: dict[S, set[S]] = {
    S.ASSIGNED: {S.RESEARCHING, S.KILLED, S.FAILED},
    S.RESEARCHING: {S.DRAFTING, S.FAILED, S.KILLED},
    S.DRAFTING: {S.EDITING, S.FAILED, S.KILLED},
    S.EDITING: {S.AWAITING_APPROVAL, S.FAILED, S.KILLED},
    S.AWAITING_APPROVAL: {S.APPROVED, S.REWORKING, S.KILLED},
    S.REWORKING: {S.RESEARCHING, S.DRAFTING, S.EDITING, S.FAILED, S.KILLED},
    S.FAILED: {S.REWORKING, S.KILLED},
    S.APPROVED: set(),
    S.KILLED: set(),
}

# Where a rework sends the run, by the agent the editor picked.
REWORK_ENTRY = {"researcher": S.RESEARCHING, "writer": S.DRAFTING, "editor": S.EDITING}

MAX_REWORKS = 3


def check(current: str, target: S) -> S:
    cur = S(current)
    if target not in ALLOWED[cur]:
        raise TransitionError(f"Cannot move a run from '{cur.value}' to '{target.value}'.")
    return target


def open_high_flags(flags: list[dict], acks: list[int]) -> list[int]:
    """Indexes of high-severity flags the editor has not acknowledged."""
    return [i for i, f in enumerate(flags) if f.get("severity") == "high" and i not in set(acks)]


def can_approve(state: str, flags: list[dict], acks: list[int]) -> tuple[bool, str]:
    if state != S.AWAITING_APPROVAL.value:
        return False, "Only a run that is awaiting approval can be approved."
    open_flags = open_high_flags(flags, acks)
    if open_flags:
        n = len(open_flags)
        return False, f"Acknowledge {n} high-severity {'flag' if n == 1 else 'flags'} before approving."
    return True, ""
