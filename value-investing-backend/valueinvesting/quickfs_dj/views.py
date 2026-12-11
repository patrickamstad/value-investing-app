import json
import math
from dataclasses import replace

from django.http import Http404, HttpResponse
from django.utils.http import content_disposition_header
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from screener.views import get_detected_currencies, get_fx_rate

from .excel_export.builder import XLSX_CONTENT_TYPE, ExportOptions, build_workbook, export_filename
from .excel_export.data import load_company, load_export_data


def _bool_param(params, name, default):
    value = params.get(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes")


def _choice_param(params, name, choices, default):
    value = params.get(name, default)
    if value not in choices:
        raise ValidationError({name: f"must be one of {', '.join(choices)}"})
    return value


def _rate_param(params, name, default, low=0.0, high=1.0):
    """A fraction in [low, high), e.g. 0.25 for 25%."""
    value = params.get(name)
    if value is None:
        return default
    try:
        rate = float(value)
    except ValueError:
        raise ValidationError({name: f"must be a number, e.g. {default}"})
    if not low <= rate < high:
        raise ValidationError({name: f"must be between {low} and {high} (fraction, e.g. 0.25 for 25%)"})
    return rate


CASE_FIELDS = ("revenue", "op_margin", "noa", "book_value")


def _cases_param(params):
    """JSON {"approach": "topDown", "revenue": [bear, base, bull], ...}; each list has 3 numbers or nulls."""
    raw = params.get("cases")
    if not raw:
        return None
    try:
        cases = json.loads(raw)
    except ValueError:
        raise ValidationError({"cases": "must be JSON"})
    if not isinstance(cases, dict):
        raise ValidationError({"cases": "must be a JSON object"})
    out = {"approach": str(cases.get("approach") or "")[:20]}
    for name in CASE_FIELDS:
        values = cases.get(name)
        if values is None:
            out[name] = [None] * 3
            continue
        if not isinstance(values, list) or len(values) != 3:
            raise ValidationError({"cases": f"{name} must be a list of 3 values (bear, base, bull)"})
        clean = []
        for v in values:
            if v is None:
                clean.append(None)
            elif isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
                clean.append(float(v))
            else:
                raise ValidationError({"cases": f"{name} must contain numbers"})
        out[name] = clean
    return out


class CompanyExcelExportAPIView(APIView):
    """
    GET /api/quickfs/<qfs_symbol>/export/excel/ -> .xlsx download for one company.

    Query params (all optional):
      ttm=true|false                  add TTM / latest-quarter columns (default true)
      currency=reporting|trading      statement currency (default reporting)
      units=millions|raw              statement units (default millions)
      include_sources=true|false      DB field / formula column (default true)
      tax_rate=0.25                   fixed tax rate for NOPAT, written to the Assumptions sheet (default 0.25)
      wacc=0.1, terminal_growth=0     Penman sheet inputs, written to the Assumptions sheet
      cases={...}                     JSON: bear/base/bull cases from the Analysis page (see _cases_param)
      reportingCurrency, tradingCurrency   currency overrides, as in PenmanValuationAPIView
    """

    def get(self, request, qfs_symbol):
        company = load_company(qfs_symbol)
        if company is None:
            raise Http404(f"Unknown symbol {qfs_symbol}")

        p = request.query_params
        options = ExportOptions(
            ttm=_bool_param(p, "ttm", True),
            currency=_choice_param(p, "currency", ("reporting", "trading"), "reporting"),
            units=_choice_param(p, "units", ("millions", "raw"), "millions"),
            include_sources=_bool_param(p, "include_sources", True),
            tax_rate=_rate_param(p, "tax_rate", 0.25),
            wacc=_rate_param(p, "wacc", 0.10, low=0.0001),
            terminal_growth=_rate_param(p, "terminal_growth", 0.0, low=-1.0),
            cases=_cases_param(p),
        )

        reporting_detected, trading_detected = get_detected_currencies(qfs_symbol)
        reporting_currency = p.get("reportingCurrency") or reporting_detected
        trading_currency = p.get("tradingCurrency") or trading_detected
        if trading_currency != company.currency:
            company = replace(company, currency=trading_currency)
        fx_rate = get_fx_rate(reporting_currency, trading_currency)

        data = load_export_data(company, reporting_currency, fx_rate)
        response = HttpResponse(build_workbook(data, options), content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = content_disposition_header(
            as_attachment=True, filename=export_filename(company))
        return response
