import pytest
from server import db

@pytest.fixture(autouse=True)
def cleanup_test_vouchers():
    with db.get_connection() as conn:
        conn.execute("DELETE FROM vouchers WHERE id LIKE 'VCH-TEST-%' OR id LIKE 'BNK-TEST-%' OR party_name LIKE '%TEST%'")
        conn.execute("DELETE FROM Master_Balances WHERE party_name LIKE '%TEST%'")
        conn.commit()
    yield
    with db.get_connection() as conn:
        conn.execute("DELETE FROM vouchers WHERE id LIKE 'VCH-TEST-%' OR id LIKE 'BNK-TEST-%' OR party_name LIKE '%TEST%'")
        conn.execute("DELETE FROM Master_Balances WHERE party_name LIKE '%TEST%'")
        conn.commit()

def test_reupload_excel_same_entries_write_once():
    """Rule 1: Uploading the exact same Excel entries twice inserts once, skips second time."""
    vouchers_batch = [
        {
            "id": "VCH-TEST-IDEM-001",
            "voucherNo": "INV-7788",
            "voucherType": "Sales",
            "voucherDate": "2026-05-15",
            "partyName": "DEDUP TEST ENTERPRISES",
            "debitPaise": 2500000,
            "creditPaise": 0,
            "bookSource": "Day Book"
        },
        {
            "id": "VCH-TEST-IDEM-002",
            "voucherNo": "INV-7789",
            "voucherType": "Sales",
            "voucherDate": "2026-05-15",
            "partyName": "DEDUP TEST ENTERPRISES",
            "debitPaise": 3500000,
            "creditPaise": 0,
            "bookSource": "Day Book"
        }
    ]

    # First upload: both should be inserted
    res1 = db.save_vouchers_batch(vouchers_batch, file_sha="sha_test_1")
    assert res1["insertedCount"] == 2
    assert res1["skippedCount"] == 0

    # Second upload: 0 inserted, 2 skipped
    res2 = db.save_vouchers_batch(vouchers_batch, file_sha="sha_test_1")
    assert res2["insertedCount"] == 0
    assert res2["skippedCount"] == 2

def test_partial_excel_only_records_unseen_entries():
    """Rule 1 (Partial): If an entry is in one Excel and not in database, record only that entry."""
    # Seed the first entry
    db.save_vouchers_batch([{
        "id": "VCH-TEST-IDEM-001",
        "voucherNo": "INV-7788",
        "voucherType": "Sales",
        "voucherDate": "2026-05-15",
        "partyName": "DEDUP TEST ENTERPRISES",
        "debitPaise": 2500000,
        "creditPaise": 0,
        "bookSource": "Day Book"
    }], file_sha="sha_test_1")

    # Now upload batch with 1 existing entry and 1 new entry
    new_vouchers_batch = [
        # Existing entry from previous upload
        {
            "id": "VCH-TEST-IDEM-001",
            "voucherNo": "INV-7788",
            "voucherType": "Sales",
            "voucherDate": "2026-05-15",
            "partyName": "DEDUP TEST ENTERPRISES",
            "debitPaise": 2500000,
            "creditPaise": 0,
            "bookSource": "Day Book"
        },
        # Brand new entry
        {
            "id": "VCH-TEST-IDEM-003",
            "voucherNo": "INV-7790",
            "voucherType": "Sales",
            "voucherDate": "2026-05-16",
            "partyName": "DEDUP TEST ENTERPRISES",
            "debitPaise": 1200000,
            "creditPaise": 0,
            "bookSource": "Day Book"
        }
    ]

    res = db.save_vouchers_batch(new_vouchers_batch, file_sha="sha_test_2")
    assert res["insertedCount"] == 1
    assert res["skippedCount"] == 1

def test_cross_ledger_match_same_amount_date_voucher_name():
    """Rule 2: If another ledger already recorded entry with same amount, date, voucher name, daybook entry is not recorded."""
    # 1. Specialized bank book records a receipt
    bank_voucher = [
        {
            "id": "BNK-TEST-001",
            "voucherNo": "YES-9988",
            "voucherType": "Receipt",
            "voucherDate": "2026-06-20",
            "partyName": "CROSS LEDGER TEST CO",
            "debitPaise": 0,
            "creditPaise": 5000000,
            "bookSource": "Yes Bank Book",
            "narration": "To YES BANK"
        }
    ]
    res_bank = db.save_vouchers_batch(bank_voucher, file_sha="bank_sha")
    assert res_bank["insertedCount"] == 1

    # 2. Daybook contains the same transaction (same date, amount, party, receipt)
    daybook_voucher = [
        {
            "id": "VCH-DB-TEST-001",
            "voucherNo": "DB-45678",
            "voucherType": "Receipt",
            "voucherDate": "2026-06-20",
            "partyName": "CROSS LEDGER TEST CO",
            "debitPaise": 0,
            "creditPaise": 5000000,
            "bookSource": "Day Book",
            "narration": "Receipt from party"
        }
    ]
    res_db = db.save_vouchers_batch(daybook_voucher, file_sha="daybook_sha")
    # Must be skipped because it is already recorded from Yes Bank Book!
    assert res_db["insertedCount"] == 0
    assert res_db["skippedCount"] == 1

def test_should_skip_voucher_two_tier():
    """Verify strict 2-tier deduplication helper function."""
    with db.get_connection() as conn:
        cur = conn.cursor()
        # 1. Insert a test entry with voucher_no and verify match
        cur.execute("""
            INSERT OR REPLACE INTO vouchers 
            (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, created_at)
            VALUES ('VCH-WITH-NO-1', 'INV-7788', 'Sales', '2026-05-15', 'TEST VNO CO', 'TEST-PARTY-VNO', 2500000, 0, '2026-11-30')
        """)
        conn.commit()

        skip_with_vno = db.should_skip_voucher(
            cur,
            party_id="TEST-PARTY-VNO",
            vch_date="2026-05-15",
            vch_no="INV-7788",
            debit_paise=2500000,
            credit_paise=0,
            vch_type="Sales"
        )
        assert skip_with_vno is True

        # 2. Test when voucher_no is None/empty -> matches Date + Amount + Type
        # Insert a test entry with empty voucher_no
        cur.execute("""
            INSERT OR REPLACE INTO vouchers 
            (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, created_at)
            VALUES ('VCH-EMPTY-NO-1', '', 'Journal', '2026-07-31', 'TEST EMPTY CO', 'TEST-PARTY-EMPTY', 0, 15000000, '2026-11-30')
        """)
        conn.commit()

        # Should skip because Date + Amount + Type match even without voucher_no!
        skip_without_vno = db.should_skip_voucher(
            cur,
            party_id="TEST-PARTY-EMPTY",
            vch_date="2026-07-31",
            vch_no="",
            debit_paise=0,
            credit_paise=15000000,
            vch_type="Journal"
        )
        assert skip_without_vno is True

def test_validate_and_balance_check():
    """Verify double-entry balance check rejects unbalanced batches."""
    from server.main import validate_and_balance_check
    
    # Balanced batch: 1000 Debit, 1000 Credit
    balanced_vouchers = [
        {"debitPaise": 100000, "creditPaise": 0},
        {"debitPaise": 0, "creditPaise": 100000}
    ]
    res = validate_and_balance_check(balanced_vouchers)
    assert res["balanced"] is True

    # Unbalanced batch: raises ValueError
    unbalanced_vouchers = [
        {"debitPaise": 100000, "creditPaise": 0},
        {"debitPaise": 0, "creditPaise": 50000}
    ]
    with pytest.raises(ValueError, match="Double-Entry Validation Failed"):
        validate_and_balance_check(unbalanced_vouchers)


def test_unbalanced_journal_raises_value_error():
    """Test 1: Test that an unbalanced Journal file (Debits != Credits) raises ValueError in validate_and_balance_check."""
    from server.main import validate_and_balance_check
    
    unbalanced_journal = [
        {"voucherType": "Journal", "debitPaise": 5000000, "creditPaise": 0},
        {"voucherType": "Journal", "debitPaise": 0, "creditPaise": 4500000}
    ]
    with pytest.raises(ValueError, match="Double-Entry Validation Failed"):
        validate_and_balance_check(unbalanced_journal)


def test_upload_csv_file_returns_400():
    """Test 2: Test that uploading a .csv file returns the 400 error."""
    from fastapi.testclient import TestClient
    from server.main import app

    client = TestClient(app)
    csv_bytes = b"Date,Particulars,Debit,Credit\n2026-05-15,Test Party,1000,0\n"
    res = client.post(
        "/api/v1/imports/multi-excel/apply",
        files=[("files", ("test_upload.csv", csv_bytes, "text/csv"))]
    )
    assert res.status_code == 400
    assert "Unsupported file format" in res.json()["detail"]


def test_master_balances_upsert_updates_existing_debtor():
    """Test 3: Test that the UPSERT logic correctly updates an existing debtor's balance without throwing a unique constraint error."""
    party = "TEST UPSERT DEBTOR PVT LTD"

    # 1. Initial insert
    row1 = db.upsert_master_balance(
        party_name=party,
        opening_balance_dr_paise=1500000,
        opening_balance_cr_paise=0,
        tally_closing_balance_paise=2000000,
        reconciliation_status="unverified"
    )
    assert row1["party_name"] == party
    assert row1["opening_balance_dr_paise"] == 1500000
    assert row1["tally_closing_balance_paise"] == 2000000
    assert row1["reconciliation_status"] == "unverified"

    # 2. Re-import / UPSERT with new closing balance and verified status
    row2 = db.upsert_master_balance(
        party_name=party,
        opening_balance_dr_paise=1500000,
        opening_balance_cr_paise=0,
        tally_closing_balance_paise=3500000,
        reconciliation_status="verified"
    )
    # Must update the existing row without throwing SQLite UNIQUE constraint error
    assert row2["id"] == row1["id"]
    assert row2["party_name"] == party
    assert row2["tally_closing_balance_paise"] == 3500000
    assert row2["reconciliation_status"] == "verified"


def test_credit_note_and_journal_cross_book_equivalence_deduplication():
    """
    Test that when an adjustment voucher is recorded as Credit Note in customer ledger
    and as Journal in Daybook with the same date, voucher number, and amount,
    the deduplication engine recognizes them as the same transaction and keeps Credit Note.
    """
    vouchers = [
        {
            "id": "VCH-TEST-CN-001",
            "voucherNo": "CN/26-27/679",
            "voucherType": "Credit Note",
            "voucherDate": "2026-06-08",
            "partyName": "DEDUP TEST ENTERPRISES",
            "debitPaise": 0,
            "creditPaise": 3548300,
            "bookSource": "Customer Ledger: DEDUP TEST ENTERPRISES",
            "narration": "By Sales Dura"
        },
        {
            "id": "VCH-TEST-JV-001",
            "voucherNo": "CN/26-27/679",
            "voucherType": "Journal",
            "voucherDate": "2026-06-08",
            "partyName": "DEDUP TEST ENTERPRISES",
            "debitPaise": 0,
            "creditPaise": 3548300,
            "bookSource": "Day Book",
            "narration": "By Sales Dura"
        }
    ]

    deduped = db.deduplicate_vouchers_for_party(vouchers)
    assert len(deduped) == 1
    assert deduped[0]["id"] == "VCH-TEST-CN-001"
    assert deduped[0]["voucherType"] == "Credit Note"


def test_trial_balance_opening_balance_import_and_sync():
    """Verify that uploading trial balance / debtor balance imports opening balance into opening_balances and parties."""
    import os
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

def test_distinct_discount_vouchers_with_rates_not_dropped():
    """Distinct Tally discount entries on the same date with the same amount (e.g. QD and TD) must both be kept."""
    vchs = [
        {
            "id": "VCH-TEST-DISC-001",
            "voucher_no": "AUG QD ST 108234@.75",
            "voucher_type": "Journal",
            "voucher_date": "2026-08-31",
            "debit_paise": 0,
            "credit_paise": 8117600,
            "narration": "Discount",
            "book_source": "Discount"
        },
        {
            "id": "VCH-TEST-DISC-002",
            "voucher_no": "AUG TD ST 108234@.75",
            "voucher_type": "Journal",
            "voucher_date": "2026-08-31",
            "debit_paise": 0,
            "credit_paise": 8117600,
            "narration": "Discount",
            "book_source": "Discount"
        }
    ]
    deduped = db.deduplicate_vouchers_for_party(vchs)
    assert len(deduped) == 2, "Both QD and TD discount vouchers must be retained!"
    total_credit = sum(v["credit_paise"] for v in deduped)
    assert total_credit == 16235200, "Both 81,176 credits must be preserved"

def test_upload_daybook_after_authoritative_ledger_preserves_verified_status():
    """When a party is verified via authoritative ledger, uploading subsequent daybook entries preserves verified status."""
    test_pid = "DEBTOR-TEST-AUTH-001"
    with db.get_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO parties 
            (id, name, state, balance_paise, tally_closing_paise, tally_status, tally_diff_paise, has_authoritative_ledger, party_type)
            VALUES (?, ?, 'Punjab', ?, ?, 'verified', 0, 1, 'customer')
        """, (test_pid, "TEST AUTHORITATIVE PARTY", 10000000, 10000000))
        conn.execute("""
            INSERT OR REPLACE INTO opening_balances (customer_id, amount_paise, direction, source, as_of, created_at)
            VALUES (?, 10000000, 'debit', 'trial balance', '2026-04-01', '2026-04-01T00:00:00')
        """, (test_pid,))
        conn.commit()

    # Daybook upload containing a new sale for this party
    daybook_batch = [{
        "id": "VCH-TEST-DB-NEW-001",
        "voucherNo": "DB-9901",
        "voucherType": "Sales",
        "voucherDate": "2026-11-28",
        "partyName": "TEST AUTHORITATIVE PARTY",
        "partyId": test_pid,
        "debitPaise": 500000,
        "creditPaise": 0,
        "bookSource": "Day Book"
    }]
    res = db.save_vouchers_batch(daybook_batch, file_sha="test_sha_auth_db")
    assert res["insertedCount"] == 1

    # Re-verify party status is STILL 'verified' and diff is 0
    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT balance_paise, tally_closing_paise, tally_status, tally_diff_paise, has_authoritative_ledger FROM parties WHERE id = ?", (test_pid,))
        p = cur.fetchone()
        assert p["has_authoritative_ledger"] == 1
        assert p["tally_status"] == "verified", "Party with authoritative ledger must stay verified after Day Book upload!"
        assert p["tally_diff_paise"] == 0
        assert p["balance_paise"] == 10500000
        assert p["tally_closing_paise"] == 10500000






