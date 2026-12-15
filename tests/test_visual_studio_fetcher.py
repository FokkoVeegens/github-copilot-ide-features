"""Tests for scripts/fetchers/visual_studio.py."""

from unittest.mock import patch

import pytest

from scripts.fetchers.visual_studio import _is_at_or_above_start_version, fetch

_IDE_CONFIG = {
    "id": "visual-studio-2026",
    "name": "Visual Studio 2026",
    "data_dir": "data/visual-studio-2026",
    "fetcher": "visual_studio",
    "start_version": "17.14.0",
    "source_url": "https://learn.microsoft.com/en-us/visualstudio/releases/2026/release-notes",
    "history_url": "https://learn.microsoft.com/en-us/visualstudio/releases/2026/release-history",
}

_FAKE_HTML = """\
<!DOCTYPE html>
<html>
<body>
  <h2>Version 17.13.9</h2>
    <p>Released on December 12th, 2025.</p>
  <div><p>Older content.</p></div>

  <h2>March Update 17.14.0</h2>
    <p>Released on January 8th, 2026.</p>
  <div>
    <h3>GitHub Copilot</h3>
    <p>Major feature wave for the 17.14 baseline release.</p>
  </div>

  <h2>Version 17.14.1</h2>
    <p>Released on January 15th, 2026.</p>
  <div>
    <h3>What's new</h3>
    <p>GitHub Copilot agent mode is now included.</p>
  </div>

  <h2>Version 17.14.31</h2>
    <p>Released on April 21th, 2026.</p>
  <div>
    <h3>Improvements</h3>
    <p>GitHub Copilot chat fixes and performance updates.</p>
  </div>

  <h3>May Update 17.15</h3>
    <p>Released on May 12th, 2026.</p>
  <div>
    <p>GitHub Copilot baseline update content.</p>
  </div>
</body>
</html>
"""


class TestStartVersionFilter:
    def test_version_equal_to_floor_is_included(self):
        assert _is_at_or_above_start_version("17.14.0", "17.14.0") is True

    def test_version_below_floor_is_excluded(self):
        assert _is_at_or_above_start_version("17.13.9", "17.14.0") is False


class TestFetch:
    def test_returns_one_record_per_matching_section_at_or_above_start_version(self):
        with patch("scripts.fetchers.visual_studio.get_text", return_value=_FAKE_HTML):
            results = fetch(_IDE_CONFIG)

        assert [record["version"] for record in results] == [
            "17.14.0",
            "17.14.1",
            "17.14.31",
            "17.15.0",
        ]

    def test_record_fields_are_populated(self):
        with patch("scripts.fetchers.visual_studio.get_text", return_value=_FAKE_HTML):
            results = fetch(_IDE_CONFIG)

        record = next(item for item in results if item["version"] == "17.14.31")
        assert record["ide"] == "visual-studio-2026"
        assert record["release_date"] == "2026-04-21"
        assert record["title"] == "Version 17.14.31"
        assert record["url"] == _IDE_CONFIG["source_url"]
        assert record["source"] == "html"
        assert "GitHub Copilot chat fixes" in record["body_markdown"]
        assert len(record["copilot_mentions"]) == 1

    def test_uses_source_url_from_config(self):
        config = {**_IDE_CONFIG, "source_url": "https://example.test/visual-studio-2026"}
        with patch("scripts.fetchers.visual_studio.get_text", return_value=_FAKE_HTML) as mock_get_text:
            fetch(config)

        assert mock_get_text.call_args.args[0] == "https://example.test/visual-studio-2026"
        mock_get_text.assert_called_once_with(config["source_url"], use_auth=False)

    def test_missing_dates_use_stable_release_history_once(self):
        notes = """
        <h2>Version 18.12.2</h2><h3>Security Advisory Notices</h3><p>Fixes.</p>
        <h2>Version 18.12.1</h2><p>Other fixes.</p>
        <h2>Version 18.12.0</h2><p>Released on November 10, 2026.</p>
        """
        history = """
        <table>
          <tr><th>Channel</th><th>Version</th><th>Release date</th></tr>
          <tr><td>Preview</td><td>18.12.2</td><td>December 1, 2026</td></tr>
          <tr><td>Stable</td><td><a>18.12.2</a></td><td>December 8, 2026</td></tr>
          <tr><td>Stable</td><td>18.12.1</td><td>November 17, 2026</td></tr>
          <tr><td>Stable</td><td>18.12.0</td><td>November 9, 2026</td></tr>
        </table>
        """
        with patch("scripts.fetchers.visual_studio.get_text", side_effect=[notes, history]) as get_text:
            results = fetch(_IDE_CONFIG)

        assert [(item["version"], item["release_date"]) for item in results] == [
            ("18.12.2", "2026-12-08"),
            ("18.12.1", "2026-11-17"),
            ("18.12.0", "2026-11-10"),
        ]
        assert "Security Advisory Notices" in results[0]["body_markdown"]
        assert get_text.call_count == 2
        get_text.assert_any_call(_IDE_CONFIG["history_url"], use_auth=False)

    def test_missing_date_without_history_match_is_skipped(self, capsys):
        notes = """
        <h2>Version 18.12.2</h2><p>Security fixes.</p>
        <h2>Version 18.12.1</h2><p>Released on November 17, 2026.</p>
        """
        history = "<table><tr><td>Preview</td><td>18.12.2</td><td>December 8, 2026</td></tr></table>"
        with patch("scripts.fetchers.visual_studio.get_text", side_effect=[notes, history]):
            results = fetch(_IDE_CONFIG)

        assert [(item["version"], item["release_date"]) for item in results] == [
            ("18.12.1", "2026-11-17"),
        ]
        assert "Version 18.12.2" in capsys.readouterr().err

    def test_missing_date_falls_back_to_ltsc_history(self):
        notes = "<h2>Version 18.11.6</h2><p>Servicing fixes.</p>"
        history = """
        <table>
          <tr><td>LTSC 18.11</td><td>18.11.6</td><td>December 14, 2026</td></tr>
          <tr><td>Preview</td><td>18.11.6</td><td>December 1, 2026</td></tr>
        </table>
        """
        with patch("scripts.fetchers.visual_studio.get_text", side_effect=[notes, history]):
            results = fetch(_IDE_CONFIG)

        assert [(item["version"], item["release_date"]) for item in results] == [
            ("18.11.6", "2026-12-14"),
        ]

    def test_stable_history_date_wins_over_ltsc(self):
        notes = "<h2>Version 18.11.4</h2><p>Fixes.</p>"
        history = """
        <table>
          <tr><td>LTSC 18.11</td><td>18.11.4</td><td>November 11, 2026</td></tr>
          <tr><td>Stable</td><td>18.11.4</td><td>November 10, 2026</td></tr>
        </table>
        """
        with patch("scripts.fetchers.visual_studio.get_text", side_effect=[notes, history]):
            results = fetch(_IDE_CONFIG)

        assert results[0]["release_date"] == "2026-11-10"

    def test_missing_source_url_raises(self):
        config = dict(_IDE_CONFIG)
        config.pop("source_url")
        with patch("scripts.fetchers.visual_studio.get_text"), pytest.raises(
            ValueError, match="missing required config value 'source_url'"
        ):
            fetch(config)