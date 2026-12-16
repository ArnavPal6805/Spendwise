"""Starter categories and rules given to every new user.

This is seed data, not application logic: after sign-up each user owns their copy
and can rename, recolour, delete or extend it from the Categories page.
"""

from sqlalchemy.orm import Session

from ..models import Category, CategoryRule, User

# name, kind, color, icon (lucide icon name), starter keywords
DEFAULT_CATEGORIES: list[tuple[str, str, str, str, list[str]]] = [
    (
        "Groceries",
        "expense",
        "#34d399",
        "shopping-basket",
        ["grocery", "supermarket", "bigbasket", "blinkit", "zepto", "dmart", "whole foods", "trader joe"],
    ),
    (
        "Dining",
        "expense",
        "#fb923c",
        "utensils",
        ["restaurant", "cafe", "coffee", "swiggy", "zomato", "pizza", "burger", "dominos", "starbucks"],
    ),
    (
        "Transport",
        "expense",
        "#38bdf8",
        "car",
        ["uber", "ola", "lyft", "metro", "fuel", "petrol", "parking", "rapido", "transit"],
    ),
    (
        "Shopping",
        "expense",
        "#a78bfa",
        "shopping-bag",
        ["amazon", "flipkart", "myntra", "retail", "mall", "book shop", "store"],
    ),
    (
        "Bills & Utilities",
        "expense",
        "#fbbf24",
        "receipt",
        ["electricity", "water bill", "internet", "broadband", "airtel", "jio", "utility", "phone bill"],
    ),
    (
        "Entertainment",
        "expense",
        "#f472b6",
        "clapperboard",
        ["netflix", "spotify", "prime video", "disney", "youtube premium", "steam", "playstation", "bookmyshow"],
    ),
    (
        "Health",
        "expense",
        "#fb7185",
        "heart-pulse",
        ["pharmacy", "hospital", "clinic", "medical", "apollo", "medicine", "gym"],
    ),
    (
        "Travel",
        "expense",
        "#2dd4bf",
        "plane",
        ["hotel", "airlines", "flight", "booking.com", "makemytrip", "irctc", "airbnb"],
    ),
    ("Rent & Housing", "expense", "#818cf8", "house", ["rent", "maintenance", "society"]),
    ("Education", "expense", "#60a5fa", "graduation-cap", ["udemy", "coursera", "tuition", "school", "college"]),
    (
        "Income",
        "income",
        "#4ade80",
        "wallet",
        ["salary", "payroll", "interest credit", "freelance", "dividend", "deposit"],
    ),
    ("Refunds", "income", "#86efac", "rotate-ccw", ["refund", "cashback", "reversal"]),
    (
        "Transfers",
        "transfer",
        "#94a3b8",
        "arrow-left-right",
        ["self transfer", "credit card payment", "neft to self", "own account"],
    ),
]


def seed_user_defaults(db: Session, user: User) -> None:
    for name, kind, color, icon, keywords in DEFAULT_CATEGORIES:
        category = Category(user_id=user.id, name=name, kind=kind, color=color, icon=icon)
        db.add(category)
        db.flush()
        for keyword in keywords:
            db.add(CategoryRule(user_id=user.id, category_id=category.id, pattern=keyword, match_type="contains"))
    db.flush()
