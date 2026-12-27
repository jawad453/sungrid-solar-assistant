"""The web UI and the evaluation script, end to end with the offline mock."""
from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from evaluate import run_evaluation
from sungrid_agent.backend import Backend

APP = str(Path(__file__).resolve().parent.parent / "app.py")
DAY = (date.today() + timedelta(days=14)).isoformat()


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.delenv("SUNGRID_MODEL", raising=False)
    monkeypatch.chdir(tmp_path)  # keep test bookings out of the project's database


def test_ui_shows_history_quote_and_confirmation():
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.chat_input[0].set_value("I use 600 kWh a month, how much would it cost?").run()
    app.chat_input[0].set_value("Book a survey. My name is Sara Khan, phone 0300-1234567, "
                                f"address: House 12, Street 4, Islamabad; {DAY}").run()
    assert not app.exception
    assert len(app.chat_message) == 5  # greeting plus two exchanges
    assert "PKR 700,000" in [m.value for m in app.metric]
    assert "SG-00001" in app.table[0].value["Value"].tolist()


def test_new_conversation_clears_history():
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.chat_input[0].set_value("Hello").run()
    app.button[0].click().run()
    assert len(app.chat_message) == 1


def test_repeat_booking_does_not_reveal_the_first_customer():
    backend = Backend(":memory:")
    backend.book_survey("Sara Khan", "0300-1234567", "House 12, Islamabad", DAY)
    again = backend.book_survey("Someone Else", "0300-1234567", "Other address", DAY)
    assert again["already_booked"] and "address" not in again and "customer_name" not in again


def test_evaluation_passes_and_has_enough_cases(tmp_path):
    report = run_evaluation(tmp_path / "report.json")
    assert report["total"] >= 8 and report["failed"] == 0
