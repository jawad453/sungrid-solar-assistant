"""Model clients. Both take OpenAI-style messages and return one assistant message dict."""
import json
import os
import re
from datetime import date, timedelta

from .replies import ask_for, describe


class LiteLLMClient:
    """Any provider LiteLLM supports, chosen by model string."""

    def __init__(self, model: str):
        import litellm  # imported here so the mock works without it
        self._litellm, self.model = litellm, model

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        response = self._litellm.completion(
            model=self.model, messages=messages, tools=tools, tool_choice="auto",
            temperature=0, timeout=30, num_retries=2)
        return response.choices[0].message.model_dump(exclude_none=True)


class MockLLM:
    """Offline stand-in that picks tools with keyword rules, so no API key is needed.

    It sends incomplete tool calls on purpose when details are missing, which exercises
    the loop's own validation. It handles simple English only and is not a language model.
    """

    FAQ = [
        (r"\b(what happens|what is|how long|what does).*\bsurvey\b",
         "A site survey is a visit where we check your roof, shading and electrical setup before a final quote."),
        (r"\bhow (?:do|does) (?:solar|panels|it)\b.*\bwork",
         "Solar panels turn sunlight into DC electricity, and an inverter converts it to AC for your home."),
        (r"\b(cloudy|rain|winter)\b", "Yes, panels still generate on cloudy days, but less than in full sun."),
        (r"\b(thanks|thank you|shukriya)\b", "You're welcome! Anything else I can help with?"),
        (r"^\W*(hi|hello|hey|salam|assalam\w*)\b",
         "Hello! I can size a solar system, estimate a price or book a site survey. What would you like?"),
    ]

    def __init__(self, today: date | None = None):
        self.today = today or date.today()
        self._ids = 0

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
        text = messages[last_user]["content"]
        results = [(m["name"], json.loads(m["content"])) for m in messages[last_user:] if m["role"] == "tool"]
        wants_cost = bool(re.search(r"\b(cost|price|quote|estimate|how much)\b", text, re.I))

        if results:
            name, result = results[-1]
            if "error" in result:
                return self._say(ask_for(result))
            if name == "calculate_system_size" and wants_cost:
                return self._call("estimate_cost", {"system_kw": result["recommended_kw"]})
            return self._say(" ".join(describe(n, r) for n, r in results if "error" not in r))

        pending = self._pending_tool(messages[:last_user])
        for pattern, answer in self.FAQ:
            if not pending and re.search(pattern, text, re.I) and not re.search(r"\d", text):
                return self._say(answer)

        kwh = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(?:kwh|units?)\b", text, re.I)
        kw = re.search(r"(\d+(?:\.\d+)?)\s*kw\b", text, re.I)
        bare = re.fullmatch(r"\D*(\d[\d,]*(?:\.\d+)?)\D*", text)

        if re.search(r"\b(book|schedule|arrange|survey|site visit)\b", text, re.I):
            return self._call("book_survey", self._booking(messages))
        if kwh:
            return self._call("calculate_system_size", {"monthly_kwh": self._num(kwh)})
        if kw:
            return self._call("estimate_cost", {"system_kw": self._num(kw)})
        if wants_cost:
            sizes = [json.loads(m["content"]).get("recommended_kw") for m in messages if m["role"] == "tool"]
            sizes = [s for s in sizes if s]
            return self._call("estimate_cost", {"system_kw": sizes[-1]} if sizes else {})
        if re.search(r"\b(size|how big|how many panels|what system|which system)\b", text, re.I):
            return self._call("calculate_system_size", {})
        if pending == "book_survey":
            return self._call("book_survey", self._booking(messages))
        if pending and bare:
            field = "monthly_kwh" if pending == "calculate_system_size" else "system_kw"
            return self._call(pending, {field: self._num(bare)})
        if pending:
            return self._call(pending, {})
        return self._say("I'm sorry, I can only help with SunGrid home solar: system sizing, "
                         "price estimates and site surveys. Would one of those help?")

    @staticmethod
    def _num(match) -> float:
        return float(match.group(1).replace(",", ""))

    @staticmethod
    def _pending_tool(history: list[dict]) -> str | None:
        """The tool we were collecting details for, if the last turn ended with a question."""
        if len(history) >= 2 and history[-2]["role"] == "tool" and "error" in json.loads(history[-2]["content"]):
            return history[-2]["name"]
        return None

    def _booking(self, messages: list[dict]) -> dict:
        """Collect booking details given since the last completed booking."""
        texts = []
        for m in messages:
            if m["role"] == "user":
                texts.append(m["content"])
            elif m["role"] == "tool" and "reference" in json.loads(m["content"]):
                texts.clear()
        text = "\n".join(texts)
        args = {}
        patterns = {
            "customer_name": r"(?:my name is|name:|name is|i am|i'm)\s+([A-Za-z]+(?:\s+(?!and\b|my\b|phone\b|at\b)[A-Za-z]+){0,2})",
            "phone": r"(\+?\d[\d\s\-]{8,16}\d)(?!\d)",
            "address": r"(?:address is|address:|address)\s+([^\n;]+?)(?=\s*(?:;|\n|$|\. |,?\s*(?:on|for) (?:\d{4}-|tomorrow)|,?\s*(?:my )?phone))",
        }
        no_dates = re.sub(r"\d{4}-\d{2}-\d{2}", " | ", text)
        for field, pattern in patterns.items():
            hits = re.findall(pattern, no_dates if field == "phone" else text, re.I)
            if hits:
                args[field] = hits[-1].strip(" .,")
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", text)
        if dates:
            args["preferred_date"] = dates[-1]
        elif re.search(r"\btomorrow\b", text, re.I):
            args["preferred_date"] = (self.today + timedelta(days=1)).isoformat()
        return args

    @staticmethod
    def _say(text: str) -> dict:
        return {"role": "assistant", "content": text}

    def _call(self, name: str, args: dict) -> dict:
        self._ids += 1
        return {"role": "assistant", "content": None, "tool_calls": [{
            "id": f"call_{self._ids}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}]}


def make_client(today: date | None = None):
    """SUNGRID_MODEL picks a real model; without it the offline mock is used."""
    model = os.getenv("SUNGRID_MODEL", "").strip()
    return LiteLLMClient(model) if model else MockLLM(today)
