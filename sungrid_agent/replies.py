"""Plain-text wording used by the mock model and as a fallback if a real model fails."""

LABELS = {
    "monthly_kwh": "your monthly electricity use in kWh (the units on your bill)",
    "system_kw": "the system size in kW, or your monthly units so I can work it out",
    "customer_name": "your name",
    "phone": "your phone number",
    "address": "the installation address",
    "preferred_date": "your preferred date (YYYY-MM-DD, after today)",
}


def ask_for(error: dict) -> str:
    fields = list(dict.fromkeys(error.get("missing", []) + list(error.get("invalid", {}))))
    labels = [LABELS.get(f, f.replace("_", " ")) for f in fields]
    if not labels:
        return "Could you give me those details again?"
    listed = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]
    return f"Happy to help. Could you please give me {listed}?"


def describe(name: str, r: dict) -> str:
    if name == "calculate_system_size":
        return f"For {r['monthly_kwh']:g} kWh a month, I recommend a {r['recommended_kw']:g} kW system."
    if name == "estimate_cost":
        if r.get("custom_quote_required"):
            return f"A {r['system_kw']:g} kW system needs a custom quote, which starts with a site survey."
        return (f"The {r['package']} package is about {r['currency']} {r['estimated_price']:,}. "
                "This is an estimate, confirmed after the site survey.")
    if name == "book_survey":
        if r["already_booked"]:
            return f"You already have a survey booked for {r['preferred_date']}. Your reference is {r['reference']}."
        return (f"Your site survey is booked for {r['preferred_date']} at {r['address']}. "
                f"Your reference is {r['reference']}.")
    return ""
