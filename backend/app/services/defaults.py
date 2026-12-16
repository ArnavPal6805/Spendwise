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
        "#3f8f5f",
        "shopping-basket",
        ["grocery", "supermarket", "bigbasket", "blinkit", "zepto", "dmart", "whole foods", "trader joe"],
    ),
    (
        "Dining",
        "expense",
        "#c8742c",
        "utensils",
        ["restaurant", "cafe", "coffee", "swiggy", "zomato", "pizza", "burger", "dominos", "starbucks"],
    ),
    (
        "Transport",
        "expense",
        "#3a7cb8",
        "car",
        ["uber", "ola", "lyft", "metro", "fuel", "petrol", "parking", "rapido", "transit"],
    ),
    (
        "Shopping",
        "expense",
        "#8a63c7",
        "shopping-bag",
        ["amazon", "flipkart", "myntra", "retail", "mall", "book shop", "store"],
    ),
    (
        "Bills & Utilities",
        "expense",
        "#c9a227",
        "receipt",
        ["electricity", "water bill", "internet", "broadband", "airtel", "jio", "utility", "phone bill"],
    ),
    (
        "Entertainment",
        "expense",
        "#c2557a",
        "clapperboard",
        ["netflix", "spotify", "prime video", "disney", "youtube premium", "steam", "playstation", "bookmyshow"],
    ),
    (
        "Health",
        "expense",
        "#d0513f",
        "heart-pulse",
        ["pharmacy", "hospital", "clinic", "medical", "apollo", "medicine", "gym"],
    ),
    (
        "Travel",
        "expense",
        "#2f9a93",
        "plane",
        ["hotel", "airlines", "flight", "booking.com", "makemytrip", "irctc", "airbnb"],
    ),
    ("Rent & Housing", "expense", "#5b6fc7", "house", ["rent", "maintenance", "society"]),
    ("Education", "expense", "#6b8fb5", "graduation-cap", ["udemy", "coursera", "tuition", "school", "college"]),
    (
        "Income",
        "income",
        "#7aa83f",
        "wallet",
        ["salary", "payroll", "interest credit", "freelance", "dividend", "deposit"],
    ),
    ("Refunds", "income", "#8fbf73", "rotate-ccw", ["refund", "cashback", "reversal"]),
    (
        "Transfers",
        "transfer",
        "#8c8a82",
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
