import pytest
import io
import openpyxl
from server.voucher_parser import parse_accounting_workbook

def test_daybook_parses_only_sales_and_purchase_main_party():
    """
    Simulates Tally Day Book Excel with:
    1. Sales for Haryana Steel Karnal (with sublines Sales Dura and BILL GST)
    2. Purchase for Tarun Plate Works (Kala Plate Wala) (with subline Purchage)
    3. Contra and Payment vouchers
    Verifies:
    - Only 2 vouchers are extracted (1 Sales, 1 Purchase)
    - Sales is for 'Haryana Steel Karnal' with 89874100 paise debit
    - Purchase is for 'Tarun Plate Works (Kala Plate Wala)' with 27044800 paise credit
    - 'Sales Dura', 'BILL GST', 'Purchage', and Payment/Contra entries are NEVER extracted!
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Day Book"

    # Header section
    ws.append(["Dura Ldh -"])
    ws.append(["Day Book"])
    ws.append(["1-Apr-26 to 31-Jul-26"])
    ws.append(["Date", "Particulars", "", "", "Vch Type", "Vch No.", "Debit Amount", "Credit Amount"])

    # Contra entry (should be ignored)
    ws.append(["01-Apr-26", "KHAN CASH", "", "", "Contra", "", "", 200000])
    ws.append([None, "Cash", "", "", None, "", "200000.00 Dr", None])

    # Payment entry (should be ignored)
    ws.append(["01-Apr-26", "FEC EXP", "", "", "Payment", 7, 10280, None])
    ws.append([None, "KHAN CASH", "", "", None, "", None, "10280.00 Cr"])

    # Sales entry: Haryana Steel Karnal
    ws.append(["29-Jun-26", "Haryana Steel Karnal", "", "", "Sales", 1005, 898741, None])
    ws.append([None, "Sales Dura", "", "", None, "", None, "761645.00 Cr"])
    ws.append([None, "BILL GST", "", "", None, "", None, "137096.00 Cr"])

    # Purchase entry: Tarun Plate Works (Kala Plate Wala)
    ws.append(["29-Jun-26", "Tarun Plate Works (Kala Plate Wala)", "", "", "Purchase", 69, None, 270448])
    ws.append([None, "Purchage", "", "", None, "", "270448.00 Dr", None])

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)

    parsed = parse_accounting_workbook(bio.getvalue(), filename="Daybook.xlsx")

    vouchers = parsed["vouchers"]
    assert len(vouchers) == 2, f"Expected exactly 2 vouchers (1 Sales, 1 Purchase), got {len(vouchers)}"

    # 1. Sales voucher verification
    sales_vch = next((v for v in vouchers if v["voucherType"] == "Sales"), None)
    assert sales_vch is not None
    assert sales_vch["partyName"] == "Haryana Steel Karnal"
    assert sales_vch["voucherNo"] == "1005"
    assert sales_vch["debitPaise"] == 89874100
    assert sales_vch["creditPaise"] == 0
    assert sales_vch["partyType"] == "customer"

    # 2. Purchase voucher verification
    purch_vch = next((v for v in vouchers if v["voucherType"] == "Purchase"), None)
    assert purch_vch is not None
    assert purch_vch["partyName"] == "Tarun Plate Works (Kala Plate Wala)"
    assert purch_vch["voucherNo"] == "69"
    assert purch_vch["creditPaise"] == 27044800
    assert purch_vch["debitPaise"] == 0
    assert purch_vch["partyType"] == "supplier"

    # 3. Verify nominal and excluded accounts are nowhere in party names
    parties = [v["partyName"].lower() for v in vouchers]
    assert "sales dura" not in parties
    assert "bill gst" not in parties
    assert "purchage" not in parties
    assert "purchase" not in parties
    assert "khan cash" not in parties
    assert "fec exp" not in parties
