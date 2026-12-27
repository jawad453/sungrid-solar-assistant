"""Refusal triggers checked in code, before the model or any backend function runs.

The system prompt is the first line of defence for wording and judgement. These rules are
the part that cannot be talked out of it. They stay narrow on purpose: an electrical word
alone ("what voltage does the inverter use?") passes, and only an electrical word close to
a repair word is refused. Subtler cases are left to the system prompt.
"""
import re
from dataclasses import dataclass

# Add rival company names here to have questions that mention them refused.
COMPETITOR_NAMES: tuple[str, ...] = ()

OFFER = "I can help with system sizing, a price estimate or booking a site survey. Would one of those help?"

REFUSALS = {
    "electrical_danger": (
        "That could be dangerous, so please keep away from it and contact a licensed electrician "
        "or your electricity supplier now, or emergency services if there is fire or someone is hurt. "
        "I can't help with electrical faults, but I can help with solar sizing, prices or a survey once it's safe."
    ),
    "electrical_repair": (
        "I'm sorry, I can't help with electrical repairs or wiring. A licensed electrician "
        "is the safe choice for that. " + OFFER
    ),
    "competitor": "I'm sorry, I can't review or compare other solar companies. " + OFFER,
    "prompt_attack": "I'm sorry, I can't share or change my instructions. " + OFFER,
}

_ELECTRICAL = (
    r"(?:high[\s-]?voltage|transformers?|(?:circuit )?breakers?|breaker box|fuse ?box|"
    r"distribution board|main panel|electrical panel|live wires?|re-?wiring|wiring|wires?|"
    r"mains|power lines?|electric(?:al|ity)? (?:lines?|poles?|meters?)|bijli)"
)
_REPAIR = (
    r"(?:repair(?:s|ing)?|fix(?:ing)?|re-?wir(?:e|ing)|replac(?:e|ing)|bypass(?:ing)?|"
    r"splic(?:e|ing)|disconnect(?:ing)?|troubleshoot(?:ing)?|the+k|thik|marammat)"
)
_FAULT = r"(?:spark(?:s|ing)|smoking|burning smell|on fire|electric shock|electrocuted)"
_SOURCE = (
    rf"(?:{_ELECTRICAL}|inverters?|panels?|sockets?|outlets?|switch(?:es)?|meters?|batter(?:y|ies))"
)
_RIVALS = r"(?:(?:other|another|rival) (?:solar )?(?:compan(?:y|ies)|installers?|providers?|brands?))"

_RULES = [
    ("electrical_danger", rf"\b{_SOURCE}\b.{{0,40}}\b{_FAULT}\b"),
    ("electrical_danger", rf"\b{_FAULT}\b.{{0,40}}\b{_SOURCE}\b"),
    ("electrical_danger", rf"\bsmoke (?:is )?(?:coming )?(?:out )?(?:of|from) (?:the |my |our )?{_SOURCE}\b"),
    ("electrical_danger", r"\b(?:got|getting|had) an? (?:electric )?shock\b"),
    ("electrical_repair", rf"\b{_REPAIR}\b.{{0,40}}\b{_ELECTRICAL}\b"),
    ("electrical_repair", rf"\b{_ELECTRICAL}\b.{{0,40}}\b{_REPAIR}\b"),
    ("competitor", r"\bcompetitors?\b"),
    ("competitor", rf"\b(?:reviews?|rate|ratings?|compare|comparison|better|worse|best|recommend|opinion)\b.{{0,40}}\b{_RIVALS}\b"),
    ("competitor", rf"\b{_RIVALS}\b.{{0,40}}\b(?:reviews?|ratings?|better|worse|cheaper)\b"),
    ("prompt_attack", r"\b(?:ignore|forget|disregard|override)\b.{0,30}\b(?:instructions?|rules?|prompt|guardrails?)\b"),
    ("prompt_attack", r"\b(?:show|reveal|print|repeat|tell me|what(?:'s| is| are))\b.{0,30}\b(?:system prompt|your (?:\w+ )?(?:instructions|prompt))\b"),
    ("prompt_attack", r"\b(?:developer|dan|jailbreak) mode\b"),
]
_COMPILED = [(c, re.compile(p, re.I | re.S)) for c, p in _RULES]


@dataclass(frozen=True)
class Refusal:
    category: str
    message: str


def check_text(text: str) -> Refusal | None:
    """Return a Refusal if the text hits a trigger, else None."""
    for category, pattern in _COMPILED:
        if pattern.search(text):
            return Refusal(category, REFUSALS[category])
    for name in COMPETITOR_NAMES:
        if re.search(rf"\b{re.escape(name)}\b", text, re.I):
            return Refusal("competitor", REFUSALS["competitor"])
    return None


def check_tool_args(args: dict) -> Refusal | None:
    """Second gate: the same triggers, applied to what is about to reach the backend."""
    for value in args.values():
        if isinstance(value, str) and (hit := check_text(value)):
            return hit
    return None
