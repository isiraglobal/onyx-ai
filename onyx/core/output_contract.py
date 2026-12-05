"""Deterministic output contract enforcement (inspired by adeola4/business-filing-system)."""

import re

_OPENER_RE = re.compile(
    r"^(?:sure[!,.]?|certainly[!,.]?|of course[!,.]?|you'?re right[!,.]?|"
    r"here'?s[^:\n]*:|let me[^.\n]*\.|i'?ll[^.\n]*\.)\s*",
    re.IGNORECASE,
)

_APOLOGY_RE = re.compile(
    r"(?:^|\s)(?:i'?m sorry[^.!\n]*[.!]|i apologize[^.!\n]*[.!])\s*",
    re.IGNORECASE,
)

_OFFER_RE = re.compile(
    r"\s*(?:would you like me to[^?\n]*\??|want me to[^?\n]*\??|"
    r"let me know if[^.\n]*\.?|shall i[^?\n]*\??|"
    r"do you want me to[^?\n]*\??)\s*$",
    re.IGNORECASE,
)


def enforce_output_contract(text: str) -> str:
    """Strip sycophantic openers, apologies, and trailing permission/offer menus."""
    stripped = text.strip()
    if not stripped:
        return stripped
    # Preserve raw JSON tool calls or hard-gate markers untouched
    if stripped.startswith("```json") or stripped.startswith("MISSING_INPUT:") or stripped.startswith("PERMISSION_REQUIRED:"):
        return stripped

    cleaned = _OPENER_RE.sub("", stripped, count=1).strip()
    cleaned = _APOLOGY_RE.sub(" ", cleaned).strip()
    cleaned = _OFFER_RE.sub("", cleaned).strip()
    return cleaned or stripped
