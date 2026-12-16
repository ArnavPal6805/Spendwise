"""Create (or refresh) a demo account with ~7 months of realistic transactions.

    python -m app.seed            # create the demo user if missing
    python -m app.seed --reset    # delete and recreate it

Data is generated deterministically and imported through the same code path as a real
CSV upload, so categorisation, duplicate detection and subscription detection all run.
"""

import argparse
import csv
import io
import random
from datetime import date, timedelta

from sqlalchemy import select

from .core.config import get_settings
from .core.security import hash_password
from .database import SessionLocal
from .models import Budget, Category, Goal, User
from .services.defaults import seed_user_defaults
from .services.duplicates import flag_duplicate_candidates
from .services.importer import import_rows
from .services.recurring import sync_subscriptions

MONTHS = 7


def _month_start(d: date, back: int) -> date:
    index = d.year * 12 + d.month - 1 - back
    return date(index // 12, index % 12 + 1, 1)


def generate_rows(today: date, rng: random.Random) -> list[dict]:
    rows: list[dict] = []

    def add(d: date, desc: str, amount: float, account: str = "HDFC Savings"):
        if d <= today:
            rows.append(
                {"Date": d.strftime("%d/%m/%Y"), "Narration": desc, "Amount": f"{amount:.2f}", "Account": account}
            )

    for back in range(MONTHS - 1, -1, -1):
        start = _month_start(today, back)
        add(start + timedelta(days=0), "NEFT SALARY ACME TECHNOLOGIES PVT LTD", -rng.choice([85000, 85000, 92000]))
        add(start + timedelta(days=2), "RENT TRANSFER TO LANDLORD", 22000)
        add(start + timedelta(days=4), "NETFLIX.COM SUBSCRIPTION", 649, "ICICI Credit Card")
        add(start + timedelta(days=9), "SPOTIFY PREMIUM", 119, "ICICI Credit Card")
        add(start + timedelta(days=11), "CULT FIT GYM MEMBERSHIP", 1499)
        add(start + timedelta(days=14), "AIRTEL BROADBAND BILL", 999)
        add(start + timedelta(days=17), "BESCOM ELECTRICITY BILL", rng.randint(900, 1900))
        if back % 3 == 0:
            add(start + timedelta(days=20), "UPI/FREELANCE PAYMENT CLIENT", -rng.randint(8000, 15000))
        for _ in range(rng.randint(5, 8)):
            add(
                start + timedelta(days=rng.randint(0, 27)),
                f"UPI/{rng.choice(['BIGBASKET', 'BLINKIT', 'ZEPTO', 'DMART'])}/{rng.randint(100000, 999999)}",
                rng.randint(350, 2600),
            )
        for _ in range(rng.randint(6, 10)):
            add(
                start + timedelta(days=rng.randint(0, 27)),
                f"UPI/{rng.choice(['SWIGGY', 'ZOMATO', 'STARBUCKS', 'THIRD WAVE CAFE'])}/{rng.randint(100000, 999999)}",
                rng.randint(180, 1400),
                rng.choice(["HDFC Savings", "ICICI Credit Card"]),
            )
        for _ in range(rng.randint(6, 9)):
            add(
                start + timedelta(days=rng.randint(0, 27)),
                f"{rng.choice(['UBER INDIA', 'OLA CABS', 'RAPIDO', 'NAMMA METRO'])} TRIP",
                rng.randint(60, 480),
            )
        for _ in range(rng.randint(2, 4)):
            add(
                start + timedelta(days=rng.randint(0, 27)),
                f"POS {rng.choice(['AMAZON PAY', 'FLIPKART', 'MYNTRA'])} {rng.randint(1000, 9999)}",
                rng.randint(499, 4500),
                "ICICI Credit Card",
            )
        if rng.random() < 0.5:
            add(start + timedelta(days=rng.randint(0, 27)), "APOLLO PHARMACY", rng.randint(200, 1200))
        if rng.random() < 0.35:
            add(
                start + timedelta(days=rng.randint(0, 27)),
                "AMAZON REFUND",
                -rng.randint(300, 1500),
                "ICICI Credit Card",
            )
        add(start + timedelta(days=24), "CREDIT CARD PAYMENT ICICI", rng.randint(9000, 16000))
        for _ in range(rng.randint(1, 2)):  # person-to-person payments no rule recognises
            add(
                start + timedelta(days=rng.randint(0, 27)),
                f"UPI/{rng.choice(['RAVI KUMAR', 'PRIYA S', 'ANKIT JAIN'])}/{rng.randint(100000, 999999)}",
                rng.randint(200, 1500),
            )
        if back == 0:  # one standout purchase so anomaly detection has something to show
            add(max(start, today - timedelta(days=2)), "AMAZON PAY CROMA LAPTOP", 64999, "ICICI Credit Card")
        if back == 3:
            add(start + timedelta(days=8), "MAKEMYTRIP FLIGHT BOOKING", 12450, "ICICI Credit Card")
            add(start + timedelta(days=9), "TAJ HOTEL GOA", 18200, "ICICI Credit Card")
    return rows


def seed(reset: bool = False) -> User:
    settings = get_settings()
    today = date.today()
    rng = random.Random(42)
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.email == settings.demo_email)).first()
        if user and not reset:
            print(f"Demo user already exists: {settings.demo_email}")
            return user
        if user:
            db.delete(user)
            db.flush()
        user = User(
            email=settings.demo_email,
            password_hash=hash_password(settings.demo_password),
            name="Demo User",
            currency="INR",
            locale="en-IN",
        )
        db.add(user)
        db.flush()
        seed_user_defaults(db, user)

        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=["Date", "Narration", "Amount", "Account"])
        writer.writeheader()
        writer.writerows(generate_rows(today, rng))
        outcome = import_rows(db, user.id, buffer.getvalue().encode(), "demo-statement.csv", "HDFC Savings")
        flag_duplicate_candidates(db, user.id)
        sync_subscriptions(db, user.id, today)

        cats = {c.name: c for c in db.scalars(select(Category).where(Category.user_id == user.id))}
        month = today.strftime("%Y-%m")
        for name, limit in [
            ("Groceries", 12000),
            ("Dining", 10000),
            ("Transport", 3000),
            ("Shopping", 5000),
            ("Entertainment", 1200),
            ("Bills & Utilities", 4000),
        ]:
            db.add(Budget(user_id=user.id, category_id=cats[name].id, month=month, limit_amount=limit))
        db.add(
            Goal(
                user_id=user.id,
                name="Emergency fund",
                target_amount=300000,
                saved_amount=145000,
                target_date=today + timedelta(days=240),
                color="#34d399",
            )
        )
        db.add(
            Goal(
                user_id=user.id,
                name="New bike",
                target_amount=120000,
                saved_amount=38000,
                target_date=today + timedelta(days=150),
                color="#38bdf8",
            )
        )
        db.commit()
        print(f"Demo user ready: {settings.demo_email} / {settings.demo_password} ({outcome.imported} transactions)")
        return user


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="delete and recreate the demo user")
    seed(parser.parse_args().reset)
