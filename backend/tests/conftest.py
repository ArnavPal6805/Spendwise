import os
import tempfile

_db_dir = tempfile.mkdtemp(prefix="spendwise-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_db_dir}/test.db"
os.environ["ENVIRONMENT"] = "test"
os.environ["GEMINI_API_KEY"] = ""
os.environ.pop("REDIS_URL", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.cache import reset_local_rate_limits  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE_CSV = (
    "Date,Description,Amount,Account\n"
    "2026-10-05,TEST - Grocery Market,1250.00,Card A\n"
    "2026-10-12,UPI/METRO TRANSIT/88812345,180.00,Card A\n"
    "2026-10-20,Salary Deposit ACME,-12000.00,Card A\n"
    "2026-10-21,Mystery Vendor 42,300.00,Card A\n"
)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.create_all(engine)
    reset_local_rate_limits()
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    return TestClient(app)


def register(client, email="ana@example.com", password="password123", currency="INR"):
    r = client.post(
        "/api/auth/register", json={"email": email, "password": password, "name": "Ana", "currency": currency}
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return register(client)


def upload(client, headers, content=SAMPLE_CSV, name="statement.csv", **form):
    return client.post("/api/imports", headers=headers, files={"file": (name, content.encode(), "text/csv")}, data=form)
