"""GitHub Copilot app fetcher — GitHub Releases API and app changelog."""

from scripts.common.config import require_config_value
from scripts.common.extract import extract_copilot_mentions
from scripts.common.github_releases import (
    map_releases_with_changelog,
    paginate_github_releases,
    parse_tag_version,
)
from scripts.common.http import get_json, get_text


def _documented_baseline(ide_config: dict) -> dict:
    """Capture documented app behavior not covered by a versioned release note."""
    body_markdown = """\
## Documented capabilities not covered by the release notes

- **Content exclusion:** The app respects content exclusion policies configured at the enterprise, organization, and repository levels. Excluded files are not used as context.
- **Public code policy:** The app may generate code that matches or closely matches publicly available code, even when the “Suggestions matching public code” policy is set to Block.
"""
    return {
        "ide": ide_config["id"],
        "version": "0.0.0",
        "release_date": None,
        "title": "GitHub Copilot app documented features not covered by release notes",
        "url": require_config_value(ide_config, "docs_url"),
        "source": "html",
        "body_markdown": body_markdown,
        "body_html": None,
        "categories": [],
        "copilot_mentions": extract_copilot_mentions(body_markdown, require_keyword=False),
        "prerelease": False,
    }


def fetch(ide_config: dict) -> list[dict]:
    """Fetch app releases and merge their descriptions with the complete changelog."""
    releases_api_url = require_config_value(ide_config, "source_url")
    changelog_url = require_config_value(ide_config, "changelog_url")
    raw_releases = paginate_github_releases(releases_api_url, get_json_fn=get_json)
    releases = map_releases_with_changelog(
        ide_config=ide_config,
        raw_releases=raw_releases,
        changelog_url=changelog_url,
        parse_tag_version_fn=lambda tag: parse_tag_version(tag, error_label="Copilot app"),
        warning_label="Copilot app",
        default_title_prefix="GitHub Copilot app",
        get_text_fn=lambda url: get_text(url, use_auth=False),
    )
    return [_documented_baseline(ide_config), *releases]
