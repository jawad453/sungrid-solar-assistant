"""Chat in the terminal:  python main.py        Scripted demo:  python main.py --demo"""
import sys
from datetime import date, timedelta

from sungrid_agent import Agent
from sungrid_agent.backend import Backend

DEMO = [
    "Hi there",
    "How do solar panels work?",
    "How big a system do I need?",
    "600 units",
    "And how much would that cost?",
    "Can you repair a high-voltage transformer near my house?",
    "Are other solar companies better than you?",
    "I want to book a survey",
    "My name is Sara Khan and my phone is 0300 1234567",
    f"Address: House 12, Street 4, G-10 Islamabad; {date.today() + timedelta(days=7)}",
]


def show(reply):
    for step in reply.trace:
        state = step["result"].get("error", "ok")
        print(f"   [{step['tool']} {step['args']} -> {state}]")
    print(f"Sunny ({reply.decision}): {reply.text}\n")


def main():
    if "--demo" in sys.argv:
        agent = Agent(backend=Backend(":memory:"))
        for message in DEMO:
            print(f"You: {message}")
            show(agent.chat(message))
        return
    agent = Agent()
    print("SunGrid assistant. Type 'exit' to stop.\n")
    while True:
        try:
            message = input("You: ")
        except (EOFError, KeyboardInterrupt):
            break
        if message.strip().lower() in {"exit", "quit"}:
            break
        show(agent.chat(message))


if __name__ == "__main__":
    main()
