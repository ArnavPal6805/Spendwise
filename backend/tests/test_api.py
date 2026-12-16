from tests.conftest import SAMPLE_CSV, register, upload


def categories(client, headers):
    return {c["name"]: c for c in client.get("/api/categories", headers=headers).json()}


def test_health(client):
    body = client.get("/api/health").json()
    assert body["database"] == "connected"
    assert body["ai"] == "disabled"


def test_auth_flow(client):
    headers = register(client)
    assert client.get("/api/me", headers=headers).json()["email"] == "ana@example.com"
    assert (
        client.post(
            "/api/auth/register", json={"email": "ANA@example.com", "password": "password123", "name": "Dup"}
        ).status_code
        == 409
    )
    assert (
        client.post("/api/auth/login", json={"email": "ana@example.com", "password": "wrong-pass"}).status_code == 401
    )
    assert (
        client.post("/api/auth/login", json={"email": "Ana@Example.com", "password": "password123"}).status_code == 200
    )


def test_protected_routes_require_token(client):
    assert client.get("/api/transactions").status_code == 401
    assert client.get("/api/transactions", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_login_is_rate_limited(client):
    register(client)
    codes = [
        client.post("/api/auth/login", json={"email": "ana@example.com", "password": "bad-password"}).status_code
        for _ in range(12)
    ]
    assert codes[-1] == 429


def test_new_users_get_editable_default_categories(client, auth):
    cats = categories(client, auth)
    assert {"Groceries", "Income", "Transfers"} <= set(cats)
    rules = client.get("/api/rules", headers=auth).json()
    assert any(r["pattern"] == "grocery" for r in rules)


def test_import_categorises_and_skips_duplicates(client, auth):
    first = upload(client, auth).json()
    assert (first["imported"], first["duplicates"], first["invalid_rows"]) == (4, 0, 0)
    second = upload(client, auth).json()
    assert (second["imported"], second["duplicates"], second["batch_id"]) == (0, 4, None)

    page = client.get("/api/transactions", headers=auth).json()
    assert page["total"] == 4
    by_desc = {t["description"]: t for t in page["items"]}
    assert by_desc["TEST - Grocery Market"]["category"]["name"] == "Groceries"
    assert by_desc["UPI/METRO TRANSIT/88812345"]["merchant"] == "Metro Transit"
    assert by_desc["Salary Deposit ACME"]["category"]["name"] == "Income"
    assert by_desc["Mystery Vendor 42"]["category"] is None


def test_import_reports_bad_rows_and_bad_files(client, auth):
    bad = "Date,Description,Amount\n2026-10-01,Coffee,120\nnot-a-date,Tea,50\n2026-10-02,,30\n"
    body = upload(client, auth, bad).json()
    assert body["imported"] == 1 and body["invalid_rows"] == 2
    assert body["errors"][0]["row"] == 3
    assert upload(client, auth, "foo,bar\n1,2\n").status_code == 400
    assert upload(client, auth, SAMPLE_CSV, name="statement.xlsx").status_code == 400


def test_import_preview_and_manual_mapping(client, auth):
    csv = "When,What,Out,In\n05/10/2026,Book shop,640,\n19/10/2026,Client pay,,7500\n"
    preview = client.post(
        "/api/imports/preview", headers=auth, files={"file": ("s.csv", csv.encode(), "text/csv")}
    ).json()
    assert preview["row_count"] == 2 and preview["columns"] == ["When", "What", "Out", "In"]
    body = upload(
        client,
        auth,
        csv,
        date_column="When",
        description_column="What",
        debit_column="Out",
        credit_column="In",
        account="Savings",
    ).json()
    assert body["imported"] == 2
    amounts = sorted(t["amount"] for t in client.get("/api/transactions", headers=auth).json()["items"])
    assert amounts == [-7500.0, 640.0]


def test_undo_import(client, auth):
    batch = upload(client, auth).json()["batch_id"]
    assert len(client.get("/api/imports", headers=auth).json()) == 1
    assert client.delete(f"/api/imports/{batch}", headers=auth).json()["deleted_transactions"] == 4
    assert client.get("/api/transactions", headers=auth).json()["total"] == 0


def test_filters_sorting_and_pagination(client, auth):
    upload(client, auth)
    get = lambda **p: client.get("/api/transactions", headers=auth, params=p).json()  # noqa: E731
    assert get(kind="income")["total"] == 1
    assert get(category="none")["total"] == 1
    assert get(search="grocery")["total"] == 1
    assert get(min_amount=1000)["total"] == 2  # absolute value: 1250 and -12000
    page = get(page_size=3, page=2, sort="amount", order="asc")
    assert page["total"] == 4 and len(page["items"]) == 1


def test_tenant_isolation(client, auth):
    upload(client, auth)
    tx_id = client.get("/api/transactions", headers=auth).json()["items"][0]["id"]
    other = register(client, email="bob@example.com")
    assert client.get("/api/transactions", headers=other).json()["total"] == 0
    assert client.patch(f"/api/transactions/{tx_id}", headers=other, json={"notes": "x"}).status_code == 404
    assert client.delete(f"/api/transactions/{tx_id}", headers=other).status_code == 404
    foreign_cat = categories(client, auth)["Dining"]["id"]
    assert (
        client.post("/api/rules", headers=other, json={"pattern": "x", "category_id": foreign_cat}).status_code == 404
    )


def test_manual_category_and_rule_creation(client, auth):
    upload(client, auth)
    cats = categories(client, auth)
    mystery = client.get("/api/transactions", headers=auth, params={"category": "none"}).json()["items"][0]
    r = client.post(
        "/api/rules", headers=auth, json={"pattern": "mystery vendor", "category_id": cats["Shopping"]["id"]}
    )
    assert r.status_code == 201 and r.json()["applied"] == 1
    updated = client.get("/api/transactions", headers=auth, params={"category": cats["Shopping"]["id"]}).json()
    assert [t["id"] for t in updated["items"]] == [mystery["id"]]

    patched = client.patch(
        f"/api/transactions/{mystery['id']}",
        headers=auth,
        json={"category_id": cats["Dining"]["id"], "notes": "team lunch"},
    ).json()
    assert patched["category"]["name"] == "Dining" and patched["categorized_by"] == "manual"
    # Re-applying rules never overrides a manual choice
    client.post("/api/rules/apply", headers=auth, params={"only_uncategorized": False})
    assert (
        client.get("/api/transactions", headers=auth, params={"search": "mystery"}).json()["items"][0]["category"][
            "name"
        ]
        == "Dining"
    )


def test_budgets_overview_and_notifications(client, auth):
    upload(client, auth)
    groceries = categories(client, auth)["Groceries"]["id"]
    assert (
        client.put(
            "/api/budgets", headers=auth, json={"month": "2026-10", "category_id": groceries, "limit_amount": 1000}
        ).status_code
        == 200
    )
    income_cat = categories(client, auth)["Income"]["id"]
    assert (
        client.put(
            "/api/budgets", headers=auth, json={"month": "2026-10", "category_id": income_cat, "limit_amount": 10}
        ).status_code
        == 422
    )
    o = client.get("/api/analytics/overview", headers=auth, params={"month": "2026-10"}).json()
    assert (o["income"], o["expenses"], o["net"]) == (12000.0, 1730.0, 10270.0)
    assert o["savings_rate"] == 85.6
    assert o["budgets"][0]["spent"] == 1250.0 and o["budgets"][0]["percent"] == 125.0
    assert o["uncategorized_count"] == 1
    assert sum(d["amount"] for d in o["daily_spend"]) == 1730.0
    assert (
        client.post("/api/budgets/copy", headers=auth, json={"from_month": "2026-10", "to_month": "2026-11"}).json()[
            "created"
        ]
        == 1
    )
    assert isinstance(client.get("/api/notifications", headers=auth).json(), list)
    trends = client.get("/api/analytics/trends", headers=auth, params={"month": "2026-11", "months": 3}).json()
    assert [m["month"] for m in trends["monthly"]] == ["2026-09", "2026-10", "2026-11"]


def test_transfers_and_excluded_rows_do_not_count(client, auth):
    csv = "Date,Description,Amount\n2026-10-01,Credit card payment ICICI,5000\n2026-10-02,Lunch cafe,200\n"
    upload(client, auth, csv)
    lunch = client.get("/api/transactions", headers=auth, params={"search": "lunch"}).json()["items"][0]
    o = client.get("/api/analytics/overview", headers=auth, params={"month": "2026-10"}).json()
    assert o["expenses"] == 200.0
    client.patch(f"/api/transactions/{lunch['id']}", headers=auth, json={"excluded": True})
    o = client.get("/api/analytics/overview", headers=auth, params={"month": "2026-10"}).json()
    assert o["expenses"] == 0.0


def test_goals(client, auth):
    goal = client.post("/api/goals", headers=auth, json={"name": "Trip", "target_amount": 1000}).json()
    after = client.post(f"/api/goals/{goal['id']}/contributions", headers=auth, json={"amount": 250}).json()
    assert after["saved_amount"] == 250.0
    assert client.post(f"/api/goals/{goal['id']}/contributions", headers=auth, json={"amount": -500}).status_code == 422


def test_ai_endpoints_report_disabled(client, auth):
    assert client.get("/api/ai/status", headers=auth).json()["enabled"] is False
    r = client.post("/api/ai/ask", headers=auth, json={"question": "Where did my money go?"})
    assert r.status_code == 503 and "GEMINI_API_KEY" in r.json()["detail"]


def test_delete_account_cascades(client, auth, db):
    from sqlalchemy import func, select

    from app.models import Category, Transaction

    upload(client, auth)
    assert client.delete("/api/me", headers=auth).status_code == 204
    assert db.scalar(select(func.count()).select_from(Transaction)) == 0
    assert db.scalar(select(func.count()).select_from(Category)) == 0


def _refresh(client):
    return client.post("/api/auth/refresh")


def test_refresh_cookie_is_httponly_and_scoped(client):
    r = client.post("/api/auth/register", json={"email": "c@example.com", "password": "password123", "name": "C"})
    cookie = r.headers["set-cookie"].lower()
    assert "sw_refresh=" in cookie and "httponly" in cookie and "path=/api/auth" in cookie
    assert "samesite=strict" in cookie


def test_refresh_rotates_and_detects_reuse(client):
    register(client)
    old = client.cookies.get("sw_refresh")
    first = _refresh(client)
    assert first.status_code == 200 and first.json()["access_token"]
    new = client.cookies.get("sw_refresh")
    assert new and new != old

    # Replaying the rotated-out token revokes the whole session family...
    client.cookies.set("sw_refresh", old, path="/api/auth")
    assert _refresh(client).status_code == 401
    # ...so even the newest token no longer works.
    client.cookies.set("sw_refresh", new, path="/api/auth")
    assert _refresh(client).status_code == 401


def test_logout_revokes_session(client):
    register(client)
    assert client.post("/api/auth/logout").status_code == 204
    assert _refresh(client).status_code == 401


def test_password_change_signs_out_other_sessions(client):
    headers = register(client)
    other_device = client.cookies.get("sw_refresh")
    assert (
        client.post(
            "/api/me/password",
            headers=headers,
            json={"current_password": "password123", "new_password": "newpassword456"},
        ).status_code
        == 204
    )
    client.cookies.set("sw_refresh", other_device, path="/api/auth")
    assert _refresh(client).status_code == 401
    assert (
        client.post("/api/auth/login", json={"email": "ana@example.com", "password": "newpassword456"}).status_code
        == 200
    )


def test_refresh_without_cookie_is_rejected(client):
    assert _refresh(client).status_code == 401


def test_postgres_urls_get_the_psycopg_driver():
    from app.core.config import Settings

    s = Settings(database_url="postgresql://u:p@ep-x.neon.tech/db?sslmode=require")
    assert s.database_url == "postgresql+psycopg://u:p@ep-x.neon.tech/db?sslmode=require"
    assert Settings(database_url="postgres://u:p@h/db").database_url.startswith("postgresql+psycopg://")
