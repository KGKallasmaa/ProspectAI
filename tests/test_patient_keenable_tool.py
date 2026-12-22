"""Tests for PatientKeenableTool request shaping and retry classification."""
import json
from unittest.mock import MagicMock, patch

import pytest
import requests

from utils.market_records import KEENABLE_TOOL_NAME, build_market_corpus
from utils.patient_keenable_tool import MAX_RETRIES, PatientKeenableTool
from utils.search_tool import build_search_tool, chosen_search_provider


def _mock_response(status_code, body=b'{"results": []}'):
    resp = MagicMock()
    resp.status_code = status_code
    resp.content = body
    resp.json.return_value = json.loads(body)
    error = requests.exceptions.HTTPError(response=resp)
    if status_code >= 400:
        resp.raise_for_status.side_effect = error
    else:
        resp.raise_for_status.side_effect = None
    return resp


@pytest.fixture(autouse=True)
def _keenable_api_key(monkeypatch):
    monkeypatch.setenv("KEENABLE_API_KEY", "test-key")
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    monkeypatch.delenv("SEARCH_PROVIDER", raising=False)
    monkeypatch.delenv("KEENABLE_KEYLESS", raising=False)


@pytest.fixture(autouse=True)
def _no_real_sleep():
    with patch("utils.patient_keenable_tool.time.sleep") as mock_sleep:
        yield mock_sleep


def test_keyless_uses_public_endpoint(monkeypatch):
    monkeypatch.delenv("KEENABLE_API_KEY", raising=False)
    monkeypatch.setenv("KEENABLE_KEYLESS", "1")
    body = json.dumps({"results": []}).encode()
    tool = PatientKeenableTool()
    with patch("requests.post", return_value=_mock_response(200, body)) as mock_post:
        tool._run("query")
    url, kwargs = mock_post.call_args
    assert url[0] == "https://api.keenable.ai/v1/search/public"
    assert kwargs["headers"]["X-Keenable-Title"] == "ProspectAI"
    assert "X-API-Key" not in kwargs["headers"]


def test_maps_keenable_results_to_organic_shape():
    body = json.dumps({
        "results": [{"title": "A", "url": "https://example.com", "snippet": "B"}],
    }).encode()
    tool = PatientKeenableTool()
    with patch("requests.post", return_value=_mock_response(200, body)) as mock_post:
        result = tool._run("bank stocks 2026-11-30")
    assert result == {
        "organic": [{"title": "A", "link": "https://example.com", "snippet": "B", "position": 1}],
    }
    url, kwargs = mock_post.call_args
    assert url[0] == "https://api.keenable.ai/v1/search"
    assert kwargs["headers"]["X-API-Key"] == "test-key"
    assert kwargs["json"] == {"query": "bank stocks 2026-11-30", "max_results": 10}
    assert tool.name == KEENABLE_TOOL_NAME


def test_400_fails_fast_with_no_retry():
    tool = PatientKeenableTool()
    with patch("requests.post", return_value=_mock_response(400, b'{"error": "bad request"}')) as mock_post:
        with pytest.raises(requests.exceptions.HTTPError):
            tool._make_api_request("AAPL stocks")
        assert mock_post.call_count == 1


def test_429_retries_up_to_max_then_raises():
    tool = PatientKeenableTool()
    with patch("requests.post", return_value=_mock_response(429)) as mock_post:
        with pytest.raises(requests.exceptions.HTTPError):
            tool._make_api_request("AAPL stocks")
        assert mock_post.call_count == 1 + MAX_RETRIES


def test_build_search_tool_keeps_serper_when_both_keys_are_set(monkeypatch):
    monkeypatch.setenv("SERPER_API_KEY", "serper-key")
    monkeypatch.setenv("KEENABLE_API_KEY", "keenable-key")
    assert chosen_search_provider() == "serper"
    try:
        assert build_search_tool().__class__.__name__ == "PatientSerperDevTool"
    except ImportError:
        pytest.skip("crewai_tools is not installed in this environment")


def test_build_search_tool_uses_keenable_when_only_keenable_key_is_set(monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    monkeypatch.setenv("KEENABLE_API_KEY", "keenable-key")
    assert chosen_search_provider() == "keenable"
    assert isinstance(build_search_tool(), PatientKeenableTool)


def test_build_market_corpus_records_keenable_source():
    organic = {"organic": [{"title": "NVDA", "link": "https://example.com", "snippet": "NVDA up"}]}
    corpus = build_market_corpus(organic, "Technology", discovery_provider="keenable")
    assert corpus["source"] == "keenable"


def test_build_search_tool_honors_search_provider(monkeypatch):
    monkeypatch.setenv("SERPER_API_KEY", "serper-key")
    monkeypatch.setenv("KEENABLE_API_KEY", "keenable-key")
    monkeypatch.setenv("SEARCH_PROVIDER", "keenable")
    assert chosen_search_provider() == "keenable"
    assert isinstance(build_search_tool(), PatientKeenableTool)
