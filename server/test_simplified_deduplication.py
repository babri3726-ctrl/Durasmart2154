import pytest
import sqlite3
import os
import time
from server import db
from datetime import datetime
from openpyxl.utils.exceptions import InvalidFileException

@pytest.fixture(autouse=True)
def clean_test_data():
    with db.get_connection() as conn:
        conn.execute("DELETE FROM vouchers WHERE id LIKE 'VCH-IDEM-%' OR id LIKE 'VCH-PART-%'")
        conn.execute("DELETE FROM parties WHERE name IN ('ACME CORP', 'DELTA ENTERPRISES', 'UPSERT TEST TRADERS')")
        conn.commit()
    yield
    with db.get_connection() as conn:
        conn.execute("DELETE FROM vouchers WHERE id LIKE 'VCH-IDEM-%' OR id LIKE 'VCH-PART-%'")
        conn.execute("DELETE FROM parties WHERE name IN ('ACME CORP', 'DELTA ENTERPRISES', 'UPSERT TEST TRADERS')")
        conn.commit()

def test_reupload_excel_same_entries_write_once():
    """Writing identical file/voucher twice results in 0 extra rows (idempotent write)."""
    vouchers = [
        {
            "id": "VCH-IDEM-001",
            "voucherNo": "SALE-001",
            "voucherType": "Sales",
            "voucherDate": "2026-05-01",
            "partyName": "ACME CORP",
            "debitPaise": 100000,
            "creditPaise": 0,
            "narration": "First test sale",
            "bookSource": "Sales Book"
        },
        {
            "id": "VCH-IDEM-002",
            "voucherNo": "RCPT-001",
            "voucherType": "Receipt",
            "voucherDate": "2026-05-02",
            "partyName": "ACME CORP",
            "debitPaise": 0,
            "creditPaise": 50000,
            "narration": "First test receipt",
            "bookSource": "Bank Book"
        }
    ]

    # First write
    res1 = db.save_vouchers_batch(vouchers, file_sha="dummy_sha_123")
    assert res1["insertedCount"] == 2
    assert res1["skippedCount"] == 0

    # Second write of exact same vouchers
    res2 = db.save_vouchers_batch(vouchers, file_sha="dummy_sha_123")
    assert res2["insertedCount"] == 0
    assert res2["skippedCount"] == 2


def test_partial_excel_only_records_unseen_entries():
    """Uploading a partially updated file only inserts new rows."""
    initial_batch = [
        {
            "id": "VCH-PART-001",
            "voucherNo": "INV-101",
            "voucherType": "Sales",
            "voucherDate": "2026-05-10",
            "partyName": "DELTA ENTERPRISES",
            "debitPaise": 200000,
            "creditPaise": 0,
            "bookSource": "Sales Book"
        }
    ]
    res1 = db.save_vouchers_batch(initial_batch, file_sha="sha_part_1")
    assert res1["insertedCount"] == 1

    partial_updated_batch = [
        {
            "id": "VCH-PART-001",
            "voucherNo": "INV-101",
            "voucherType": "Sales",
            "voucherDate": "2026-05-10",
            "partyName": "DELTA ENTERPRISES",
            "debitPaise": 200000,
            "creditPaise": 0,
            "bookSource": "Sales Book"
        },
        {
            "id": "VCH-PART-002",
            "voucherNo": "INV-102",
            "voucherType": "Sales",
            "voucherDate": "2026-05-11",
            "partyName": "DELTA ENTERPRISES",
            "debitPaise": 300000,
            "creditPaise": 0,
            "bookSource": "Sales Book"
        }
    ]
    res2 = db.save_vouchers_batch(partial_updated_batch, file_sha="sha_part_2")
    assert res2["insertedCount"] == 1
    assert res2["skippedCount"] == 1


def test_upload_csv_file_rejected():
    """System requires .xlsx only and rejects CSV or non-excel files."""
    from server.voucher_parser import parse_accounting_workbook
    with pytest.raises((ValueError, InvalidFileException)):
        parse_accounting_workbook("test_file.csv")


def test_master_balances_upsert_updates_existing_debtor():
    """Benchmarked Tally debtor balances upsert gracefully into database."""
    with db.get_connection() as conn:
        conn.execute("INSERT OR REPLACE INTO parties (id, name, state, party_type) VALUES ('TEST-UPSERT-P1', 'UPSERT TEST TRADERS', 'Punjab', 'customer')")
        conn.commit()

    benchmarks_payload = {
        "fileSha256": "dummy_tb_sha",
        "asOfDate": "2026-04-01",
        "totalBenchmarks": 1,
        "benchmarks": [
            {
                "partyName": "UPSERT TEST TRADERS",
                "openingPaise": 500000,
                "closingPaise": 800000,
                "rawOpening": 5000.0,
                "rawClosing": 8000.0
            }
        ]
    }
    res = db.apply_debtor_balance_benchmarks(benchmarks_payload)
    assert res["matchedCount"] == 1

    # Verify directly from DB
    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT tally_opening_paise, tally_closing_paise FROM parties WHERE name = 'UPSERT TEST TRADERS'")
        row = cur.fetchone()
        assert row is not None
        assert row["tally_opening_paise"] == 500000
        assert row["tally_closing_paise"] == 800000


def test_trial_balance_opening_balance_import_and_sync():
    """Verify that uploading trial balance / debtor balance imports opening balance into opening_balances and parties."""
    from server.voucher_parser import parse_debtor_balance_workbook
    tb_path = "trial balance.xlsx"
    if not os.path.exists(tb_path):
        tb_path = os.path.join("data", "trial balance.xlsx")
    if not os.path.exists(tb_path):
        pytest.skip("trial balance.xlsx not found")

    with open(tb_path, "rb") as f:
        content = f.read()

    parsed = parse_debtor_balance_workbook(content)
    assert parsed["totalBenchmarks"] > 0

    res = db.apply_debtor_balance_benchmarks(parsed)
    assert res["matchedCount"] > 0

    # Verify Satnam Traders opening balance is 1675671400 paise
    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, name, tally_opening_paise, tally_closing_paise FROM parties WHERE name LIKE '%SATNAM TRADERS%'")
        p = cur.fetchone()
        assert p is not None
        assert p["tally_opening_paise"] == 1675671400
        assert p["tally_closing_paise"] == 2065138800

        cur.execute("SELECT amount_paise, direction FROM opening_balances WHERE customer_id = ?", (p["id"],))
        ob = cur.fetchone()
        assert ob is not None
        assert ob["amount_paise"] == 1675671400
        assert ob["direction"] == "debit"

    # Verify load_all_persisted_state reflects opening balance
    st = db.load_all_persisted_state()
    satnam = [d for d in st["debtors"] if "SATNAM TRADERS" in d["name"]]
    assert len(satnam) > 0
    assert satnam[0]["openingPaise"] == 1675671400
    assert satnam[0]["openingBalance"] == 16756714.0
