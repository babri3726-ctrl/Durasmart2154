from server import db


def test_save_vouchers_batch_upgrades_synthetic_daybook_voucher_instead_of_duplicating(tmp_path, monkeypatch):
    tmp_db = str(tmp_path / "test_dedup.db")
    monkeypatch.setattr(db, "DB_PATH", tmp_db)
    db.init_db()

    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO parties (id, name, state, city, balance_paise, party_type, created_at, updated_at)
            VALUES ('DEBTOR-TALLY-JYOTISTE-4678', 'Jyoti Steel Raj Pura', 'Punjab', 'Rajpura', 0, 'customer', '2026-04-01', '2026-04-01')
            """
        )
        conn.commit()

    # 1. First upload has synthetic voucher_no 'DB-247'
    res1 = db.save_vouchers_batch([
        {
            "id": "VCH-SYNTH-1",
            "voucherNo": "DB-247",
            "voucherType": "Payment",
            "voucherDate": "2026-11-27",
            "partyName": "Jyoti Steel Raj Pura",
            "partyId": "DEBTOR-TALLY-JYOTISTE-4678",
            "debitPaise": 112402100,
            "creditPaise": 0,
            "bookSource": "Day Book",
        }
    ])
    assert res1["insertedCount"] == 1

    # 2. Second Day Book upload has real voucher_no '2324' for the same transaction
    res2 = db.save_vouchers_batch([
        {
            "id": "VCH-REAL-1",
            "voucherNo": "2324",
            "voucherType": "Payment",
            "voucherDate": "2026-11-27",
            "partyName": "Jyoti Steel Raj Pura",
            "partyId": "DEBTOR-TALLY-JYOTISTE-4678",
            "debitPaise": 112402100,
            "creditPaise": 0,
            "bookSource": "Day Book",
        }
    ])
    assert res2["insertedCount"] == 0

    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT voucher_no, debit_paise FROM vouchers WHERE party_id = 'DEBTOR-TALLY-JYOTISTE-4678'"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "2324"
        assert rows[0][1] == 112402100

        bal = conn.execute(
            "SELECT balance_paise FROM parties WHERE id = 'DEBTOR-TALLY-JYOTISTE-4678'"
        ).fetchone()[0]
        assert bal == 112402100


def test_deduplicate_synthetic_vouchers_removes_existing_db_duplicates(tmp_path, monkeypatch):
    tmp_db = str(tmp_path / "test_dedup_existing.db")
    monkeypatch.setattr(db, "DB_PATH", tmp_db)
    db.init_db()

    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO parties (id, name, state, city, balance_paise, party_type, tally_closing_paise, created_at, updated_at)
            VALUES ('DEBTOR-TALLY-DHARAMPA-F0EC', 'Dharam Pal I (78818)', 'Punjab', 'Ludhiana', 16000000, 'customer', 8000000, '2026-04-01', '2026-04-01')
            """
        )
        conn.execute(
            """
            INSERT INTO vouchers (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, file_sha256, created_at)
            VALUES ('VCH-1', 'DB-237', 'Payment', '2026-11-27', 'Dharam Pal I (78818)', 'DEBTOR-TALLY-DHARAMPA-F0EC', 8000000, 0, 'Day Book', 'sha1', '2026-11-27')
            """
        )
        conn.execute(
            """
            INSERT INTO vouchers (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, file_sha256, created_at)
            VALUES ('VCH-2', '2319', 'Payment', '2026-11-27', 'Dharam Pal I (78818)', 'DEBTOR-TALLY-DHARAMPA-F0EC', 8000000, 0, 'Day Book', 'sha2', '2026-11-28')
            """
        )
        conn.commit()

    res = db.deduplicate_synthetic_vouchers()
    assert res["removedCount"] == 1
    assert res["affectedPartiesCount"] == 1

    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT voucher_no FROM vouchers WHERE party_id = 'DEBTOR-TALLY-DHARAMPA-F0EC'"
        ).fetchall()
        assert [r[0] for r in rows] == ["2319"]
        bal = conn.execute(
            "SELECT balance_paise, tally_status FROM parties WHERE id = 'DEBTOR-TALLY-DHARAMPA-F0EC'"
        ).fetchone()
        assert bal[0] == 8000000
        assert bal[1] == "verified"


def test_party_ledger_stops_at_closing_balance_and_skips_excel_errors(tmp_path, monkeypatch):
    import io
    import openpyxl
    from server import voucher_parser

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Dura Ldh -"])
    ws.append(["Vinay Bti"])
    ws.append(["Ledger Account"])
    ws.append(["Date", "Particulars", None, "Vch Type", "Vch No.", "Debit", "Credit"])
    ws.append(["2026-04-01", "To", "Opening Balance", None, None, 377456, None])
    ws.append(["2026-11-27", "To", "Hdfc Dura", "Payment", "shimpy", 180000, None])
    ws.append(["#VALUE!", None, None, None, None, None, 11033081])
    ws.append([None, "By", "Closing Balance", None, None, None, 557456])
    ws.append(["2026-01-09", "To", "Hdfc Dura", "Payment", "old fy", 300000, None])
    buf = io.BytesIO()
    wb.save(buf)

    parsed = voucher_parser.parse_accounting_workbook(buf.getvalue(), filename="PARTY.xlsx")
    assert len(parsed["vouchers"]) == 1
    assert parsed["vouchers"][0]["voucherNo"] == "shimpy"
    assert parsed["vouchers"][0]["debitPaise"] == 18000000

    tmp_db = str(tmp_path / "test_corrupt.db")
    monkeypatch.setattr(db, "DB_PATH", tmp_db)
    db.init_db()
    with db.get_connection() as conn:
        conn.execute(
            "INSERT INTO parties (id, name, state, city, balance_paise, party_type, created_at, updated_at) VALUES ('P1', 'Vinay Bti', 'Punjab', 'Bathinda', 0, 'customer', '2026-04-01', '2026-04-01')"
        )
        conn.execute(
            "INSERT INTO vouchers (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, file_sha256, created_at) VALUES ('V-GOOD', '2315', 'Payment', '2026-11-27', 'Vinay Bti', 'P1', 18000000, 0, 'Day Book', 's1', '2026-11-27')"
        )
        conn.execute(
            "INSERT INTO vouchers (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, file_sha256, created_at) VALUES ('V-ERR', '', 'Receipt', '#VALUE!', 'Vinay Bti', 'P1', 0, 1103308100, 'Customer Ledger: Vinay Bti', 's2', '2026-12-02')"
        )
        conn.execute(
            "INSERT INTO vouchers (id, voucher_no, voucher_type, voucher_date, party_name, party_id, debit_paise, credit_paise, book_source, file_sha256, created_at) VALUES ('V-OLD', 'old', 'Payment', '2026-01-09', 'Vinay Bti', 'P1', 30000000, 0, 'Customer Ledger: Vinay Bti', 's2', '2026-12-02')"
        )
        conn.commit()

    clean_res = db.cleanup_corrupt_ledger_rows()
    assert clean_res["removedCount"] == 2

    res_apply = db.apply_single_party_ledger("P1", buf.getvalue(), "PARTY.xlsx")
    assert res_apply["insertedCount"] == 0
    with db.get_connection() as conn:
        bal = conn.execute("SELECT balance_paise FROM parties WHERE id='P1'").fetchone()[0]
        assert bal == 18000000
