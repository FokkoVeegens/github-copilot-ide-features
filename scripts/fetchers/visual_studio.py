"""Visual Studio release-notes fetcher for learn.microsoft.com HTML pages."""

from __future__ import annotations

from functools import lru_cache

from bs4 import BeautifulSoup
from packaging.version import Version

from scripts.common.config import require_config_value
from scripts.common.extract import extract_copilot_mentions, html_to_markdown
from scripts.common.html_split import normalize_human_date, split_version_sections
from scripts.common.http import get_text

_RELEASE_SECTION_VERSION_RE = (
    r"^(?:Version|.+\s+Update)\s+(?P<version>\d+\.\d+(?:\.\d+)?)$"
)


def _normalize_version(version: str) -> str:
    if version.count(".") == 1:
        return f"{version}.0"
    return version


def _is_at_or_above_start_version(version: str, start_version: str | None) -> bool:
    if not start_version or start_version == "all":
        return True
    return Version(version) >= Version(start_version)


def fetch(ide_config: dict) -> list[dict]:
    """Fetch Visual Studio 2026 release notes from the unified HTML page."""
    source_url = require_config_value(ide_config, "source_url")
    start_version = ide_config.get("start_version")

    @lru_cache(maxsize=1)
    def history_dates() -> dict[str, str]:
        history_url = require_config_value(ide_config, "history_url")
        history_html = get_text(history_url, use_auth=False)
        soup = BeautifulSoup(history_html, "lxml")
        stable_dates: dict[str, str] = {}
        ltsc_dates: dict[str, str] = {}
        for row in soup.select("table tr"):
            cells = [cell.get_text(" ", strip=True) for cell in row.find_all("td")]
            if len(cells) < 3:
                continue
            channel = cells[0].lower()
            if channel == "stable":
                target = stable_dates
            elif channel.startswith("ltsc"):
                target = ltsc_dates
            else:
                continue
            try:
                target.setdefault(_normalize_version(cells[1]), normalize_human_date(cells[2]))
            except ValueError:
                continue
        # Stable dates win; LTSC-only servicing releases fall back to their LTSC date.
        return {**ltsc_dates, **stable_dates}

    html = get_text(source_url, use_auth=False)
    sections = split_version_sections(
        html,
        heading_tags=("h2", "h3"),
        version_pattern=_RELEASE_SECTION_VERSION_RE,
        date_pattern=r"Released(?:\s+on)?\s+(?P<date>[A-Za-z]+\s+\d{1,2}(?:st|nd|rd|th)?,\s+\d{4})",
        fallback_date=lambda version: history_dates().get(_normalize_version(version)),
        skip_missing_dates=True,
    )

    results: list[dict] = []
    for section in sections:
        version = _normalize_version(section["version"])
        if not _is_at_or_above_start_version(version, start_version):
            continue

        body_html = section["body_html"]
        body_markdown = html_to_markdown(body_html)
        results.append(
            {
                "ide": ide_config["id"],
                "version": version,
                "release_date": section["release_date"],
                "title": section["title"],
                "url": source_url,
                "source": "html",
                "body_markdown": body_markdown,
                "body_html": body_html,
                "categories": [],
                "copilot_mentions": extract_copilot_mentions(body_markdown),
            }
        )

    return results