# SunGrid Solar Assistant

A chat assistant for SunGrid Solar, a residential solar installer. Customers can size a system,
get a price estimate and book a site survey. Out-of-scope requests are refused.

This is Task 4 of the SunGrid Solar project: a Streamlit web app and an evaluation suite on top
of the Task 3 tool-calling agent.

**Live app:** _added after deployment_

## What the app shows

- **Chat history** for the whole session, with a "New conversation" button.
- **Quote summaries**: recommended system size, package and estimated price.
- **Survey confirmation**: booking reference, name, address and date.

The cards are built only from tool results, so the numbers on them are never model guesses.

## Run it locally

Python 3.10 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

`python main.py` starts the same agent in the terminal.

## Using the assistant

| You want | Type something like |
|---|---|
| A system size | `I use 600 units a month, what size do I need?` |
| A price | `How much is a 10 kW system?` |
| Both | `I use 600 kWh a month, how much would it cost?` |
| A survey | `Book a survey. My name is Sara Khan, phone 0300 1234567, address: House 12, Street 4, Islamabad; 2027-01-15` |

Booking needs a name, phone, address and a date after today (YYYY-MM-DD). The assistant asks
for whatever is missing.

### Offline mode and real models

With no setup the app uses an offline **mock model**: keyword rules, simple English only. To use
a real model through LiteLLM, set the model and its API key, either as environment variables or
as Streamlit secrets:

```toml
SUNGRID_MODEL = "openai/gpt-4o-mini"
OPENAI_API_KEY = "your-key"
```

Never commit keys. `.streamlit/secrets.toml` and `.env` are ignored by git.

## Evaluation

```bash
python evaluate.py     # 15 cases: tool calls, missing details, guardrails
python -m pytest       # unit and UI tests
```

`evaluate.py` prints PASS or FAIL per case and an accuracy summary per category, and logs every
reply to `evaluation_report.json`. It exits with code 1 if any case fails.

Latest offline run: **15/15 passed** (tool call 6/6, missing details 3/3, guardrail 6/6). This
checks the agent loop and the code guardrails against the mock model. It is not a measure of a
real language model; set `SUNGRID_MODEL` and run it again for that.

## Deploy to Streamlit Community Cloud

1. Push the repository to GitHub (public).
2. Sign in at <https://share.streamlit.io> with GitHub and choose **Create app**.
3. Pick this repository, branch `main`, main file `app.py`.
4. Optional: add the secrets shown above under **Advanced settings**.
5. Deploy and copy the app URL.

## Files

| File | Job |
|---|---|
| `app.py` | Streamlit chat UI and result cards |
| `evaluate.py` | Evaluation suite |
| `main.py` | Terminal chat |
| `sungrid_agent/` | Agent loop, guardrails, tool contracts, model clients, SQLite backend |
| `data/packages.json` | Sample packages and prices |
| `tests/` | Agent, UI and evaluation tests |

## Limits

- Prices are samples. Sizing assumes 5 peak sun hours a day and 80% system efficiency.
- Bookings are saved in SQLite on the server. Streamlit Cloud does not keep that file across
  restarts, so a real deployment needs a hosted database.
- No calendar check: the survey team would still need to confirm the visit time.
- Guardrail rules are narrow keyword patterns. Unusual wording relies on the model's prompt.
