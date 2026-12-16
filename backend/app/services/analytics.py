"""Read-side analytics: monthly overview, trends, anomalies, forecasts and notifications."""

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import mean, pstdev

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Budget, Goal, Subscription, Transaction

UNCATEGORIZED = {"id": None, "name": "Uncategorized", "color": "#8c8a82", "icon": "circle-help"}


def month_bounds(month: str) -> tuple[date, date]:
    """'2026-10' -> (2026-10-01, 2026-11-01) as a half-open range."""
    try:
        start = date.fromisoformat(f"{month}-01")
    except ValueError as exc:
        raise ValueError("month must be YYYY-MM") from exc
    end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return start, end


def shift_month(month: str, delta: int) -> str:
    start, _ = month_bounds(month)
    index = start.year * 12 + start.month - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _f(value) -> float:
    return round(float(value or 0), 2)


def _counted(tx: Transaction) -> bool:
    """Transactions that count towards income/expense totals."""
    return not tx.excluded and not (tx.category and tx.category.kind == "transfer")


def _month_transactions(db: Session, user_id: int, start: date, end: date) -> list[Transaction]:
    q = select(Transaction).where(
        Transaction.user_id == user_id, Transaction.transaction_date >= start, Transaction.transaction_date < end
    )
    return [t for t in db.scalars(q).unique() if _counted(t)]


def find_anomalies(db: Session, user_id: int, txs: list[Transaction], before: date) -> list[dict]:
    """Flag expenses far above that category's (or merchant's) own history (z-score > 3 and > 2x mean)."""
    history_q = select(Transaction).where(
        Transaction.user_id == user_id,
        Transaction.amount > 0,
        Transaction.transaction_date < before,
        Transaction.transaction_date >= before - timedelta(days=365),
    )
    by_group: dict[object, list[float]] = defaultdict(list)
    for t in db.scalars(history_q).unique():
        if _counted(t):
            by_group[t.category_id or f"m:{t.merchant.lower()}"].append(float(t.amount))
    out = []
    for t in txs:
        amount = float(t.amount)
        history = by_group.get(t.category_id or f"m:{t.merchant.lower()}", [])
        if amount <= 0 or len(history) < 5:
            continue
        avg, sd = mean(history), pstdev(history)
        z = (amount - avg) / sd if sd else float("inf")
        if z > 3 and amount > 2 * avg:
            out.append(
                {
                    "id": t.id,
                    "date": t.transaction_date.isoformat(),
                    "merchant": t.merchant,
                    "amount": _f(amount),
                    "category": t.category.name if t.category else UNCATEGORIZED["name"],
                    "historical_average": _f(avg),
                    "z_score": round(z, 1) if z != float("inf") else None,
                }
            )
    return sorted(out, key=lambda a: -a["amount"])


def overview(db: Session, user_id: int, month: str, today: date | None = None) -> dict:
    today = today or date.today()
    start, end = month_bounds(month)
    txs = _month_transactions(db, user_id, start, end)
    expenses_tx = [t for t in txs if t.amount > 0]
    income = -sum((t.amount for t in txs if t.amount < 0), Decimal(0))
    expenses = sum((t.amount for t in expenses_tx), Decimal(0))

    prev_start, _ = month_bounds(shift_month(month, -1))
    prev_expenses = sum(
        (t.amount for t in _month_transactions(db, user_id, prev_start, start) if t.amount > 0), Decimal(0)
    )

    categories: dict[object, dict] = {}
    for t in expenses_tx:
        meta = (
            {"id": t.category.id, "name": t.category.name, "color": t.category.color, "icon": t.category.icon}
            if t.category
            else UNCATEGORIZED
        )
        entry = categories.setdefault(meta["id"], {**meta, "amount": Decimal(0), "count": 0})
        entry["amount"] += t.amount
        entry["count"] += 1
    category_spend = sorted(
        (
            {**c, "amount": _f(c["amount"]), "share": round(float(c["amount"] / expenses) * 100, 1) if expenses else 0}
            for c in categories.values()
        ),
        key=lambda c: -c["amount"],
    )

    days_in_month = calendar.monthrange(start.year, start.month)[1]
    per_day = defaultdict(Decimal)
    for t in expenses_tx:
        per_day[t.transaction_date.day] += t.amount
    running = Decimal(0)
    daily = []
    for day in range(1, days_in_month + 1):
        running += per_day[day]
        daily.append({"day": day, "amount": _f(per_day[day]), "cumulative": _f(running)})

    forecast = None
    if start <= today < end and today.day >= 3:
        forecast = _f(expenses / today.day * days_in_month)

    merchants: dict[str, Decimal] = defaultdict(Decimal)
    for t in expenses_tx:
        merchants[t.merchant] += t.amount
    top_merchants = [{"merchant": m, "amount": _f(a)} for m, a in sorted(merchants.items(), key=lambda x: -x[1])[:5]]

    spent_by_cat = {c["id"]: c["amount"] for c in category_spend}
    budgets = []
    for b in db.scalars(select(Budget).where(Budget.user_id == user_id, Budget.month == month)).unique():
        spent = spent_by_cat.get(b.category_id, 0.0)
        limit = float(b.limit_amount)
        budgets.append(
            {
                "id": b.id,
                "category_id": b.category_id,
                "category": b.category.name,
                "color": b.category.color,
                "limit": _f(limit),
                "spent": _f(spent),
                "remaining": _f(limit - spent),
                "percent": round(spent / limit * 100, 1) if limit else 0,
            }
        )
    budgets.sort(key=lambda b: -b["percent"])

    counts = db.execute(
        select(
            func.count().filter(Transaction.is_duplicate_candidate.is_(True)),
            func.count().filter(Transaction.category_id.is_(None)),
            func.count(),
        ).where(Transaction.user_id == user_id)
    ).one()

    net = income - expenses
    return {
        "month": month,
        "income": _f(income),
        "expenses": _f(expenses),
        "net": _f(net),
        "savings_rate": round(float(net / income) * 100, 1) if income > 0 else None,
        "previous_month_expenses": _f(prev_expenses),
        "expense_change_percent": round(float((expenses - prev_expenses) / prev_expenses) * 100, 1)
        if prev_expenses
        else None,
        "transaction_count": len(txs),
        "forecast_expenses": forecast,
        "category_spend": category_spend,
        "daily_spend": daily,
        "top_merchants": top_merchants,
        "budgets": budgets,
        "unusual_transactions": find_anomalies(db, user_id, expenses_tx, start),
        "duplicate_candidates": counts[0],
        "uncategorized_count": counts[1],
        "total_transactions": counts[2],
    }


def trends(db: Session, user_id: int, end_month: str, months: int = 6) -> dict:
    first_month = shift_month(end_month, -(months - 1))
    start, _ = month_bounds(first_month)
    _, end = month_bounds(end_month)
    month_keys = [shift_month(first_month, i) for i in range(months)]
    series = {m: {"month": m, "income": Decimal(0), "expenses": Decimal(0)} for m in month_keys}
    by_cat: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    cat_meta: dict[str, str] = {}
    for t in _month_transactions(db, user_id, start, end):
        key = t.transaction_date.strftime("%Y-%m")
        if t.amount < 0:
            series[key]["income"] -= t.amount
        else:
            series[key]["expenses"] += t.amount
            name = t.category.name if t.category else UNCATEGORIZED["name"]
            cat_meta[name] = t.category.color if t.category else UNCATEGORIZED["color"]
            by_cat[name][key] += t.amount
    monthly = [
        {"month": m, "income": _f(v["income"]), "expenses": _f(v["expenses"]), "net": _f(v["income"] - v["expenses"])}
        for m, v in series.items()
    ]
    totals = sorted(by_cat.items(), key=lambda kv: -sum(kv[1].values()))
    top = totals[:6]
    category_series = [{"month": m, **{name: _f(vals.get(m, 0)) for name, vals in top}} for m in month_keys]
    active = [m for m in monthly if m["income"] or m["expenses"]]
    return {
        "months": month_keys,
        "monthly": monthly,
        "categories": [{"name": name, "color": cat_meta[name], "total": _f(sum(vals.values()))} for name, vals in top],
        "category_series": category_series,
        "averages": {
            "income": _f(mean(m["income"] for m in active)) if active else 0,
            "expenses": _f(mean(m["expenses"] for m in active)) if active else 0,
        },
    }


def notifications(db: Session, user_id: int, currency: str = "", today: date | None = None) -> list[dict]:
    today = today or date.today()

    def money(v) -> str:
        return f"{currency} {float(v):,.2f}".strip()

    month = today.strftime("%Y-%m")
    data = overview(db, user_id, month, today)
    items: list[dict] = []
    for b in data["budgets"]:
        if b["percent"] >= 100:
            items.append(
                {
                    "id": f"budget-over-{b['id']}",
                    "severity": "danger",
                    "kind": "budget",
                    "title": f"{b['category']} budget exceeded",
                    "body": f"Spent {b['percent']:.0f}% of this month's limit.",
                    "link": "/budgets",
                }
            )
        elif b["percent"] >= 80:
            items.append(
                {
                    "id": f"budget-near-{b['id']}",
                    "severity": "warning",
                    "kind": "budget",
                    "title": f"{b['category']} budget at {b['percent']:.0f}%",
                    "body": f"{money(b['remaining'])} left for the rest of the month.",
                    "link": "/budgets",
                }
            )
    upcoming = db.scalars(
        select(Subscription)
        .where(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.next_expected >= today,
            Subscription.next_expected <= today + timedelta(days=7),
        )
        .order_by(Subscription.next_expected)
    )
    for s in upcoming:
        items.append(
            {
                "id": f"sub-{s.id}-{s.next_expected}",
                "severity": "info",
                "kind": "subscription",
                "title": f"{s.merchant} renews soon",
                "body": f"Expected around {s.next_expected.isoformat()} for about {money(s.typical_amount)}.",
                "link": "/subscriptions",
            }
        )
    for a in data["unusual_transactions"][:5]:
        items.append(
            {
                "id": f"unusual-{a['id']}",
                "severity": "warning",
                "kind": "anomaly",
                "title": f"Unusual charge at {a['merchant']}",
                "body": f"{money(a['amount'])} vs. a typical {money(a['historical_average'])} in {a['category']}.",
                "link": "/transactions",
            }
        )
    for g in db.scalars(select(Goal).where(Goal.user_id == user_id, Goal.target_date.is_not(None))):
        if g.saved_amount < g.target_amount and today <= g.target_date <= today + timedelta(days=30):
            items.append(
                {
                    "id": f"goal-{g.id}",
                    "severity": "info",
                    "kind": "goal",
                    "title": f"Goal '{g.name}' is due soon",
                    "body": f"{money(g.target_amount - g.saved_amount)} still to save by {g.target_date.isoformat()}.",
                    "link": "/goals",
                }
            )
    if data["uncategorized_count"]:
        items.append(
            {
                "id": f"uncategorized-{data['uncategorized_count']}",
                "severity": "info",
                "kind": "data",
                "title": f"{data['uncategorized_count']} transactions need a category",
                "body": "Categorise them or add a rule for better insights.",
                "link": "/transactions?category=none",
            }
        )
    return items
