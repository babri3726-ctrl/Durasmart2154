import os
import shutil
import pytest
from fastapi.testclient import TestClient
from server import db
from server.main import app
from server.voucher_parser import (
    auto_detect_workbook_type,
    is_debtor_balance_workbook,
    is_opening_balance_workbook,
    parse_opening_balance_workbook,
)


def _find_file(*candidates: str) -> str | None:
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def test_auto_detect_all_excel_books():
    """Verify auto_detect_workbook_type accurately classifies every real Excel file type."""
    cases = [
        (["op.xlsx", "data/imports/op.xlsx", "data/trial balance.xlsx"], "trialbalance"),
        (["New Microsoft Excel Worksheet.xlsx", "data/imports/daybook.xlsx"], "daybook"),
        (["data/debtor balance.xlsx", "debtor balance.xlsx", "data/imports/sundry debtor.xlsx"], "debtor_balance"),
        (["data/hdfc.xlsx", "data/imports/hdfc.xlsx"], "hdfc"),
        (["data/yes.xlsx", "data/imports/yes.xlsx"], "yesbank"),
        (["data/cash.xlsx", "data/imports/cash.xlsx"], "cash"),
        (["data/khan cash.xlsx", "data/imports/khan cash.xlsx"], "khancash"),
        (["data/cash gbd.xlsx", "data/imports/cash gbd.xlsx"], "cashgbd"),
        (["data/imports/journal.xlsx"], "journal"),
        (["data/imports/roundoff.xlsx", "data/imports/rounoff.xlsx"], "roundoff"),
        (["data/imports/discount.xlsx"], "discount"),
        (["data/S S Kalra Zira.xlsx", "data/imports/S S Kalra Zira.xlsx"], "customer_ledger"),
    ]
    checked = 0
    for candidates, expected in cases:
        path = _find_file(*candidates)
        if not path:
            continue
        checked += 1
        detected = auto_detect_workbook_type(path)
        assert detected == expected, f"{path}: expected {expected!r}, got {detected!r}"

    assert checked >= 1, "Expected at least one Excel fixture in workspace"


def test_trial_balance_not_misclassified_as_debtor_balance():
    """op.xlsx (Trial Balance) must be detected as opening/trial balance, NOT debtor_balance."""
    op_path = _find_file("op.xlsx", "data/imports/op.xlsx", "data/trial balance.xlsx")
    if not op_path:
        pytest.skip("op.xlsx not present")

    assert is_opening_balance_workbook(op_path) is True
    assert is_debtor_balance_workbook(op_path, filename="op.xlsx") is False

    parsed = parse_opening_balance_workbook(op_path)
    satnam = next((e for e in parsed["entries"] if e["name"].strip().upper() == "SATNAM TRADERS"), None)
    assert satnam is not None, "SATNAM TRADERS opening balance must be parsed from op.xlsx"
    assert satnam["amountPaise"] == 1675671400
    assert satnam["direction"] == "debit"


def test_multi_excel_op_and_daybook_matches_tally(tmp_path):
    """Uploading op.xlsx + New Microsoft Excel Worksheet.xlsx via multi-excel must match Tally exact closing balance."""
    op_path = _find_file("op.xlsx", "data/imports/op.xlsx")
    db_path_xlsx = _find_file("New Microsoft Excel Worksheet.xlsx", "data/imports/New Microsoft Excel Worksheet.xlsx")
    if not op_path or not db_path_xlsx:
        pytest.skip("op.xlsx or New Microsoft Excel Worksheet.xlsx not present")

    orig_db = db.DB_PATH
    test_db = str(tmp_path / "test_multi.db")
    shutil.copy2(orig_db, test_db)
    db.DB_PATH = test_db
    try:
        client = TestClient(app)
        with open(op_path, "rb") as f1, open(db_path_xlsx, "rb") as f2:
            files = [
                ("files", ("op.xlsx", f1.read(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
                ("files", ("New Microsoft Excel Worksheet.xlsx", f2.read(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ]
        res = client.post("/api/v1/imports/multi-excel/apply?clean_existing=true", files=files)
        assert res.status_code == 200
        body = res.json()
        assert body["results"]["trialBalance"]["updatedCount"] >= 300

        debtors_res = client.get("/api/v1/debtors?q=SATNAM+TRADERS&pageSize=20", headers={"X-User-Role": "owner"})
        assert debtors_res.status_code == 200
        satnam = next((d for d in debtors_res.json()["items"] if d["name"].strip().upper() == "SATNAM TRADERS"), None)
        assert satnam is not None
        assert satnam["openingPaise"] == 1675671400
        assert satnam["outstandingPaise"] == 2065138800

        # Re-uploading op.xlsx alone must NOT wipe or alter Debit/Credit vouchers
        with open(op_path, "rb") as f1:
            res_op_only = client.post(
                "/api/v1/imports/multi-excel/apply?clean_existing=true",
                files=[("files", ("op.xlsx", f1.read(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
            )
        assert res_op_only.status_code == 200
        with db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT COUNT(*), COALESCE(SUM(debit_paise),0), COALESCE(SUM(credit_paise),0) FROM vouchers WHERE party_id = ?",
                (satnam["id"],),
            )
            cnt, dr_sum, cr_sum = cur.fetchone()
            assert cnt == 90
            assert dr_sum == 9177906800
            assert cr_sum == 8788439400
    finally:
        db.DB_PATH = orig_db


def test_debtors_endpoint_imports_op_xlsx_as_trial_balance(tmp_path):
    """Uploading op.xlsx on /api/v1/debtors/imports/preview and /apply must import opening balances."""
    op_path = _find_file("op.xlsx", "data/imports/op.xlsx")
    if not op_path:
        pytest.skip("op.xlsx not present")

    orig_db = db.DB_PATH
    test_db = str(tmp_path / "test_debtor_op.db")
    shutil.copy2(orig_db, test_db)
    db.DB_PATH = test_db
    try:
        client = TestClient(app)
        client.post("/api/v1/accounting/reset-balances")
        with open(op_path, "rb") as f:
            raw = f.read()

        prev = client.post("/api/v1/debtors/imports/preview?fileName=op.xlsx", content=raw)
        assert prev.status_code == 200
        assert prev.json()["source"] == "trial-balance"

        app_res = client.post("/api/v1/debtors/imports/apply?fileName=op.xlsx", content=raw)
        assert app_res.status_code == 200
        assert app_res.json()["source"] == "trial-balance"
        assert app_res.json()["snapshotRowCount"] >= 300

        debtors_res = client.get("/api/v1/debtors?q=SATNAM+TRADERS&pageSize=20", headers={"X-User-Role": "owner"})
        satnam = next((d for d in debtors_res.json()["items"] if d["name"].strip().upper() == "SATNAM TRADERS"), None)
        assert satnam is not None
        assert satnam["openingPaise"] == 1675671400
    finally:
        db.DB_PATH = orig_db
