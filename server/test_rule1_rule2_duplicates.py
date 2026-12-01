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


def test_zero_balance_clears_tally_benchmarks_and_prevents_double_balance(tmp_path):
    """
    Verify that clean_accounting_balances() clears vouchers, opening_balances,
    tally_opening_paise, and tally_closing_paise, so re-uploading a Day Book
    does NOT double or carry over stale opening balances.
    """
    import shutil
    orig_db = db.DB_PATH
    test_db = str(tmp_path / "test_zero_reset.db")
    shutil.copy2(orig_db, test_db)
    db.DB_PATH = test_db
    try:
        with db.get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO parties
                (id, name, state, balance_paise, tally_opening_paise, tally_closing_paise, tally_status)
                VALUES ('TEST-ZERO-1', 'TEST RULE ZERO STEEL', 'Punjab', 5000000, 2000000, 5000000, 'verified')
                """
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO vouchers
                (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, created_at)
                VALUES ('VCH-Z-1', '101', 'Sales', '2026-04-10', 'TEST RULE ZERO STEEL', 'TEST-ZERO-1', 3000000, 0, '2026-04-10T00:00:00')
                """
            )
            conn.commit()

        # Zero all balances
        res_clean = db.clean_accounting_balances()
        assert res_clean["vouchersPurged"] >= 1

        # Verify tally_opening_paise and tally_closing_paise are cleared
        persisted = db.load_all_persisted_state()
        party_row = next((d for d in persisted["debtors"] if d["id"] == "TEST-ZERO-1"), None)
        assert party_row is not None
        assert party_row["balance"] == 0.0
        assert party_row["openingPaise"] == 0
        assert party_row["tallyClosingPaise"] is None

        # Upload Daybook with 1 Sales voucher of Rs 30,000
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Day Book"
        ws.append(["Dura Ldh -"])
        ws.append(["Day Book"])
        ws.append(["1-Apr-26 to 31-Jul-26"])
        ws.append(["Date", "Particulars", "", "", "Vch Type", "Vch No.", "Debit Amount", "Credit Amount"])
        ws.append(["10-Apr-26", "TEST RULE ZERO STEEL", "", "", "Sales", "101", 30000, None])
        ws.append([None, "Sales Dura", "", "", None, "", None, "30000.00 Cr"])

        bio = io.BytesIO()
        wb.save(bio)
        excel_bytes = bio.getvalue()

        parsed = parse_accounting_workbook(excel_bytes, filename="Daybook.xlsx")
        res1 = db.save_vouchers_batch(parsed["vouchers"], file_sha="z1")
        assert res1["insertedCount"] == 1

        # Re-upload same Daybook -> 0 inserted, 1 skipped
        res2 = db.save_vouchers_batch(parsed["vouchers"], file_sha="z2")
        assert res2["insertedCount"] == 0
        assert res2["skippedCount"] == 1

        # Balance must be exactly Rs 30,000 (3000000 paise), NOT 50,000 or 60,000
        persisted_after = db.load_all_persisted_state()
        party_after = next((d for d in persisted_after["debtors"] if d["id"] == "TEST-ZERO-1"), None)
        assert party_after["outstandingPaise"] == 3000000
        assert party_after["balance"] == 30000.0
    finally:
        db.DB_PATH = orig_db


def test_individual_ledger_only_imports_missing_entries(tmp_path):
    """
    Uploading an individual customer ledger must ONLY import entries not already present
    in the panel database (skipping existing Day Book / Bank entries).
    """
    import shutil
    from fastapi.testclient import TestClient
    from server.main import app

    orig_db = db.DB_PATH
    test_db = str(tmp_path / "test_indiv_ledger.db")
    shutil.copy2(orig_db, test_db)
    db.DB_PATH = test_db
    try:
        client = TestClient(app)
        with db.get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO parties (id, name, state, balance_paise) VALUES ('TEST-INDIV-1', 'TEST RULE INDIV STEEL', 'Punjab', 5000000)"
            )
            # Pre-existing entries from Day Book: Sales #101 (Rs 50,000) and Receipt #55 (Rs 10,000)
            conn.execute(
                """
                INSERT OR REPLACE INTO vouchers
                (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, created_at)
                VALUES ('VCH-EX-101', '101', 'Sales', '2026-04-01', 'TEST RULE INDIV STEEL', 'TEST-INDIV-1', 5000000, 0, 'Day Book', '2026-04-01T00:00:00')
                """
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO vouchers
                (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, created_at)
                VALUES ('VCH-EX-55', '55', 'Receipt', '2026-04-02', 'TEST RULE INDIV STEEL', 'TEST-INDIV-1', 0, 1000000, 'Day Book', '2026-04-02T00:00:00')
                """
            )
            conn.commit()

        # Build an individual Customer Ledger Excel containing:
        # 1. Sales #101 (Rs 50,000) -> ALREADY IN PANEL (must be skipped)
        # 2. Receipt with blank vch_no on 2026-04-02 (Rs 10,000) -> ALREADY IN PANEL (must be skipped)
        # 3. Sales #102 (Rs 25,000) -> NEW (must be imported!)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Ledger"
        ws.append(["Dura Ldh -"])
        ws.append(["TEST RULE INDIV STEEL"])
        ws.append(["Ledger Account"])
        ws.append(["1-Apr-26 to 30-Nov-26"])
        ws.append(["Date", "Particulars", "Vch Type", "Vch No.", "Debit", "Credit"])
        ws.append(["01-Apr-26", "To Sales Dura", "Sales", "101", 50000, None])
        ws.append(["02-Apr-26", "By KHAN CASH", "Receipt", "", None, 10000])
        ws.append(["05-Apr-26", "To Sales Dura", "Sales", "102", 25000, None])

        bio = io.BytesIO()
        wb.save(bio)
        ledger_bytes = bio.getvalue()

        # Test via /api/v1/debtors/{id}/upload-ledger
        res = client.post(
            "/api/v1/debtors/TEST-INDIV-1/upload-ledger",
            files={"file": ("indiv_ledger.xlsx", ledger_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["insertedCount"] == 1, f"Expected only 1 new entry imported, got {body}"
        assert body["skippedCount"] == 2, f"Expected 2 existing entries skipped, got {body}"

        # Total vouchers for party must be 3 (50k + 25k - 10k = 65k)
        with db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*), COALESCE(SUM(debit_paise),0), COALESCE(SUM(credit_paise),0) FROM vouchers WHERE party_id = 'TEST-INDIV-1'")
            cnt, dr_sum, cr_sum = cur.fetchone()
            assert cnt == 3
            assert dr_sum == 7500000
            assert cr_sum == 1000000
            cur.execute("SELECT balance_paise FROM parties WHERE id = 'TEST-INDIV-1'")
            assert cur.fetchone()[0] == 6500000

        # Re-upload same individual ledger -> 0 inserted, 3 skipped
        res2 = client.post(
            "/api/v1/debtors/TEST-INDIV-1/upload-ledger",
            files={"file": ("indiv_ledger.xlsx", ledger_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert res2.status_code == 200
        assert res2.json()["insertedCount"] == 0
        assert res2.json()["skippedCount"] == 3
    finally:
        db.DB_PATH = orig_db


def test_individual_ledger_preserves_legitimate_same_vno_rows_and_survives_restart(tmp_path):
    """
    Regression test for N.K.Timber (DEBTOR-TALLY-NKTIMBER-EA87):
    An individual Tally Customer Ledger may legitimately contain two separate vouchers
    on the same date with the same Vch No. and amount (e.g., two Credit Notes 'QD/25-26/4398'
    for Rs 9,461 each). Uploading via /upload-ledger must import the missing occurrence,
    skip both on re-upload, and preserve both across init_db() restarts.
    """
    import shutil
    from fastapi.testclient import TestClient
    from server.main import app

    orig_db = db.DB_PATH
    test_db = str(tmp_path / "test_indiv_same_vno.db")
    shutil.copy2(orig_db, test_db)
    db.DB_PATH = test_db
    try:
        client = TestClient(app)
        with db.get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO parties (id, name, state, balance_paise, tally_closing_paise, tally_status, tally_diff_paise)
                VALUES ('TEST-INDIV-SAMEVNO', 'TEST RULE SAMEVNO', 'Punjab', 1000000, 53900, 'mismatch', 946100)
                """
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO vouchers
                (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, created_at)
                VALUES ('VCH-EX-CN1', 'QD/25-26/4398', 'Credit Note', '2026-04-17', 'TEST RULE SAMEVNO', 'TEST-INDIV-SAMEVNO', 0, 946100, 'Day Book', '2026-04-17T00:00:00')
                """
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO vouchers
                (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, created_at)
                VALUES ('VCH-EX-SL1', '129', 'Sales', '2026-04-09', 'TEST RULE SAMEVNO', 'TEST-INDIV-SAMEVNO', 1946100, 0, 'Day Book', '2026-04-09T00:00:00')
                """
            )
            conn.commit()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Ledger"
        ws.append(["Dura Ldh -"])
        ws.append(["TEST RULE SAMEVNO"])
        ws.append(["Ledger Account"])
        ws.append(["1-Apr-26 to 1-Dec-26"])
        ws.append(["Date", "Particulars", "", "Vch Type", "Vch No.", "Debit", "Credit"])
        ws.append(["09-Apr-26", "To", "Sales Dura", "Sales", "129", 19461, None])
        ws.append(["17-Apr-26", "By", "Sales Dura", "Credit Note", "QD/25-26/4398", None, 9461])
        ws.append(["17-Apr-26", "By", "Sales Dura", "Credit Note", "QD/25-26/4398", None, 9461])

        bio = io.BytesIO()
        wb.save(bio)
        ledger_bytes = bio.getvalue()

        res1 = client.post(
            "/api/v1/debtors/TEST-INDIV-SAMEVNO/upload-ledger",
            files={"file": ("same_vno.xlsx", ledger_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert res1.status_code == 200
        b1 = res1.json()
        assert b1["insertedCount"] == 1
        assert b1["skippedCount"] == 2
        assert b1["newBalancePaise"] == 53900
        assert b1["tallyStatus"] == "verified"
        assert b1["tallyDiffPaise"] == 0

        # Re-upload -> 0 inserted, 3 skipped
        res2 = client.post(
            "/api/v1/debtors/TEST-INDIV-SAMEVNO/upload-ledger",
            files={"file": ("same_vno.xlsx", ledger_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert res2.status_code == 200
        assert res2.json()["insertedCount"] == 0
        assert res2.json()["skippedCount"] == 3

        # Simulate server restart -> both Credit Notes must survive
        db.init_db()
        with db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM vouchers WHERE party_id = 'TEST-INDIV-SAMEVNO'")
            assert cur.fetchone()[0] == 3
            cur.execute("SELECT balance_paise, tally_status, tally_diff_paise FROM parties WHERE id = 'TEST-INDIV-SAMEVNO'")
            bal, t_status, t_diff = cur.fetchone()
            assert bal == 53900
            assert t_status == "verified"
            assert t_diff == 0
    finally:
        db.DB_PATH = orig_db
