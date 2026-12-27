"""
Custom metrics of the screener: editing, access only to the own metrics, decimals in formulas, and the values
offered in the exchange / industry filter. Runs against the dev database; every test is rolled back.
"""
import json

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from screener.helpers import transform_expression
from screener.models import CustomMetrics, FilterViews

URL = "/api/screener/custom-metrics/"
pytestmark = pytest.mark.django_db


def _user(name):
    user = get_user_model().objects.create(username=name, email=f"{name}@example.com")
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def me():
    return _user("metrics-test-me")


@pytest.fixture
def other():
    return _user("metrics-test-other")


def _metric(user, name="margin", formula="operating_income_y/revenue_y"):
    return CustomMetrics.objects.create(user=user, readable_name=name, tech_name=formula, description="d")


def _payload(metric, **changes):
    return {"id": metric.id, "tech_name": metric.tech_name, "readable_name": metric.readable_name,
            "description": metric.description, **changes}


def _filter(metric, **extra):
    return {"id": "f1", "readableName": metric.readable_name, "techName": metric.tech_name, "isCustomMetric": True,
            "comparison": ">=", "qty": 0.1, **extra}


def test_edit_changes_the_metric_and_does_not_create_one(me):
    user, client = me
    metric = _metric(user)
    r = client.put(URL, _payload(metric, readable_name="new", tech_name="net_income_y/revenue_y"), format="json")
    assert r.status_code == 200 and r.data["readable_name"] == "new"
    assert [(m.id, m.tech_name) for m in CustomMetrics.objects.filter(user=user)] == [
        (metric.id, "net_income_y/revenue_y")]


def test_edit_updates_saved_templates(me):
    user, client = me
    metric, twin = _metric(user), _metric(user, name="other", formula="operating_income_y/revenue_y")
    number = {"id": "f0", "readableName": "Revenue Y", "techName": "revenue_y", "comparison": "<=", "qty": 50000}
    saved = [number, _filter(metric), _filter(metric, metricId=metric.id), _filter(twin)]
    view = FilterViews.objects.create(user=user, view_name="v", view_description="d", view_filters=json.dumps(saved))
    client.put(URL, _payload(metric, readable_name="new", tech_name="a_y/b_y"), format="json")
    view.refresh_from_db()
    filters = json.loads(view.view_filters)
    assert filters[0] == number
    assert [(f["readableName"], f["techName"]) for f in filters[1:]] == [
        ("new", "a_y/b_y"), ("new", "a_y/b_y"), ("other", "operating_income_y/revenue_y")]
    assert (filters[1]["comparison"], filters[1]["qty"], filters[1]["metricId"]) == (">=", 0.1, metric.id)


def test_metrics_of_others_are_hidden_and_protected(me, other):
    metric = _metric(other[0], name="secret")
    client = me[1]
    names = [c["readableName"] for t in client.get("/api/screener/filter-quantities/").data
             if t["tableName"] == "CustomMetrics" for c in t["tableColumns"]]
    assert "secret" not in names
    assert client.put(URL, _payload(metric, readable_name="x"), format="json").status_code == 404
    assert client.delete(URL, {"id": metric.id}, format="json").status_code == 404
    metric.refresh_from_db()
    assert metric.readable_name == "secret"


def test_delete_own_metric(me):
    user, client = me
    metric, rest = _metric(user), _metric(user, name="rest")
    r = client.delete(URL, {"id": metric.id}, format="json")
    assert [m["id"] for m in r.data] == [rest.id]


def test_decimals_in_formulas():
    assert transform_expression("0.5*revenue_y") == "(0.5)*(revenue_y)"
    assert transform_expression("a_y/b_y") == "(a_y)/NULLIF((b_y),0)"


def test_filter_options_leave_out_listing_identifiers(me):
    options = me[1].get("/api/screener/charfield-filter-options/").data["field_options"]
    assert set(options) == {"exchange", "currency", "industry", "valuation_basis"}
