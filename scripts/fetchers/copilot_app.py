"""GitHub Copilot app fetcher — GitHub Releases API and app changelog."""

from scripts.common.changelog import split_changelog_by_version
from scripts.common.config import require_config_value
from scripts.common.extract import extract_copilot_mentions
from scripts.common.github_releases import (
    map_releases_with_changelog,
    paginate_github_releases,
    parse_tag_version,
)
from scripts.common.http import get_json, get_text


def _changelog_only_releases(ide_config: dict, changelog_markdown: str, api_versions: set[str]) -> list[dict]:
    """Include versioned changelog sections that have no matching GitHub release."""
    changelog_url = require_config_value(ide_config, "changelog_url")
    releases = []
    for version, body_markdown in split_changelog_by_version(changelog_markdown).items():
        if version in api_versions:
            continue
        releases.append(
            {
                "ide": ide_config["id"],
                "version": version,
                "release_date": None,
                "title": f"GitHub Copilot app {version} - changelog entry",
                "url": changelog_url,
                "source": "html",
                "body_markdown": body_markdown,
                "body_html": None,
                "categories": [],
                "copilot_mentions": extract_copilot_mentions(
                    body_markdown, require_keyword=False
                ),
                "prerelease": False,
            }
        )
    return releases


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
    raw_releases = paginate_github_releases(
        releases_api_url,
        get_json_fn=lambda url, params=None: get_json(
            url, params=params, use_auth=False
        ),
    )
    changelog_markdown = get_text(changelog_url, use_auth=False)
    releases = map_releases_with_changelog(
        ide_config=ide_config,
        raw_releases=raw_releases,
        changelog_url=changelog_url,
        parse_tag_version_fn=lambda tag: parse_tag_version(tag, error_label="Copilot app"),
        warning_label="Copilot app",
        default_title_prefix="GitHub Copilot app",
        get_text_fn=lambda _url: changelog_markdown,
    )
    for release in releases:
        release["copilot_mentions"] = extract_copilot_mentions(
            release["body_markdown"], require_keyword=False
        )
    api_versions = {release["version"] for release in releases}
    changelog_only = _changelog_only_releases(ide_config, changelog_markdown, api_versions)
    return [_documented_baseline(ide_config), *releases, *changelog_only]
