"""Tests for scripts/common/http.py"""
import os
from unittest.mock import MagicMock, patch

import pytest
import requests

import scripts.common.http as http_module
from scripts.common.http import _build_session, get_session, get_text


class TestBuildSession:
    def test_adapter_leaves_rate_limits_to_shared_retry_loop(self):
        retry = _build_session().get_adapter("https://").max_retries
        assert not retry.is_retry("GET", 429, has_retry_after=True)
        assert retry.is_retry("GET", 503)

    def test_returns_requests_session(self):
        session = _build_session()
        assert isinstance(session, requests.Session)

    def test_user_agent_header_set(self):
        session = _build_session()
        assert "User-Agent" in session.headers
        assert "github-copilot-ide-features" in session.headers["User-Agent"]

    def test_github_token_sets_authorization_header(self):
        session = _build_session(github_token="test-token-123")
        assert session.headers.get("Authorization") == "Bearer test-token-123"

    def test_no_token_no_authorization_header(self):
        # Ensure GITHUB_TOKEN env var is absent for this test
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_TOKEN"}
        with patch.dict(os.environ, env, clear=True):
            session = _build_session()
        assert "Authorization" not in session.headers

    def test_env_github_token_sets_authorization_header(self):
        with patch.dict(os.environ, {"GITHUB_TOKEN": "env-token-456"}):
            session = _build_session()
        assert session.headers.get("Authorization") == "Bearer env-token-456"


class TestGetSession:
    def setup_method(self):
        # Reset the module-level singleton before each test
        http_module._state["session"] = None

    def teardown_method(self):
        http_module._state["session"] = None

    def test_returns_session_instance(self):
        session = get_session()
        assert isinstance(session, requests.Session)

    def test_returns_same_instance_on_second_call(self):
        s1 = get_session()
        s2 = get_session()
        assert s1 is s2

    def test_reuses_existing_session(self):
        existing = MagicMock(spec=requests.Session)
        http_module._state["session"] = existing
        http_module._state["session_token"] = "test-token"
        result = get_session("test-token")
        assert result is existing

    def test_rebuilds_session_when_token_changes(self):
        first = get_session("first")
        second = get_session("second")
        assert first is not second
        assert second.headers["Authorization"] == "Bearer second"


class TestGetText:
    def setup_method(self):
        http_module._state["session"] = None
        http_module._state["session_no_auth"] = None

    def teardown_method(self):
        http_module._state["session"] = None
        http_module._state["session_no_auth"] = None

    def test_use_auth_true_uses_authenticated_session(self):
        mock_response = MagicMock()
        mock_response.text = "hello"
        mock_session = MagicMock()
        mock_session.get.return_value = mock_response

        with patch.object(http_module, "get_session", return_value=mock_session) as mock_get_session, \
             patch.object(http_module, "get_session_no_auth") as mock_no_auth:
            result = get_text("https://api.github.com/something", use_auth=True)

        mock_get_session.assert_called_once()
        mock_no_auth.assert_not_called()
        assert result == "hello"

    def test_use_auth_false_uses_unauthenticated_session(self):
        mock_response = MagicMock()
        mock_response.text = "world"
        mock_session = MagicMock()
        mock_session.get.return_value = mock_response

        with patch.object(http_module, "get_session_no_auth", return_value=mock_session) as mock_no_auth, \
             patch.object(http_module, "get_session") as mock_get_session:
            result = get_text("https://example.com/data", use_auth=False)

        mock_no_auth.assert_called_once()
        mock_get_session.assert_not_called()
        assert result == "world"

    def test_default_use_auth_is_true(self):
        mock_response = MagicMock()
        mock_response.text = "default"
        mock_session = MagicMock()
        mock_session.get.return_value = mock_response

        with patch.object(http_module, "get_session", return_value=mock_session) as mock_get_session, \
             patch.object(http_module, "get_session_no_auth") as mock_no_auth:
            get_text("https://api.github.com/something")

        mock_get_session.assert_called_once()
        mock_no_auth.assert_not_called()

    def test_explicit_encoding_decodes_response_content(self):
        mock_response = MagicMock()
        mock_response.content = "Markdown Mermaid\u200b".encode("utf-8")
        mock_session = MagicMock()
        mock_session.get.return_value = mock_response

        with patch.object(http_module, "get_session_no_auth", return_value=mock_session):
            result = get_text("https://example.com/data", use_auth=False, encoding="utf-8")

        assert result == "Markdown Mermaid\u200b"


@pytest.mark.parametrize(
    ("url", "authenticated"),
    [
        ("https://api.github.com/repos/example/releases", True),
        ("https://github.com/example/releases", True),
        ("https://raw.githubusercontent.com/example/changelog", True),
        ("https://github.com.example.com/releases", False),
        ("https://example.com/releases", False),
        ("http://api.github.com/releases", False),
        ("https://api.github.com:8443/releases", False),
    ],
)
def test_token_only_used_for_trusted_github_hosts(url, authenticated):
    response = MagicMock(status_code=200, text="ok")
    session = MagicMock()
    session.get.return_value = response
    with (
        patch.object(http_module, "get_session", return_value=session) as auth,
        patch.object(http_module, "get_session_no_auth", return_value=session) as no_auth,
    ):
        http_module.get_text(url)
    assert auth.called is authenticated
    assert no_auth.called is not authenticated


def _response(status, *, headers=None, text=""):
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers or {})
    response._content = text.encode()
    response._content_consumed = True
    response.url = "https://api.github.com/test"
    return response


@pytest.mark.parametrize("method", [http_module.get_json, http_module.get_text])
def test_retries_rate_limited_responses_with_backoff_and_headers(method):
    session = MagicMock()
    session.get.side_effect = [
        _response(403, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1200"}),
        _response(429, headers={"Retry-After": "300"}),
        _response(200, text='"ok"'),
    ]
    with (
        patch.object(http_module, "get_session", return_value=session),
        patch.object(http_module.time, "time", return_value=1000),
        patch.object(http_module.time, "sleep") as sleep,
    ):
        result = method("https://api.github.com/test")
    assert result == ("ok" if method is http_module.get_json else '"ok"')
    assert [call.args[0] for call in sleep.call_args_list] == [200, 300]
    assert session.get.call_count == 3


def test_secondary_rate_limit_uses_exponential_backoff_then_fails():
    session = MagicMock()
    session.get.side_effect = [
        _response(403, text="You have exceeded a secondary rate limit")
        for _ in range(5)
    ]
    with (
        patch.object(http_module, "get_session", return_value=session),
        patch.object(http_module.time, "sleep") as sleep,
        pytest.raises(requests.HTTPError),
    ):
        http_module.get_json("https://api.github.com/test")
    assert [call.args[0] for call in sleep.call_args_list] == [60, 120, 240, 480]
    assert session.get.call_count == 5


def test_non_rate_limit_403_is_not_retried():
    session = MagicMock()
    session.get.return_value = _response(403, text="Forbidden")
    with (
        patch.object(http_module, "get_session", return_value=session),
        patch.object(http_module.time, "sleep") as sleep,
        pytest.raises(requests.HTTPError),
    ):
        http_module.get_text("https://api.github.com/test")
    sleep.assert_not_called()
    session.get.assert_called_once()


def test_retry_after_date_and_excessive_reset():
    dated = _response(429, headers={"Retry-After": "Thu, 01 Jan 1970 00:20:00 GMT"})
    with patch.object(http_module.time, "time", return_value=1000):
        assert http_module._server_retry_delay(dated) == 200
    session = MagicMock()
    session.get.return_value = _response(429, headers={"Retry-After": "3601"})
    with (
        patch.object(http_module, "get_session", return_value=session),
        patch.object(http_module.time, "sleep") as sleep,
        pytest.raises(requests.HTTPError),
    ):
        http_module.get_text("https://api.github.com/test")
    sleep.assert_not_called()


def test_third_party_rate_limit_with_invalid_headers_retries_without_auth():
    session = MagicMock()
    session.get.side_effect = [
        _response(429, headers={"Retry-After": "invalid", "X-RateLimit-Reset": "invalid"}),
        _response(200, text="ok"),
    ]
    with (
        patch.object(http_module, "get_session_no_auth", return_value=session),
        patch.object(http_module, "get_session") as auth,
        patch.object(http_module.time, "sleep") as sleep,
    ):
        assert http_module.get_text("https://example.com/data") == "ok"
    auth.assert_not_called()
    sleep.assert_called_once_with(60)
