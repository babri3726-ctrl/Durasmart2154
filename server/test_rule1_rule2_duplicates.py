import pytest
import io
import openpyxl
from server import db
from server.voucher_parser import parse_accounting_workbook

@pytest.fixture(autouse=True)
def clean_test_env():
    with db.get_connection() as conn:
        conn.execute("DELETE FROM vouchers WHERE party_name LIKE 'TEST RULE%'")
        conn.execute("DELETE FROM parties WHERE name LIKE 'TEST RULE%'")
        conn.commit()
    yield
    with db.get_connection() as conn:
        conn.execute("DELETE FROM vouchers WHERE party_name LIKE 'TEST RULE%'")
        conn.execute("DELETE FROM parties WHERE name LIKE 'TEST RULE%'")
        conn.commit()


def test_rule_1_intra_file_duplicate_is_read_once():
    """
    Rule 1: If an Excel file has repeated rows with:
    - Same Date
    - Same Voucher Number
    - Same Amount (and same Party)
    The system must only read it once. Any subsequent duplicate row inside that file is ignored.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Day Book"

    ws.append(["Dura Ldh -"])
    ws.append(["Day Book"])
    ws.append(["1-Apr-26 to 31-Jul-26"])
    ws.append(["Date", "Particulars", "", "", "Vch Type", "Vch No.", "Debit Amount", "Credit Amount"])

    # First entry for invoice #5001
    ws.append(["29-Jun-26", "TEST RULE1 STEEL", "", "", "Sales", "5001", 50000, None])
    ws.append([None, "Sales Dura", "", "", None, "", None, "50000.00 Cr"])

    # Repeated duplicate row for same date, same invoice #5001, same amount
    ws.append(["29-Jun-26", "TEST RULE1 STEEL", "", "", "Sales", "5001", 50000, None])
    ws.append([None, "Sales Dura", "", "", None, "", None, "50000.00 Cr"])

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)

    parsed = parse_accounting_workbook(bio.getvalue(), filename="Daybook.xlsx")
    assert len(parsed["vouchers"]) == 1, "Rule 1: Repeated duplicate row inside the same Excel file must only be read once"

    v = parsed["vouchers"][0]
    assert v["voucherNo"] == "5001"
    assert v["partyName"] == "TEST RULE1 STEEL"
    assert v["debitPaise"] == 5000000

    # Save to database
    res = db.save_vouchers_batch(parsed["vouchers"], file_sha="test_rule1_sha")
    assert res["insertedCount"] == 1
    assert res["skippedCount"] == 0

    # Verify directly from database
    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM vouchers WHERE party_name = 'TEST RULE1 STEEL'")
        count = cur.fetchone()[0]
        assert count == 1, "Database must store exactly 1 entry"


def test_rule_2_already_in_panel_do_not_write_again():
    """
    Rule 2: When uploading an Excel file, if any entry is already in the panel,
    do NOT write it again.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Day Book"

    ws.append(["Dura Ldh -"])
    ws.append(["Day Book"])
    ws.append(["1-Apr-26 to 31-Jul-26"])
    ws.append(["Date", "Particulars", "", "", "Vch Type", "Vch No.", "Debit Amount", "Credit Amount"])

    ws.append(["29-Jun-26", "TEST RULE2 STEEL", "", "", "Sales", "7001", 75000, None])
    ws.append([None, "Sales Dura", "", "", None, "", None, "75000.00 Cr"])

    bio = io.BytesIO()
    wb.save(bio)
    excel_bytes = bio.getvalue()

    # 1. First upload: Entry is new, so it must be written into panel
    parsed1 = parse_accounting_workbook(excel_bytes, filename="Daybook.xlsx")
    res1 = db.save_vouchers_batch(parsed1["vouchers"], file_sha="upload_1")
    assert res1["insertedCount"] == 1
    assert res1["skippedCount"] == 0

    # 2. Second upload (re-upload of same file or another file containing invoice #7001):
    # Entry is ALREADY in the panel -> DO NOT WRITE AGAIN!
    parsed2 = parse_accounting_workbook(excel_bytes, filename="Daybook.xlsx")
    res2 = db.save_vouchers_batch(parsed2["vouchers"], file_sha="upload_2")
    assert res2["insertedCount"] == 0, "Rule 2: Already in panel, must not be written again"
    assert res2["skippedCount"] == 1, "Rule 2: Must be skipped"

    # Verify database still has exactly 1 entry, never duplicated
    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM vouchers WHERE party_name = 'TEST RULE2 STEEL'")
        count = cur.fetchone()[0]
        assert count == 1, "Database count must remain 1"


def test_different_vouchers_in_same_file_both_written():
    """
    Distinct vouchers (different voucher numbers) must both be preserved.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Day Book"

    ws.append(["Dura Ldh -"])
    ws.append(["Day Book"])
    ws.append(["1-Apr-26 to 31-Jul-26"])
    ws.append(["Date", "Particulars", "", "", "Vch Type", "Vch No.", "Debit Amount", "Credit Amount"])

    # Invoice 8001
    ws.append(["29-Jun-26", "TEST RULE3 STEEL", "", "", "Sales", "8001", 40000, None])
    ws.append([None, "Sales Dura", "", "", None, "", None, "40000.00 Cr"])

    # Invoice 8002 (different invoice)
    ws.append(["29-Jun-26", "TEST RULE3 STEEL", "", "", "Sales", "8002", 60000, None])
    ws.append([None, "Sales Dura", "", "", None, "", None, "60000.00 Cr"])

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)

    parsed = parse_accounting_workbook(bio.getvalue(), filename="Daybook.xlsx")
    assert len(parsed["vouchers"]) == 2, "Different vouchers must both be parsed"

    res = db.save_vouchers_batch(parsed["vouchers"], file_sha="upload_distinct")
    assert res["insertedCount"] == 2
    assert res["skippedCount"] == 0


def test_startup_deduplication_cleans_existing_duplicates():
    """
    Verify that init_db self-healing purges past duplicate vouchers in SQLite and restores balances.
    """
    with db.get_connection() as conn:
        cur = conn.cursor()
        # Insert a party
        conn.execute("INSERT OR REPLACE INTO parties (id, name, state, balance_paise) VALUES ('TEST-DUP-PARTY', 'TEST DUP PARTY', 'Punjab', 0)")
        # Insert duplicate rows for Voucher 999
        conn.execute("""
            INSERT OR REPLACE INTO vouchers (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, created_at)
            VALUES ('VCH-DUP-1', '999', 'Sales', '2026-05-01', 'TEST DUP PARTY', 'TEST-DUP-PARTY', 1000000, 0, '2026-05-01T00:00:00')
        """)
        conn.execute("""
            INSERT OR REPLACE INTO vouchers (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, created_at)
            VALUES ('VCH-DUP-2', '999', 'Sales', '2026-05-01', 'TEST DUP PARTY', 'TEST-DUP-PARTY', 1000000, 0, '2026-05-01T00:00:00')
        """)
        conn.commit()

        # Both are initially present
        cur.execute("SELECT COUNT(*) FROM vouchers WHERE party_id = 'TEST-DUP-PARTY'")
        assert cur.fetchone()[0] == 2

    # Run init_db which triggers self-healing deduplication
    db.init_db()

    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM vouchers WHERE party_id = 'TEST-DUP-PARTY'")
        assert cur.fetchone()[0] == 1, "Duplicate voucher must be purged on startup"

        cur.execute("SELECT balance_paise FROM parties WHERE id = 'TEST-DUP-PARTY'")
        bal = cur.fetchone()[0]
        assert bal == 1000000, "Party balance must be recomputed accurately based on single voucher"

        # Cleanup
        conn.execute("DELETE FROM vouchers WHERE party_id = 'TEST-DUP-PARTY'")
        conn.execute("DELETE FROM parties WHERE id = 'TEST-DUP-PARTY'")
        conn.commit()
