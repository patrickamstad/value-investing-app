"""
End-to-end check of the Excel export endpoint against the dev DB (see tests/Makefile).
Run: cd tests && make test-one T=excel_export/test_export_endpoint.py
"""
import json
from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from openpyxl import load_workbook
from rest_framework.test import APIClient

from quickfs_dj.excel_export.builder import XLSX_CONTENT_TYPE

SYMBOL = "TZOO.US"


@pytest.fixture
def client():
    c = APIClient()
    c.force_authenticate(user=get_user_model()(username="excel-export-test"))
    return c


@pytest.mark.django_db
def test_export_returns_xlsx(client):
    resp = client.get(f"/api/quickfs/{SYMBOL}/export/excel/")

    assert resp.status_code == 200
    assert resp["Content-Type"] == XLSX_CONTENT_TYPE
    assert resp["Content-Disposition"].startswith("attachment;")
    assert f"({SYMBOL}).xlsx" in resp["Content-Disposition"]

    wb = load_workbook(BytesIO(resp.content))
    assert "Overview" in wb.sheetnames
    assert SYMBOL in wb["Overview"]["B1"].value


@pytest.mark.django_db
def test_export_unknown_symbol_404(client):
    assert client.get("/api/quickfs/DOES-NOT-EXIST.XX/export/excel/").status_code == 404


def test_export_requires_auth():
    assert APIClient().get(f"/api/quickfs/{SYMBOL}/export/excel/").status_code == 401


@pytest.mark.django_db
def test_export_full_layout_and_options(client):
    resp = client.get(f"/api/quickfs/{SYMBOL}/export/excel/",
                      {"currency": "trading", "units": "raw", "include_sources": "false", "tax_rate": "0.21",
                       "wacc": "0.09", "terminal_growth": "0.02"})
    assert resp.status_code == 200
    wb = load_workbook(BytesIO(resp.content))
    assert wb.sheetnames == ["Overview", "Assumptions", "Penman", "Income Statement", "Balance Sheet", "Reformulated Balance Sheet",
                             "Cash Flow Statement", "BalanceSheetQuarterly"]
    assert wb["Balance Sheet"]["A6"].value == "Cash and Equivalents"
    assert isinstance(wb["Balance Sheet"]["B6"].value, (int, float))   # no source column
    assert wb["Assumptions"]["B5"].value == pytest.approx(0.21)
    assert wb["Assumptions"]["B6"].value == pytest.approx(0.09)
    assert wb["Assumptions"]["B7"].value == pytest.approx(0.02)


@pytest.mark.django_db
@pytest.mark.parametrize("params", [{"wacc": "0"}, {"wacc": "x"}, {"terminal_growth": "1.2"}])
def test_export_invalid_penman_inputs_400(client, params):
    assert client.get(f"/api/quickfs/{SYMBOL}/export/excel/", params).status_code == 400


@pytest.mark.django_db
def test_export_invalid_option_400(client):
    assert client.get(f"/api/quickfs/{SYMBOL}/export/excel/", {"units": "billions"}).status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize("tax", ["abc", "1.5", "-0.1"])
def test_export_invalid_tax_rate_400(client, tax):
    assert client.get(f"/api/quickfs/{SYMBOL}/export/excel/", {"tax_rate": tax}).status_code == 400


@pytest.mark.django_db
def test_export_with_app_cases(client):
    cases = {"approach": "topDown", "revenue": [1e8, 2e8, 3e8], "op_margin": [0.1, 0.2, 0.3],
             "noa": [None, None, None], "book_value": [1e7, 1e7, 1e7]}
    resp = client.get(f"/api/quickfs/{SYMBOL}/export/excel/",
                      {"currency": "trading", "units": "raw", "cases": json.dumps(cases)})
    assert resp.status_code == 200
    ws = load_workbook(BytesIO(resp.content))["Penman"]
    row = next(r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value == "Revenue")
    head = next(r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value == "Valuation cases")
    bear = next(c.column for c in ws[head] if c.value == "BEAR")
    assert [ws.cell(row, c).value for c in (bear, bear + 1, bear + 2)] == [1e8, 2e8, 3e8]


@pytest.mark.django_db
@pytest.mark.parametrize("cases", ["not json", "[1, 2]", '{"revenue": [1, 2]}', '{"revenue": ["a", 1, 2]}'])
def test_export_invalid_cases_400(client, cases):
    assert client.get(f"/api/quickfs/{SYMBOL}/export/excel/", {"cases": cases}).status_code == 400
