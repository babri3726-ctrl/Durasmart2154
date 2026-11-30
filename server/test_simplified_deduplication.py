import pytest
from server import db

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
