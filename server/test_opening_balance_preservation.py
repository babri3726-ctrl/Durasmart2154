import io
import os
import sqlite3
import tempfile
import openpyxl
import pytest
from server import db, voucher_parser


def _make_closing_only_debtor_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sundry Debtors"
    ws.append(["Particulars", "Closing Balance"])
    ws.append(["SATNAM TRADERS", "1,98,23,056.00 Dr"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_split_with_zero_opening_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sundry Debtors"
    ws.append(["Particulars", "Opening Balance", "", "Closing Balance", ""])
    ws.append(["", "Debit", "Credit", "Debit", "Credit"])
    ws.append(["SATNAM TRADERS", "", "", "19823056", ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_closing_only_debtor_workbook_returns_none_opening_paise():
    raw = _make_closing_only_debtor_xlsx()
    parsed = voucher_parser.parse_debtor_balance_workbook(raw)
    assert parsed["totalBenchmarks"] == 1
    bm = parsed["benchmarks"][0]
    assert bm["partyName"] == "SATNAM TRADERS"
    assert bm["closingPaise"] == 1982305600
    assert bm["openingPaise"] is None


def test_apply_benchmarks_preserves_existing_opening_balance(tmp_path, monkeypatch):
    tmp_db = str(tmp_path / "test_ops.db")
    monkeypatch.setattr(db, "DB_PATH", tmp_db)
    db.init_db()

    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO parties (id, name, state, city, balance_paise, party_type, tally_opening_paise, created_at, updated_at)
            VALUES ('DEBTOR-TEST-SATNAM', 'SATNAM TRADERS', 'Punjab', 'Ludhiana', 1982305600, 'customer', 1675671400, '2026-04-01', '2026-04-01')
            """
        )
        conn.execute(
            """
            INSERT INTO opening_balances (customer_id, as_of, amount_paise, direction, source, created_at)
            VALUES ('DEBTOR-TEST-SATNAM', '2026-04-01', 1675671400, 'debit', 'Import: op.xlsx', '2026-04-01')
            """
        )
        conn.commit()

    # 1. Closing-only debtor balance upload must NOT reset opening balance
    parsed_closing = voucher_parser.parse_debtor_balance_workbook(_make_closing_only_debtor_xlsx())
    db.apply_debtor_balance_benchmarks(parsed_closing)

    # 2. Split-column debtor balance with blank/0 opening cell must ALSO NOT reset non-zero opening balance
    parsed_zero_op = voucher_parser.parse_debtor_balance_workbook(_make_split_with_zero_opening_xlsx())
    db.apply_debtor_balance_benchmarks(parsed_zero_op)

    with db.get_connection() as conn:
        ob = conn.execute(
            "SELECT amount_paise, direction FROM opening_balances WHERE customer_id = 'DEBTOR-TEST-SATNAM' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert ob is not None
        assert ob[0] == 1675671400
        assert ob[1] == "debit"

        party = conn.execute(
            "SELECT tally_opening_paise, tally_closing_paise FROM parties WHERE id = 'DEBTOR-TEST-SATNAM'"
        ).fetchone()
        assert party[0] == 1675671400
        assert party[1] == 1982305600


def test_restore_missing_opening_balances_restores_zeroed_party(tmp_path, monkeypatch):
    tmp_db = str(tmp_path / "test_restore.db")
    monkeypatch.setattr(db, "DB_PATH", tmp_db)
    db.init_db()

    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO parties (id, name, state, city, balance_paise, party_type, tally_opening_paise, created_at, updated_at)
            VALUES ('DEBTOR-TEST-SATNAM', 'SATNAM TRADERS', 'Punjab', 'Ludhiana', 306634200, 'customer', 0, '2026-04-01', '2026-04-01')
            """
        )
        conn.execute(
            """
            INSERT INTO opening_balances (customer_id, as_of, amount_paise, direction, source, created_at)
            VALUES ('DEBTOR-TEST-SATNAM', '2026-04-01', 0, 'debit', 'Trial Balance: 1-Apr-2026', '2026-04-01')
            """
        )
        conn.commit()

    res = db.restore_missing_opening_balances()
    assert res["restoredCount"] >= 1

    with db.get_connection() as conn:
        ob = conn.execute(
            "SELECT amount_paise, direction FROM opening_balances WHERE customer_id = 'DEBTOR-TEST-SATNAM' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert ob is not None
        assert ob[0] == 1675671400
        assert ob[1] == "debit"
