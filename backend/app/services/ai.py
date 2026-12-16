"""Optional AI features, powered by Google Gemini (free tier available via Google AI Studio).

* `categorize_uncategorized` - assigns a category (from the user's own list) to
  transactions the rules could not match, using structured JSON output.
* `ask` - answers a natural-language question using an aggregated summary of the
  user's finances (monthly totals, categories, budgets, subscriptions, goals).
  Individual transaction descriptions are never sent for `ask`.

Both are disabled unless GEMINI_API_KEY is configured.
"""

import json
import logging
from datetime import date

import httpx2
from google import genai
from google.genai import errors, types
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..models import Category, CategoryRule, Goal, Subscription, Transaction, User
from . import analytics

log = logging.getLogger(__name__)
UNSURE = "UNSURE"  # sentinel the model returns when a merchant is too ambiguous to categorise
BLOCKED_FINISH_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}


class AIUnavailable(RuntimeError):
    """AI is not configured, or the upstream call failed in a way the user should see."""


def _client() -> genai.Client:
    settings = get_settings()
    if not settings.ai_enabled:
        raise AIUnavailable("AI features are disabled. Set GEMINI_API_KEY on the server to enable them.")
    return genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=120_000))


def _call(system: str, prompt: str, schema: dict | None = None) -> tuple[str, str]:
    """One Gemini generate_content call. Returns (text, finish_reason) or raises AIUnavailable."""
    client = _client()
    config = types.GenerateContentConfig(system_instruction=system, max_output_tokens=8192)
    if schema is not None:
        config.response_mime_type = "application/json"
        config.response_json_schema = schema
    try:
        response = client.models.generate_content(model=get_settings().ai_model, contents=prompt, config=config)
    except errors.ClientError as exc:
        log.warning("Gemini API client error %s: %s", exc.code, exc.message)
        if exc.code == 429:
            raise AIUnavailable("The AI free-tier quota is used up for now. Try again in a minute.") from exc
        if exc.code in (401, 403) or "API_KEY_INVALID" in str(exc):
            raise AIUnavailable("The configured Gemini API key was rejected.") from exc
        if exc.code == 404:
            raise AIUnavailable(f"The AI model '{get_settings().ai_model}' is not available. Check AI_MODEL.") from exc
        raise AIUnavailable(f"The AI service rejected the request ({exc.code}).") from exc
    except errors.APIError as exc:
        log.warning("Gemini API error %s: %s", exc.code, exc.message)
        raise AIUnavailable(f"The AI service returned an error ({exc.code}).") from exc
    except httpx2.HTTPError as exc:
        raise AIUnavailable("Could not reach the AI service.") from exc

    feedback = getattr(response, "prompt_feedback", None)
    if feedback is not None and getattr(feedback, "block_reason", None):
        raise AIUnavailable("The AI declined to answer this request.")
    candidate = response.candidates[0] if response.candidates else None
    finish = getattr(getattr(candidate, "finish_reason", None), "name", None) or "STOP"
    if finish in BLOCKED_FINISH_REASONS:
        raise AIUnavailable("The AI declined to answer this request.")
    text = (response.text or "").strip()
    if not text:
        raise AIUnavailable("The AI returned an empty response.")
    return text, finish


def categorize_uncategorized(db: Session, user: User, create_rules: bool = True) -> dict:
    settings = get_settings()
    categories = db.scalars(select(Category).where(Category.user_id == user.id)).all()
    if not categories:
        return {"reviewed": 0, "categorized": 0, "rules_created": 0}
    txs = (
        db.scalars(
            select(Transaction)
            .where(Transaction.user_id == user.id, Transaction.category_id.is_(None))
            .order_by(Transaction.transaction_date.desc())
            .limit(settings.ai_max_transactions_per_categorize)
        )
        .unique()
        .all()
    )
    if not txs:
        return {"reviewed": 0, "categorized": 0, "rules_created": 0}

    # One entry per merchant keeps the prompt small and makes rules reusable.
    merchants: dict[str, list[Transaction]] = {}
    for tx in txs:
        merchants.setdefault(tx.merchant, []).append(tx)
    items = [
        {
            "merchant": m,
            "example_description": ts[0].description[:160],
            "direction": "money_in" if ts[0].amount < 0 else "money_out",
        }
        for m, ts in merchants.items()
    ]
    names = [c.name for c in categories]
    schema = {
        "type": "object",
        "properties": {
            "assignments": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "merchant": {"type": "string"},
                        "category": {"type": "string", "enum": [*names, UNSURE]},
                    },
                    "required": ["merchant", "category"],
                },
            }
        },
        "required": ["assignments"],
    }
    category_list = "\n".join(f"- {c.name} ({c.kind})" for c in categories)
    text, _ = _call(
        system=(
            "You categorise bank transactions for a personal finance app. Use only the category names given. "
            "money_out entries should normally get an expense category and money_in entries an income category; "
            "use a transfer category for moves between the user's own accounts. "
            f"Answer {UNSURE} when the merchant is too ambiguous to categorise with reasonable confidence. "
            "Return exactly one assignment per transaction, copying the merchant string unchanged."
        ),
        prompt=f"Categories:\n{category_list}\n\nTransactions (JSON):\n{json.dumps(items, ensure_ascii=False)}",
        schema=schema,
    )
    try:
        assignments = json.loads(text)["assignments"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise AIUnavailable("The AI returned a response that could not be parsed.") from exc

    by_name = {c.name: c for c in categories}
    existing_patterns = {
        r.pattern.lower() for r in db.scalars(select(CategoryRule).where(CategoryRule.user_id == user.id))
    }
    categorized = rules_created = 0
    for item in assignments:
        category = by_name.get(item.get("category") or "")
        group = merchants.get(item.get("merchant", ""))
        if not category or not group:
            continue
        for tx in group:
            tx.category_id = category.id
            tx.categorized_by = "ai"
            categorized += 1
        pattern = item["merchant"].lower()
        if create_rules and pattern != "unknown" and len(pattern) >= 3 and pattern not in existing_patterns:
            db.add(
                CategoryRule(
                    user_id=user.id, category_id=category.id, pattern=pattern, match_type="contains", priority=200
                )
            )
            existing_patterns.add(pattern)
            rules_created += 1
    db.flush()
    return {"reviewed": len(txs), "categorized": categorized, "rules_created": rules_created}


def build_financial_context(db: Session, user: User, today: date | None = None) -> dict:
    today = today or date.today()
    month = today.strftime("%Y-%m")
    current = analytics.overview(db, user.id, month, today)
    previous = analytics.overview(db, user.id, analytics.shift_month(month, -1), today)
    trend = analytics.trends(db, user.id, month, 12)
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user.id, Subscription.status == "active"))
    goals = db.scalars(select(Goal).where(Goal.user_id == user.id))

    def month_summary(o: dict) -> dict:
        return {
            "month": o["month"],
            "income": o["income"],
            "expenses": o["expenses"],
            "net": o["net"],
            "savings_rate_percent": o["savings_rate"],
            "forecast_expenses": o["forecast_expenses"],
            "by_category": [
                {"category": c["name"], "amount": c["amount"], "share_percent": c["share"]} for c in o["category_spend"]
            ],
            "top_merchants": o["top_merchants"],
            "budgets": [{k: b[k] for k in ("category", "limit", "spent", "percent")} for b in o["budgets"]],
            "unusual_transactions": [
                {k: a[k] for k in ("merchant", "amount", "category", "historical_average")}
                for a in o["unusual_transactions"]
            ],
        }

    return {
        "today": today.isoformat(),
        "currency": user.currency,
        "current_month": month_summary(current),
        "previous_month": month_summary(previous),
        "last_12_months": trend["monthly"],
        "top_categories_12_months": trend["categories"],
        "active_subscriptions": [
            {
                "merchant": s.merchant,
                "amount": float(s.typical_amount),
                "cadence": s.cadence,
                "next_expected": s.next_expected.isoformat(),
            }
            for s in subs
        ],
        "savings_goals": [
            {
                "name": g.name,
                "target": float(g.target_amount),
                "saved": float(g.saved_amount),
                "target_date": g.target_date.isoformat() if g.target_date else None,
            }
            for g in goals
        ],
    }


def ask(db: Session, user: User, question: str) -> str:
    context = build_financial_context(db, user)
    text, stop_reason = _call(
        system=(
            "You are SpendWise's assistant. Answer the user's question about their own spending using only the "
            "JSON summary provided. Amounts are in the stated currency: positive expenses, income as positive totals. "
            "Be specific and concise: lead with the answer, cite the relevant numbers, and suggest one or two "
            "practical next steps when useful. Use short Markdown (bullets, bold) and no tables. If the data cannot "
            "answer the question, say what is missing. Do not give investment, tax or legal advice."
        ),
        prompt=f"<financial_summary>\n{json.dumps(context, default=str)}\n</financial_summary>\n\nQuestion: {question}",
    )
    if stop_reason == "MAX_TOKENS":
        text += "\n\n_(Answer truncated.)_"
    return text
