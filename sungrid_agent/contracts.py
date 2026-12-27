"""Tool contracts (OpenAI function schemas) and the checks run before a tool executes."""
import json
import re
from datetime import date

from jsonschema import Draft202012Validator


def _tool(name, description, properties, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        },
    }


TOOLS = [
    _tool(
        "calculate_system_size",
        "Recommend a solar system size from the customer's monthly electricity use in kWh (units).",
        {"monthly_kwh": {"type": "number", "minimum": 50, "maximum": 5000,
                         "description": "Monthly use in kWh as stated by the customer. Never a money amount."}},
        ["monthly_kwh"],
    ),
    _tool(
        "estimate_cost",
        "Estimate the installed price for a system size in kW.",
        {"system_kw": {"type": "number", "minimum": 1, "maximum": 100,
                       "description": "Size stated by the customer or returned by calculate_system_size."}},
        ["system_kw"],
    ),
    _tool(
        "book_survey",
        "Book a site survey. Call only when the customer has given all four required details.",
        {
            "customer_name": {"type": "string", "minLength": 2},
            "phone": {"type": "string", "pattern": r"^\+?[\d\s\-()]{10,20}$"},
            "address": {"type": "string", "minLength": 5},
            "preferred_date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$",
                               "description": "YYYY-MM-DD, after today."},
            "notes": {"type": "string", "description": "Optional access notes from the customer."},
        },
        ["customer_name", "phone", "address", "preferred_date"],
    ),
]
_SCHEMAS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}

_DATE_WORDS = re.compile(
    r"\b(?:tomorrow|next|(?:mon|tues|wednes|thurs|fri|satur|sun)day|jan\w*|feb\w*|mar(?:ch)?|apr\w*|may|"
    r"june?|july?|aug\w*|sep\w*|oct\w*|nov\w*|dec\w*|kal|\d{1,2}(?:st|nd|rd|th)|\d{1,4}[-/.]\d{1,2})\b", re.I)


def _numbers(text: str) -> list[float]:
    found = re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(k\b)?", text, re.I)
    return [float(n.replace(",", "")) * (1000 if k else 1) for n, k in found]


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def _is_grounded(field: str, value, user_text: str, known_sizes: list[float]) -> bool:
    """Did this value really come from the customer (or an earlier sizing result)?"""
    if field == "monthly_kwh":
        # Also accept a yearly figure divided by 12 or a daily figure times 30.
        options = [o for n in _numbers(user_text) for o in (n, n / 12, n * 30)]
        return any(abs(value - o) <= 0.01 * max(o, 1) for o in options)
    if field == "system_kw":
        return any(abs(value - n) < 0.01 for n in _numbers(user_text) + known_sizes)
    if field == "phone":
        digits = re.sub(r"\D", "", value)[-9:]
        return digits in re.sub(r"[\s\-()+.]", "", user_text)
    if field == "customer_name":
        return bool(_tokens(value)) and _tokens(value) <= _tokens(user_text)
    if field == "address":
        words = _tokens(value)
        return bool(words) and len(words & _tokens(user_text)) >= len(words) / 2
    if field == "preferred_date":
        return bool(_DATE_WORDS.search(user_text))
    return True


def check_call(name: str, raw_args: str, user_text: str, known_sizes: list[float],
               today: date) -> tuple[dict, dict | None]:
    """Validate one tool call. Returns (args, None) if safe to run, else (args, error)."""
    if name not in _SCHEMAS:
        return {}, {"error": "unknown_tool", "available": list(_SCHEMAS)}
    try:
        args = json.loads(raw_args or "{}")
        if not isinstance(args, dict):
            raise ValueError
    except ValueError:
        return {}, {"error": "malformed_arguments"}

    schema = _SCHEMAS[name]
    args = {k: v.strip() if isinstance(v, str) else v for k, v in args.items()}
    args = {k: v for k, v in args.items() if v not in (None, "")}
    for key, spec in schema["properties"].items():  # models sometimes send "600"
        if spec["type"] == "number" and isinstance(args.get(key), str):
            try:
                args[key] = float(args[key].replace(",", ""))
            except ValueError:
                pass

    invalid = {}
    for err in Draft202012Validator(schema).iter_errors(args):
        if err.validator == "required":
            continue
        field = str(err.path[0]) if err.path else "arguments"
        invalid[field] = err.message
    if "preferred_date" in args and "preferred_date" not in invalid:
        try:
            if date.fromisoformat(args["preferred_date"]) <= today:
                invalid["preferred_date"] = "must be after today"
        except ValueError:
            invalid["preferred_date"] = "is not a real date"

    missing = [
        f for f in schema["required"]
        if f not in args or (f not in invalid and not _is_grounded(f, args[f], user_text, known_sizes))
    ]
    if missing:
        return args, {"error": "missing_parameters", "missing": missing, "invalid": invalid}
    if invalid:
        return args, {"error": "invalid_parameters", "missing": [], "invalid": invalid}
    return args, None
