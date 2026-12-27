"""The agent loop: guard -> model -> check -> tool -> model ... -> reply."""
import json
import logging
from dataclasses import dataclass, field
from datetime import date

from .backend import Backend
from .contracts import TOOLS, check_call
from .guardrails import check_text, check_tool_args
from .llm import make_client
from .prompts import build_system_prompt
from .replies import ask_for, describe

log = logging.getLogger(__name__)
MAX_STEPS = 5


@dataclass
class AgentReply:
    text: str
    decision: str  # "refused" | "asked" | "tool" | "direct" | "error"
    trace: list[dict] = field(default_factory=list)  # every tool call: name, args, result

    @property
    def tools_run(self) -> list[str]:
        """Tools that really executed, not calls stopped by a check."""
        return [t["tool"] for t in self.trace if "error" not in t["result"]]


class Agent:
    """One conversation. Create a new Agent for each customer."""

    def __init__(self, client=None, backend=None, today: date | None = None):
        self._fixed_today = today
        self.client = client or make_client(today)
        self.backend = backend or Backend()
        self.history: list[dict] = []
        self._user_text: list[str] = []
        self._known_sizes: list[float] = []

    def chat(self, message: str) -> AgentReply:
        message = message.strip()
        if not message:
            return AgentReply("What would you like to know about solar for your home?", "direct")

        # Gate 1: refusal triggers, before the model sees anything.
        if refusal := check_text(message):
            # Keep a neutral marker, so blocked text can't influence later turns.
            self.history.append({"role": "user", "content": f"[message blocked: {refusal.category}]"})
            return self._finish(refusal.message, "refused", [])

        self.history.append({"role": "user", "content": message})
        self._user_text.append(message)
        trace: list[dict] = []
        today = self._fixed_today or date.today()

        for _ in range(MAX_STEPS):
            system = {"role": "system", "content": build_system_prompt(today)}
            try:
                reply = self.client.complete([system, *self.history], TOOLS)
            except Exception:
                log.exception("Model call failed")
                return self._fallback(trace)

            calls = reply.get("tool_calls")
            if not calls:  # the model chose to answer directly, or is done with tools
                text = (reply.get("content") or "").strip()
                return self._finish(text, self._decision(trace), trace) if text else self._fallback(trace)

            self.history.append(reply)
            blocked = None
            for call in calls:  # every call needs a tool message, even a rejected one
                name, args, result, refusal = self._run(call, today)
                blocked = blocked or refusal
                trace.append({"tool": name, "args": args, "result": result})
                self.history.append({"role": "tool", "tool_call_id": call["id"], "name": name,
                                     "content": json.dumps(result)})
            if blocked:
                return self._finish(blocked.message, "refused", trace)

        return self._fallback(trace)

    def _run(self, call: dict, today: date):
        name = call["function"]["name"]
        # Gate 2: contract, missing details and invented values.
        args, error = check_call(name, call["function"].get("arguments"),
                                 "\n".join(self._user_text), self._known_sizes, today)
        # Gate 3: refusal triggers inside the arguments.
        if refusal := check_tool_args(args):
            return name, args, {"error": "blocked", "category": refusal.category}, refusal
        if error:
            return name, args, error, None
        try:
            result = self.backend.call(name, args)
        except Exception:
            log.exception("Tool %s failed", name)
            return name, args, {"error": "tool_failed"}, None
        if "recommended_kw" in result:
            self._known_sizes.append(result["recommended_kw"])
        return name, args, result, None

    @staticmethod
    def _decision(trace: list[dict]) -> str:
        if not trace:
            return "direct"
        error = trace[-1]["result"].get("error")
        if error in ("missing_parameters", "invalid_parameters"):
            return "asked"
        return "error" if error else "tool"

    def _fallback(self, trace: list[dict]) -> AgentReply:
        """The model failed or kept looping. Report what really happened, never a guess."""
        done = [describe(t["tool"], t["result"]) for t in trace if "error" not in t["result"]]
        decision = self._decision(trace)
        if decision == "asked":
            return self._finish(" ".join([*done, ask_for(trace[-1]["result"])]), "asked", trace)
        if done:
            return self._finish(" ".join(dict.fromkeys(done)), "tool", trace)
        return self._finish("Sorry, something went wrong on my side. Please try again in a moment.", "error", trace)

    def _finish(self, text: str, decision: str, trace: list[dict]) -> AgentReply:
        self.history.append({"role": "assistant", "content": text})
        return AgentReply(text, decision, trace)
