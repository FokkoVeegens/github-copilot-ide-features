"""Shared HTTP client with retries, user-agent, and optional GitHub token."""
import logging
import math
import os
import time
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_USER_AGENT = "github-copilot-ide-features-scraper/1.0 (https://github.com)"
_DEFAULT_TIMEOUT = 30  # seconds
_RATE_LIMIT_RETRIES = 4
_MAX_RATE_LIMIT_WAIT = 3600
_GITHUB_HOSTS = {"github.com", "api.github.com", "raw.githubusercontent.com"}
_logger = logging.getLogger(__name__)


def _build_session(github_token: str | None = None) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=5,
        backoff_factor=1.0,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
        respect_retry_after_header=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    session.headers.update({"User-Agent": _USER_AGENT})
    token = github_token or os.getenv("GITHUB_TOKEN")
    if token:
        session.headers.update({"Authorization": f"Bearer {token}"})
    return session


def _build_session_no_auth() -> requests.Session:
    """Build a session without any Authorization header (for non-GitHub APIs)."""
    session = _build_session()
    session.headers.pop("Authorization", None)
    return session


# Module-level singleton; recreate when token env changes across tests.
_state: dict = {"session": None, "session_token": None, "session_no_auth": None}


def get_session(github_token: str | None = None) -> requests.Session:
    """Return (or create) the shared requests.Session."""
    token = github_token or os.getenv("GITHUB_TOKEN")
    if _state["session"] is None or _state["session_token"] != token:
        _state["session"] = _build_session(token)
        _state["session_token"] = token
    return _state["session"]


def get_session_no_auth() -> requests.Session:
    """Return (or create) a shared requests.Session without Authorization headers."""
    if _state["session_no_auth"] is None:
        _state["session_no_auth"] = _build_session_no_auth()
    return _state["session_no_auth"]


def get_json(
    url: str,
    *,
    params: dict | None = None,
    github_token: str | None = None,
    use_auth: bool = True,
) -> object:
    """GET *url* and return the decoded JSON, respecting GitHub rate-limit headers.

    Authentication is restricted to known GitHub HTTPS hosts.
    """
    response = _get(url, params=params, github_token=github_token, use_auth=use_auth)
    response.raise_for_status()
    return response.json()


def get_text(
    url: str,
    *,
    params: dict | None = None,
    use_auth: bool = True,
    encoding: str | None = None,
) -> str:
    """GET *url* and return the response body as text.

    Authentication is restricted to known GitHub HTTPS hosts.
    """
    response = _get(url, params=params, use_auth=use_auth)
    response.raise_for_status()
    if encoding is not None:
        return response.content.decode(encoding)
    return response.text


def _get(
    url: str, *, params: dict | None, use_auth: bool, github_token: str | None = None
) -> requests.Response:
    parsed = urlsplit(url)
    github_host = (
        parsed.scheme == "https"
        and parsed.hostname in _GITHUB_HOSTS
        and parsed.port in (None, 443)
    )
    session = get_session(github_token) if use_auth and github_host else get_session_no_auth()
    for attempt in range(_RATE_LIMIT_RETRIES + 1):
        response = session.get(url, params=params, timeout=_DEFAULT_TIMEOUT)
        limited = response.status_code == 429 or (
            response.status_code == 403
            and (
                response.headers.get("X-RateLimit-Remaining") == "0"
                or "Retry-After" in response.headers
                or "rate limit" in response.text.lower()
            )
        )
        if not limited or attempt == _RATE_LIMIT_RETRIES:
            return response
        delay = max(60 * 2**attempt, _server_retry_delay(response))
        if delay > _MAX_RATE_LIMIT_WAIT:
            return response
        _logger.warning("Rate limited (HTTP %s); retrying in %s seconds", response.status_code, delay)
        response.close()
        time.sleep(delay)
    raise AssertionError("unreachable")


def _server_retry_delay(response: requests.Response) -> int:
    now = time.time()
    retry_after = response.headers.get("Retry-After", "")
    try:
        retry_delay = int(retry_after)
    except ValueError:
        try:
            retry_delay = math.ceil(parsedate_to_datetime(retry_after).timestamp() - now)
        except (TypeError, ValueError, OverflowError):
            retry_delay = 0
    try:
        reset_delay = math.ceil(int(response.headers.get("X-RateLimit-Reset", "0")) - now)
    except ValueError:
        reset_delay = 0
    return max(0, retry_delay, reset_delay)
