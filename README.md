# SunGrid Solar Assistant: Tool-Calling Agent with Guardrails

Task 3 of the SunGrid Solar project. A Python agent that takes a customer message, decides
whether a tool is needed, runs it safely and replies. It can size a solar system, estimate a
price and book a site survey, and it refuses anything out of scope.

## Run it

```bash
pip install -r requirements.txt
python main.py --demo     # scripted conversation
python main.py            # chat yourself
python -m pytest          # tests
```

With no setup it uses an offline **mock model** (keyword rules, simple English). To use a real
model through LiteLLM, set the model name and that provider's API key:

```bash
export SUNGRID_MODEL="openai/gpt-4o-mini"      # Windows PowerShell: $env:SUNGRID_MODEL="..."
export OPENAI_API_KEY="your-key"
```

## How it works

```
message -> Gate 1: refusal triggers -> model -> answers directly -> reply
                    |                    ^  \
                    v                    |   -> tool call -> Gate 2: details complete and real?
                 refusal                 |                   Gate 3: triggers in the arguments?
                                         +---- result or error <---- run tool
```

| File | Job |
|---|---|
| `sungrid_agent/prompts.py` | System prompt: persona, capabilities, refusal rules |
| `sungrid_agent/loop.py` | The agent loop |
| `sungrid_agent/guardrails.py` | Refusal triggers checked in code |
| `sungrid_agent/contracts.py` | Tool schemas and checks on tool arguments |
| `sungrid_agent/llm.py` | LiteLLM client and mock model |
| `sungrid_agent/backend.py` | Tool functions and SQLite bookings |

## Where each requirement is met

| Requirement | Where | Tests |
|---|---|---|
| Tools versus answering directly | Rules in `prompts.py`; the model chooses (`tool_choice="auto"`) and `Agent.chat` in `loop.py` acts on it | section 1 |
| Refuses out-of-scope requests with a redirect | Refusal rules in `prompts.py`, enforced by `guardrails.py` | section 2 |
| Asks for missing details | Rules in `prompts.py`, enforced by `check_call` in `contracts.py` | section 3 |

Each reply has a `decision` (`direct`, `tool`, `asked`, `refused`, `error`) and a `trace` of tool
calls, so you can see what the agent chose. If a real model asks for details without attempting
a tool call, that shows as `direct`.

## Why it is built this way

- **The prompt guides, the code enforces.** A model can ignore its prompt, so dangerous requests
  are refused before the model is called.
- **Invented details count as missing.** Models sometimes fill in a fake name or usage. Each
  required value must trace back to what the customer typed, or the agent asks for it.
- **Errors go back to the model as tool results**, so it can ask a useful question. The loop stops
  after five steps.

## Limits

- Trigger rules are narrow keyword patterns. Unusual wording relies on the system prompt.
- Numbers written as words ("six hundred") are not recognised, so the agent asks again.
- `data/packages.json` holds sample prices, and sizing assumes 5 peak sun hours a day and 80%
  system efficiency.
- The tests use the mock and scripted models, not a live provider.
