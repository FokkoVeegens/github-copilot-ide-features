"""Tests for scripts/fetchers/copilot_app.py."""

import json
import pathlib
from unittest.mock import patch

import jsonschema

from scripts.fetchers.copilot_app import fetch

_IDE_CONFIG = {
    "id": "copilot-app",
    "name": "GitHub Copilot app",
    "data_dir": "data/copilot-app",
    "fetcher": "copilot_app",
    "start_version": "all",
    "source_url": "https://api.github.com/repos/github/app/releases",
    "changelog_url": "https://raw.githubusercontent.com/github/app/main/changelog.md",
    "docs_url": "https://docs.github.com/en/enterprise-cloud@latest/copilot/concepts/copilot-surfaces/github-copilot-app",
}

_FAKE_CHANGELOG = """\
# Changelog

## v1.0.0
### Added
- Copilot sessions are easier to manage.
- Projects coordinate work across multiple sessions.

## v0.2.20
### Added
- A long-context toggle is available in the model picker.
"""

_FAKE_RELEASES = [
    {
        "tag_name": "v1.0.0",
        "name": "v1.0.0",
        "html_url": "https://github.com/github/app/releases/tag/v1.0.0",
        "published_at": "2026-06-17T10:00:00Z",
        "body": "Release notes for version 1.0.0.",
        "prerelease": False,
    },
    {
        "tag_name": "v1.0.1",
        "name": "v1.0.1",
        "html_url": "https://github.com/github/app/releases/tag/v1.0.1",
        "published_at": "2026-06-18T10:00:00Z",
        "body": "- Maintenance update.",
        "prerelease": False,
    },
]


def _fetch(releases=_FAKE_RELEASES):
    with (
        patch(
            "scripts.fetchers.copilot_app.get_json", side_effect=[releases, []]
        ) as mock_get_json,
        patch("scripts.fetchers.copilot_app.get_text", return_value=_FAKE_CHANGELOG) as mock_get_text,
    ):
        records = fetch(_IDE_CONFIG)
    assert all(call.kwargs["use_auth"] is False for call in mock_get_json.call_args_list)
    mock_get_text.assert_called_once_with(_IDE_CONFIG["changelog_url"], use_auth=False)
    return records


def test_merges_changelog_and_release_api_fallback():
    records = {record["version"]: record for record in _fetch()}

    assert records["1.0.0"]["release_date"] == "2026-06-17"
    assert records["1.0.0"]["source"] == "api"
    assert "Projects coordinate work" in records["1.0.0"]["body_markdown"]
    assert records["1.0.1"]["source"] == "api_fallback"
    assert "Maintenance update" in records["1.0.1"]["body_markdown"]
    assert records["0.2.20"]["source"] == "html"
    assert records["0.2.20"]["release_date"] is None
    assert "long-context toggle" in records["0.2.20"]["body_markdown"]


def test_extracts_keyword_free_features_from_all_release_sources():
    records = {record["version"]: record for record in _fetch()}

    assert records["1.0.0"]["copilot_mentions"] == [
        "- Copilot sessions are easier to manage.",
        "- Projects coordinate work across multiple sessions.",
    ]
    assert records["1.0.1"]["copilot_mentions"] == ["- Maintenance update."]
    assert records["0.2.20"]["copilot_mentions"] == [
        "- A long-context toggle is available in the model picker."
    ]


def test_includes_documented_feature_baseline():
    baseline = _fetch()[0]

    assert baseline["version"] == "0.0.0"
    assert baseline["release_date"] is None
    assert baseline["url"] == _IDE_CONFIG["docs_url"]
    assert "content exclusion" in baseline["body_markdown"].lower()
    assert "public code" in baseline["body_markdown"].lower()
    assert baseline["copilot_mentions"]


def test_all_records_pass_schema_validation():
    schema_path = pathlib.Path("scripts/common/schema.json")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    for record in _fetch():
        record["fetched_at"] = "2026-12-02T00:00:00Z"
        record["schema_version"] = 1
        jsonschema.validate(record, schema)


def test_requires_changelog_url():
    config = dict(_IDE_CONFIG)
    config.pop("changelog_url")
    with patch("scripts.fetchers.copilot_app.get_json", side_effect=[[], []]):
        try:
            fetch(config)
        except ValueError as exc:
            assert "changelog_url" in str(exc)
        else:
            raise AssertionError("Expected missing changelog_url to raise ValueError")
