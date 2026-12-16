"""PDF statement import, using PDFs generated on the fly with fpdf2."""

from fpdf import FPDF

from tests.conftest import upload

ROWS = [
    ("Date", "Narration", "Withdrawal Amt", "Deposit Amt", "Balance"),
    ("05/10/2026", "UPI/BIGBASKET/1234567 grocery order", "1,250.00", "", "48,750.00"),
    ("12/10/2026", "NAMMA METRO TRANSIT", "180.00", "", "48,570.00"),
    ("20/10/2026", "NEFT SALARY ACME TECH", "", "85,000.00", "1,33,570.00"),
]


def make_pdf(rows=ROWS, password=None, pages=1) -> bytes:
    pdf = FPDF()
    pdf.set_font("helvetica", size=8)
    per_page = max(1, (len(rows) - 1) // pages)
    body = rows[1:]
    for p in range(pages):
        pdf.add_page()
        pdf.cell(0, 8, "Statement of account", new_x="LMARGIN", new_y="NEXT")
        with pdf.table() as table:
            for row in [rows[0], *body[p * per_page : (p + 1) * per_page if p < pages - 1 else None]]:
                r = table.row()
                for cell in row:
                    r.cell(cell)
    if password:
        pdf.set_encryption(owner_password="owner-secret", user_password=password)
    return bytes(pdf.output())


def send(client, headers, content: bytes, **form):
    return client.post(
        "/api/imports", headers=headers, files={"file": ("statement.pdf", content, "application/pdf")}, data=form
    )


def test_pdf_statement_imports_with_debit_credit_columns(client, auth):
    body = send(client, auth, make_pdf()).json()
    assert body["imported"] == 3 and body["invalid_rows"] == 0
    items = client.get("/api/transactions", headers=auth, params={"sort": "date", "order": "asc"}).json()["items"]
    assert [t["amount"] for t in items] == [1250.0, 180.0, -85000.0]
    assert items[0]["category"]["name"] == "Groceries"


def test_multi_page_pdf_skips_repeated_headers(client, auth):
    rows = [ROWS[0], *[(f"{d:02d}/11/2026", f"CAFE COFFEE {d}", "100.00", "", "1.00") for d in range(1, 21)]]
    body = send(client, auth, make_pdf(rows, pages=3)).json()
    assert body["imported"] == 20 and body["invalid_rows"] == 0


def test_preview_works_for_pdf(client, auth):
    r = client.post("/api/imports/preview", headers=auth, files={"file": ("s.pdf", make_pdf(), "application/pdf")})
    body = r.json()
    assert r.status_code == 200 and body["row_count"] == 3
    assert body["detected"]["debit"] == "Withdrawal Amt" and body["detected"]["credit"] == "Deposit Amt"


def test_password_protected_pdf(client, auth):
    locked = make_pdf(password="01011990")
    missing = send(client, auth, locked)
    assert missing.status_code == 400 and "password-protected" in missing.json()["detail"]
    wrong = send(client, auth, locked, pdf_password="nope")
    assert wrong.status_code == 400 and "incorrect" in wrong.json()["detail"]
    assert send(client, auth, locked, pdf_password="01011990").json()["imported"] == 3


def test_pdf_without_a_table_is_rejected(client, auth):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    pdf.cell(0, 10, "Just a letter, no transactions here.")
    r = send(client, auth, bytes(pdf.output()))
    assert r.status_code == 400 and "transactions table" in r.json()["detail"]


def test_garbage_pdf_is_rejected(client, auth):
    r = upload(client, auth, "not really a pdf", name="fake.pdf")
    assert r.status_code == 400
