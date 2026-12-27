"""Backend functions. Swap this file for your Task 2 module: Agent only needs `call`."""
import json
import math
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "packages.json"

PEAK_SUN_HOURS = 5.0      # assumed daily average
PERFORMANCE_RATIO = 0.8   # assumed losses: heat, dust, inverter


class Backend:
    def __init__(self, db_path: str = "sungrid.db", data_path: Path = DATA):
        data = json.loads(Path(data_path).read_text(encoding="utf-8"))
        self.currency = data["currency"]
        self.packages = sorted(data["packages"], key=lambda p: p["system_kw"])
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS bookings (
                 id INTEGER PRIMARY KEY AUTOINCREMENT,
                 customer_name TEXT NOT NULL, phone TEXT NOT NULL, address TEXT NOT NULL,
                 preferred_date TEXT NOT NULL, notes TEXT,
                 created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                 UNIQUE (phone, preferred_date))""")
        self.db.commit()
        self._functions = {
            "calculate_system_size": self.calculate_system_size,
            "estimate_cost": self.estimate_cost,
            "book_survey": self.book_survey,
        }

    def call(self, name: str, args: dict) -> dict:
        return self._functions[name](**args)

    def _package_for(self, kw: float) -> dict | None:
        return next((p for p in self.packages if p["system_kw"] >= kw), None)

    def calculate_system_size(self, monthly_kwh: float) -> dict:
        exact = monthly_kwh / 30 / (PEAK_SUN_HOURS * PERFORMANCE_RATIO)
        package = self._package_for(round(exact, 2))
        return {
            "monthly_kwh": monthly_kwh,
            "calculated_kw": round(exact, 2),
            "recommended_kw": package["system_kw"] if package else math.ceil(exact),
            "package": package["name"] if package else None,
        }

    def estimate_cost(self, system_kw: float) -> dict:
        package = self._package_for(system_kw)
        if package is None:
            return {"system_kw": system_kw, "custom_quote_required": True}
        return {"system_kw": system_kw, "package": package["name"], "package_kw": package["system_kw"],
                "estimated_price": package["price"], "currency": self.currency}

    def book_survey(self, customer_name, phone, address, preferred_date, notes=None) -> dict:
        phone = "".join(c for c in phone if c.isdigit() or c == "+")
        with self.db:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO bookings (customer_name, phone, address, preferred_date, notes) "
                "VALUES (?, ?, ?, ?, ?)", (customer_name, phone, address, preferred_date, notes))
        row = self.db.execute("SELECT id, customer_name, address FROM bookings WHERE phone=? AND preferred_date=?",
                              (phone, preferred_date)).fetchone()
        booking = {"reference": f"SG-{row[0]:05d}", "preferred_date": preferred_date,
                   "already_booked": cur.rowcount == 0}
        if cur.rowcount:  # a repeat must not show another caller's name or address
            booking.update(customer_name=row[1], address=row[2])
        return booking
