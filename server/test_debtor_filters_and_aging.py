from fastapi.testclient import TestClient
from server.main import app


def test_debtors_summary_returns_full_outstanding_count_not_page_size():
    client = TestClient(app)
    res = client.get("/api/v1/debtors?page=1&pageSize=20")
    assert res.status_code == 200
    body = res.json()
    assert len(body["items"]) <= 20
    summary = body["summary"]
    assert summary["totalCount"] == body["total"]
    assert summary["withOutstandingCount"] > 20
    assert summary["totalReceivablesPaise"] != 0


def test_debtors_sort_by_aging_desc_and_filters():
    client = TestClient(app)
    # 1. Most aging to least aging
    res_aging = client.get("/api/v1/debtors?sortBy=aging_desc&page=1&pageSize=30")
    assert res_aging.status_code == 200
    items = res_aging.json()["items"]
    assert len(items) > 0
    ages = [item.get("maxAgingDays", 0) for item in items]
    assert ages == sorted(ages, reverse=True)

    # 2. A-Z letter filter
    res_letter = client.get("/api/v1/debtors?letter=S&page=1&pageSize=20")
    assert res_letter.status_code == 200
    for item in res_letter.json()["items"]:
        assert item["name"].strip().upper().startswith("S")

    # 3. Amount range filter
    res_amt = client.get("/api/v1/debtors?minAmount=1000000&maxAmount=5000000&page=1&pageSize=20")
    assert res_amt.status_code == 200
    for item in res_amt.json()["items"]:
        assert 1000000 <= abs(float(item["balance"])) <= 5000000

    # 4. Date range filter
    res_date = client.get("/api/v1/debtors?dateFrom=2026-11-01&dateTo=2026-12-31&page=1&pageSize=20")
    assert res_date.status_code == 200
    for item in res_date.json()["items"]:
        assert item["lastTxnDate"] is not None
        assert "2026-11-01" <= item["lastTxnDate"] <= "2026-12-31"
