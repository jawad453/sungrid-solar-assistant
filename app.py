"""Streamlit chat UI for the SunGrid agent:  streamlit run app.py"""
import os

import streamlit as st

from sungrid_agent import Agent

st.set_page_config(page_title="SunGrid Solar Assistant", page_icon="☀️")

# Streamlit Community Cloud keeps keys in st.secrets; the agent reads environment variables.
try:
    for key in ("SUNGRID_MODEL", "OPENAI_API_KEY"):
        if key in st.secrets:
            os.environ.setdefault(key, str(st.secrets[key]))
except FileNotFoundError:  # no secrets file: the offline mock model is used
    pass


def show_cards(trace):
    """Quote summaries and survey confirmations, built from tool results only."""
    for step in trace:
        tool, result = step["tool"], step["result"]
        if "error" in result:
            continue
        with st.container(border=True):
            if tool == "calculate_system_size":
                st.markdown("**☀️ System size**")
                left, right = st.columns(2)
                left.metric("Monthly use", f"{result['monthly_kwh']:g} kWh")
                right.metric("Recommended system", f"{result['recommended_kw']:g} kW")
            elif tool == "estimate_cost":
                st.markdown("**💰 Quote summary**")
                if result.get("custom_quote_required"):
                    st.info(f"A {result['system_kw']:g} kW system needs a custom quote after a site survey.")
                    continue
                left, right = st.columns(2)
                left.metric("Package", result["package"])
                right.metric("Estimated price", f"{result['currency']} {result['estimated_price']:,}")
                st.caption("Sample price for illustration. Confirmed after the site survey.")
            elif tool == "book_survey":
                st.markdown("**📅 Survey confirmation**")
                if result["already_booked"]:
                    st.info("A survey was already booked for this phone number and date.")
                else:
                    st.success("Survey booked.")
                rows = {"Reference": result["reference"], "Name": result.get("customer_name"),
                        "Address": result.get("address"), "Date": result["preferred_date"]}
                st.table({"Detail": [k for k, v in rows.items() if v],
                          "Value": [v for v in rows.values() if v]})


def new_chat():
    st.session_state.agent = Agent()
    st.session_state.turns = []


if "agent" not in st.session_state:
    new_chat()

st.title("☀️ SunGrid Solar Assistant")
st.caption("System sizing, price estimates and site survey bookings for your home.")

with st.sidebar:
    st.header("Try saying")
    st.markdown(
        "- I use 600 units a month, how much would it cost?\n"
        "- How much is a 10 kW system?\n"
        "- Book a survey. My name is Sara Khan, phone 0300 1234567, "
        "address: House 12, Street 4, Islamabad; 2027-01-15")
    st.button("New conversation", on_click=new_chat, use_container_width=True)
    if not os.getenv("SUNGRID_MODEL"):
        st.caption("Running in offline demo mode: simple English only.")
    st.caption("Demo project with sample prices. Please do not enter real personal details.")

with st.chat_message("assistant"):
    st.markdown("Hello! I'm Sunny. I can size a solar system, estimate a price or book a site survey.")

for turn in st.session_state.turns:
    with st.chat_message(turn["role"]):
        st.markdown(turn["text"])
        show_cards(turn.get("trace", []))

if message := st.chat_input("Ask about system size, price or a site survey", max_chars=1000):
    with st.chat_message("user"):
        st.markdown(message)
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            reply = st.session_state.agent.chat(message)
        st.markdown(reply.text)
        show_cards(reply.trace)
    st.session_state.turns += [{"role": "user", "text": message},
                               {"role": "assistant", "text": reply.text, "trace": reply.trace}]
