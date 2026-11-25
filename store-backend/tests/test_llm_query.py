"""Tests for the natural-language query feature.

Gemini is never called: the module-level client is replaced with a fake.
The SQL templates are Postgres-specific, so the endpoint tests mock the
database step too and focus on routing, error mapping and access control.
"""
from types import SimpleNamespace

import pytest
from google.genai.errors import APIError

import main
from ml import llm_query
from schema import Roles


def _fake_client(reply_text=None, error=None):
    def generate_content(model, contents):
        if error is not None:
            raise error
        return SimpleNamespace(text=reply_text)

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))


# --- classify_intent -------------------------------------------------------

def test_classify_intent_returns_valid_template_key(monkeypatch):
    monkeypatch.setattr(llm_query, "client", _fake_client("top_selling_products"))
    assert llm_query.classify_intent("best sellers?") == "top_selling_products"


def test_classify_intent_normalises_case_and_whitespace(monkeypatch):
    monkeypatch.setattr(llm_query, "client", _fake_client("  Peak_Hours \n"))
    assert llm_query.classify_intent("busiest time?") == "peak_hours"


@pytest.mark.parametrize("reply", ["none", "drop table users", "", "peak_hours; DELETE"])
def test_classify_intent_rejects_anything_not_a_known_template(monkeypatch, reply):
    # The model can only SELECT a template; it can never inject SQL.
    monkeypatch.setattr(llm_query, "client", _fake_client(reply))
    assert llm_query.classify_intent("anything") is None


def test_classify_intent_maps_429_to_quota_error(monkeypatch):
    error = APIError(429, {"error": {"message": "quota"}})
    monkeypatch.setattr(llm_query, "client", _fake_client(error=error))
    with pytest.raises(llm_query.LLMQuotaExceededError):
        llm_query.classify_intent("q")


def test_classify_intent_maps_other_api_errors_to_unavailable(monkeypatch):
    error = APIError(500, {"error": {"message": "boom"}})
    monkeypatch.setattr(llm_query, "client", _fake_client(error=error))
    with pytest.raises(llm_query.LLMUnavailableError):
        llm_query.classify_intent("q")


# --- format_response -------------------------------------------------------

def test_format_response_handles_empty_results():
    assert "No data found" in llm_query.format_response("top_selling_products", [])


def test_format_response_top_selling():
    rows = [{"product_name": "Margherita", "total_units": 12, "revenue": 120.0}]
    text = llm_query.format_response("top_selling_products", rows)
    assert "Margherita" in text and "12 units" in text and "$120.0" in text


def test_format_response_peak_hours_pads_the_hour():
    rows = [{"hour": 9, "units_sold": 40}]
    assert "09:00" in llm_query.format_response("peak_hours", rows)


def test_every_template_has_a_formatter():
    sample_rows = {
        "top_selling_products": [{"product_name": "A", "total_units": 1, "revenue": 1}],
        "revenue_by_product": [{"product_name": "A", "revenue": 1}],
        "peak_hours": [{"hour": 1, "units_sold": 1}],
        "sales_by_size": [{"size": "L", "total_units": 1, "revenue": 1}],
        "daily_trend": [{"date": "2026-01-01", "units_sold": 1, "revenue": 1}],
    }
    assert set(sample_rows) == set(llm_query.TEMPLATES)
    for intent, rows in sample_rows.items():
        assert llm_query.format_response(intent, rows) != "Query completed successfully."


# --- POST /query -----------------------------------------------------------

def test_query_returns_formatted_answer(client, auth_headers, monkeypatch):
    monkeypatch.setattr(main, "classify_intent", lambda q: "sales_by_size")
    monkeypatch.setattr(
        main, "execute_template", lambda intent, db: [{"size": "L", "total_units": 3, "revenue": 30}]
    )
    resp = client.post(
        "/query", json={"question": "which size sells best?"}, headers=auth_headers(Roles.MANAGER)
    )
    assert resp.status_code == 200
    assert "Sales breakdown by size" in resp.json()["answer"]


def test_query_out_of_scope_returns_help_message(client, auth_headers, monkeypatch):
    monkeypatch.setattr(main, "classify_intent", lambda q: None)
    resp = client.post(
        "/query", json={"question": "what's the weather?"}, headers=auth_headers(Roles.ADMIN)
    )
    assert resp.status_code == 200
    assert resp.json()["answer"] == llm_query.OUT_OF_SCOPE_MESSAGE


def test_query_maps_quota_error_to_429(client, auth_headers, monkeypatch):
    def boom(q):
        raise llm_query.LLMQuotaExceededError("quota")

    monkeypatch.setattr(main, "classify_intent", boom)
    resp = client.post("/query", json={"question": "x"}, headers=auth_headers(Roles.ADMIN))
    assert resp.status_code == 429


def test_query_maps_unavailable_error_to_503(client, auth_headers, monkeypatch):
    def boom(q):
        raise llm_query.LLMUnavailableError("down")

    monkeypatch.setattr(main, "classify_intent", boom)
    resp = client.post("/query", json={"question": "x"}, headers=auth_headers(Roles.ADMIN))
    assert resp.status_code == 503


def test_query_is_closed_to_cashiers(client, auth_headers):
    resp = client.post("/query", json={"question": "x"}, headers=auth_headers(Roles.CASHIER))
    assert resp.status_code == 403


def test_query_requires_login(client):
    assert client.post("/query", json={"question": "x"}).status_code == 401
