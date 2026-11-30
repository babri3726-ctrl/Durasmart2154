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

def test_rule_1_both_entries_inside_excel_are_written():
    """
    Rule 1: If an Excel file contains 2 entries with the same date, voucher no, and amount,
    BOTH entries must be parsed and written into the panel.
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

    # Second entry for same date, same invoice #5001, same amount
    ws.append(["29-Jun-26", "TEST RULE1 STEEL", "", "", "Sales", "5001", 50000, None])
    ws.append([None, "Sales Dura", "", "", None, "", None, "50000.00 Cr"])

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)

    parsed = parse_accounting_workbook(bio.getvalue(), filename="Daybook.xlsx")
    assert len(parsed["vouchers"]) == 2, "Rule 1: Both entries inside the Excel must be parsed"

    v1, v2 = parsed["vouchers"]
    assert v1["id"] != v2["id"], "Each occurrence must have a unique occurrence-tracked ID"
    assert v1["partyName"] == "TEST RULE1 STEEL"
    assert v2["partyName"] == "TEST RULE1 STEEL"

    # Save to database
    res = db.save_vouchers_batch(parsed["vouchers"], file_sha="test_rule1_sha")
    assert res["insertedCount"] == 2, "Rule 1: Both entries must be written into the panel database"
    assert res["skippedCount"] == 0

    # Verify directly from database
    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM vouchers WHERE party_name = 'TEST RULE1 STEEL'")
        count = cur.fetchone()[0]
        assert count == 2, "Database must have both entries stored"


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

    # 2. Second upload (re-upload of same file or overlapping file):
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
