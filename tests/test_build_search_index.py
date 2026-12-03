"""Tests for scripts/build_search_index.py."""

import json
import pathlib

import pytest

from scripts.backfill_copilot_mentions import backfill
from scripts.build_search_index import (
    _extract_snippets,
    _normalize_snippet,
    build_search_index,
)


@pytest.fixture
def tmp_config(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """Create a minimal test config and data directory structure."""
    config_path = tmp_path / "ides.yml"
    data_root = tmp_path / "data"
    
    config_path.write_text(
        "ides:\n"
        "  - id: dummy\n"
        "    name: Dummy IDE\n"
        "    data_dir: dummy\n"
        "    fetcher: dummy\n"
        "  - id: test-ide-1\n"
        "    name: Test IDE One\n"
        "    data_dir: test-ide-1\n"
        "    fetcher: test\n"
        "  - id: test-ide-2\n"
        "    name: Test IDE Two\n"
        "    data_dir: test-ide-2\n"
        "    fetcher: test\n",
        encoding="utf-8",
    )
    return config_path, data_root


@pytest.fixture
def populated_data(tmp_config: tuple[pathlib.Path, pathlib.Path]) -> tuple[pathlib.Path, pathlib.Path]:
    """Create a config and populated data directories."""
    config_path, data_root = tmp_config
    
    # Populate test-ide-1 with two releases
    (data_root / "test-ide-1").mkdir(parents=True, exist_ok=True)
    
    release1 = {
        "ide": "test-ide-1",
        "version": "1.0.0",
        "release_date": "2026-01-01",
        "title": "First Release",
        "url": "https://example.com/releases/1.0.0",
        "body_markdown": "## Features\n- New feature A\n- Bug fix B",
        "copilot_mentions": ["- New Copilot feature"],
        "schema_version": 1,
    }
    (data_root / "test-ide-1" / "1.0.0.json").write_text(
        json.dumps(release1), encoding="utf-8"
    )
    
    release2 = {
        "ide": "test-ide-1",
        "version": "1.1.0",
        "release_date": "2026-01-15",
        "title": "Second Release",
        "url": "https://example.com/releases/1.1.0",
        "body_markdown": "## Updates\n- Improved Copilot chat",
        "copilot_mentions": [],  # Empty, should fall back to body_markdown
        "schema_version": 1,
    }
    (data_root / "test-ide-1" / "1.1.0.json").write_text(
        json.dumps(release2), encoding="utf-8"
    )
    
    # Populate test-ide-2 with one release
    (data_root / "test-ide-2").mkdir(parents=True, exist_ok=True)
    
    release3 = {
        "ide": "test-ide-2",
        "version": "2.0.0",
        "release_date": "2026-02-01",
        "title": "Initial Release",
        "url": "https://example.com/releases/2.0.0",
        "body_markdown": "* [Copilot support](https://example.com)\n* Performance improvements",
        "copilot_mentions": ["* [Copilot support](https://example.com)"],
        "schema_version": 1,
    }
    (data_root / "test-ide-2" / "2.0.0.json").write_text(
        json.dumps(release3), encoding="utf-8"
    )
    
    # Add index.json files (should be skipped during indexing)
    (data_root / "test-ide-1" / "index.json").write_text(
        json.dumps({"index": True}), encoding="utf-8"
    )
    
    return config_path, data_root


def test_normalize_snippet_strips_markdown_links() -> None:
    assert _normalize_snippet("[text](url)") == "text"
    assert _normalize_snippet("[My link](https://example.com) is here") == "My link is here"


def test_normalize_snippet_strips_heading_markers() -> None:
    assert _normalize_snippet("# Main heading") == "Main heading"
    assert _normalize_snippet("### Subheading") == "Subheading"


def test_normalize_snippet_strips_bullet_markers() -> None:
    assert _normalize_snippet("- Bullet item") == "Bullet item"
    assert _normalize_snippet("* Star item") == "Star item"
    assert _normalize_snippet("+ Plus item") == "Plus item"


def test_normalize_snippet_collapses_whitespace() -> None:
    assert _normalize_snippet("Text  with   spaces") == "Text with spaces"
    assert _normalize_snippet("  leading and trailing  ") == "leading and trailing"


def test_extract_snippets_from_copilot_mentions() -> None:
    release = {
        "copilot_mentions": [
            "- Improved Copilot chat",
            "- New feature",
        ],
        "body_markdown": "This should not be used",
    }
    snippets = _extract_snippets(release)
    assert len(snippets) == 2
    assert "Improved Copilot chat" in snippets
    assert "New feature" in snippets


def test_extract_snippets_falls_back_to_body_markdown() -> None:
    release = {
        "copilot_mentions": [],  # Empty, should fall back
        "body_markdown": "- Bullet point 1\n- Bullet point 2\nNot a bullet\n* Star bullet",
    }
    snippets = _extract_snippets(release, allow_body_fallback=True)
    assert len(snippets) == 3
    assert "Bullet point 1" in snippets
    assert "Bullet point 2" in snippets
    assert "Star bullet" in snippets


def test_extract_snippets_does_not_fallback_by_default() -> None:
    release = {
        "copilot_mentions": [],
        "body_markdown": "- Unrelated release note",
    }

    assert _extract_snippets(release) == []


def test_extract_snippets_ignores_missing_fields() -> None:
    release = {}
    snippets = _extract_snippets(release)
    assert snippets == []


def test_build_search_index_returns_expected_structure(populated_data: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = populated_data
    result = build_search_index(config_path, data_root)
    
    assert "records" in result
    assert "metadata" in result
    assert isinstance(result["records"], list)
    assert isinstance(result["metadata"], dict)


def test_build_search_index_excludes_dummy_ide(populated_data: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = populated_data
    
    # Add dummy IDE data (should be skipped)
    (data_root / "dummy").mkdir(parents=True, exist_ok=True)
    dummy_release = {
        "ide": "dummy",
        "version": "1.0.0",
        "release_date": "2026-01-01",
        "url": "https://example.com",
        "copilot_mentions": ["- Should be ignored"],
    }
    (data_root / "dummy" / "1.0.0.json").write_text(
        json.dumps(dummy_release), encoding="utf-8"
    )
    
    result = build_search_index(config_path, data_root)
    for record in result["records"]:
        assert record["ide"] != "dummy"


def test_build_search_index_records_are_deterministically_sorted(populated_data: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = populated_data
    
    # Build index twice and verify they're identical
    result1 = build_search_index(config_path, data_root)
    result2 = build_search_index(config_path, data_root)
    
    assert result1["records"] == result2["records"]


def test_build_search_index_sorts_by_ide_name_then_version(populated_data: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = populated_data
    result = build_search_index(config_path, data_root)
    
    # Verify ordering: Test IDE One (1.0.0, 1.1.0) should come before Test IDE Two (2.0.0)
    ides_in_order = [r["ide_name"] for r in result["records"]]
    first_test_ide_one_idx = ides_in_order.index("Test IDE One")
    first_test_ide_two_idx = ides_in_order.index("Test IDE Two")
    assert first_test_ide_one_idx < first_test_ide_two_idx


def test_build_search_index_includes_all_required_fields(populated_data: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = populated_data
    result = build_search_index(config_path, data_root)
    
    assert len(result["records"]) > 0
    for record in result["records"]:
        assert "ide" in record
        assert "ide_name" in record
        assert "version" in record
        assert "release_date" in record
        assert "url" in record
        assert "snippet" in record


def test_build_search_index_metadata_includes_version_counts(populated_data: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = populated_data
    result = build_search_index(config_path, data_root)
    
    metadata = result["metadata"]
    assert "generated_at" in metadata
    assert "ide_version_counts" in metadata
    assert metadata["ide_version_counts"]["Test IDE One"] == 1
    assert metadata["ide_version_counts"]["Test IDE Two"] == 1


def test_build_search_index_metadata_includes_newest_release_date_per_ide(
    tmp_config: tuple[pathlib.Path, pathlib.Path],
) -> None:
    config_path, data_root = tmp_config
    ide_dir = data_root / "test-ide-1"
    ide_dir.mkdir(parents=True, exist_ok=True)
    (data_root / "test-ide-2").mkdir(parents=True, exist_ok=True)
    releases = [
        ("1.0.0", "2026-03-01", ["- Copilot feature"]),
        ("2.0.0", "2026-05-20", []),  # no Copilot snippets, still a collected release
        ("3.0.0", None, ["- Undated Copilot feature"]),
        ("4.0.0", "not-a-date", ["- Copilot feature"]),
    ]
    for version, release_date, mentions in releases:
        (ide_dir / f"{version}.json").write_text(
            json.dumps({
                "ide": "test-ide-1",
                "version": version,
                "release_date": release_date,
                "url": f"https://example.com/{version}",
                "copilot_mentions": mentions,
            }),
            encoding="utf-8",
        )
    (ide_dir / "index.json").write_text(
        json.dumps([{"release_date": "2099-01-01"}]), encoding="utf-8"
    )

    metadata = build_search_index(config_path, data_root)["metadata"]

    assert metadata["ide_last_updated"] == {
        "test-ide-1": "2026-05-20",
        "test-ide-2": None,
    }


def test_release_history_counts_releases_not_snippets(
    tmp_config: tuple[pathlib.Path, pathlib.Path],
) -> None:
    config_path, data_root = tmp_config
    ide_dir = data_root / "test-ide-1"
    ide_dir.mkdir(parents=True)
    releases = [
        ("1", "2025-12-01", ["Copilot chat", "Copilot edits"]),
        ("2", "2025-12-31", []),
        ("3", "2026-02-01", []),
        ("4", None, ["Undated Copilot"]),
        ("5", "2026-02-30", []),
        ("6", "not-a-date", []),
    ]
    for version, date, mentions in releases:
        (ide_dir / f"{version}.json").write_text(json.dumps({
            "version": version,
            "release_date": date,
            "url": f"https://example.com/{version}",
            "copilot_mentions": mentions,
        }), encoding="utf-8")
    (ide_dir / "index.json").write_text(json.dumps({
        "version": "index",
        "release_date": "2099-01-01",
        "url": "https://example.com",
    }), encoding="utf-8")

    history = build_search_index(config_path, data_root)["metadata"]["ide_release_history"]

    assert history == {
        "test-ide-1": {"months": {"2025-12": 2, "2026-02": 1}},
        "test-ide-2": {"months": {}},
    }


def test_build_search_index_tolerates_malformed_json(populated_data: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = populated_data
    
    # Add a malformed JSON file
    (data_root / "test-ide-1" / "malformed.json").write_text("{ invalid json", encoding="utf-8")
    
    # Should not crash, just warn and continue
    result = build_search_index(config_path, data_root)
    # Should still have records from valid files
    assert len(result["records"]) > 0


def test_build_search_index_tolerates_missing_data_dir(populated_data: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = populated_data
    
    # Remove data directory for test-ide-2
    import shutil
    shutil.rmtree(data_root / "test-ide-2")
    
    # Should not crash
    result = build_search_index(config_path, data_root)
    # Should still have records from test-ide-1
    for record in result["records"]:
        assert record["ide"] == "test-ide-1"
    assert result["metadata"]["ide_last_updated"] == {
        "test-ide-1": "2026-01-15",
        "test-ide-2": None,
    }


def test_build_search_index_skips_files_missing_required_fields(tmp_config: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = tmp_config
    (data_root / "test-ide-1").mkdir(parents=True, exist_ok=True)
    
    # Release missing version
    incomplete = {
        "ide": "test-ide-1",
        "release_date": "2026-01-01",
        "url": "https://example.com",
        "copilot_mentions": ["something"],
    }
    (data_root / "test-ide-1" / "incomplete.json").write_text(
        json.dumps(incomplete), encoding="utf-8"
    )
    
    result = build_search_index(config_path, data_root)
    # Should be empty since the release is missing 'version'
    assert len(result["records"]) == 0


def test_build_search_index_includes_records_with_null_release_date(tmp_config: tuple[pathlib.Path, pathlib.Path]) -> None:
    config_path, data_root = tmp_config
    (data_root / "test-ide-1").mkdir(parents=True, exist_ok=True)

    release = {
        "ide": "test-ide-1",
        "version": "1.0.0",
        "release_date": None,
        "url": "https://example.com/releases/1.0.0",
        "copilot_mentions": ["- Copilot feature without a release date"],
    }
    (data_root / "test-ide-1" / "1.0.0.json").write_text(
        json.dumps(release), encoding="utf-8"
    )
    (data_root / "test-ide-1" / "missing-release-date.json").write_text(
        json.dumps({
            "ide": "test-ide-1",
            "version": "1.1.0",
            "url": "https://example.com/releases/1.1.0",
            "copilot_mentions": ["- Missing release_date should still be skipped"],
        }),
        encoding="utf-8",
    )

    result = build_search_index(config_path, data_root)

    assert result["records"] == [
        {
            "ide": "test-ide-1",
            "ide_name": "Test IDE One",
            "version": "1.0.0",
            "release_date": None,
            "url": "https://example.com/releases/1.0.0",
            "snippet": "Copilot feature without a release date",
        }
    ]


@pytest.mark.parametrize("invalid_date", ["", 0, False])
def test_build_search_index_skips_falsy_non_null_release_date(
    tmp_config: tuple[pathlib.Path, pathlib.Path], invalid_date: object
) -> None:
    config_path, data_root = tmp_config
    (data_root / "test-ide-1").mkdir(parents=True, exist_ok=True)
    (data_root / "test-ide-1" / "1.0.0.json").write_text(
        json.dumps({
            "ide": "test-ide-1",
            "version": "1.0.0",
            "release_date": invalid_date,
            "url": "https://example.com/releases/1.0.0",
            "copilot_mentions": ["- Invalid release date should be skipped"],
        }),
        encoding="utf-8",
    )

    result = build_search_index(config_path, data_root)

    assert result["records"] == []


def test_backfill_respects_custom_data_root(tmp_path: pathlib.Path) -> None:
    config_path = tmp_path / "ides.yml"
    data_root = tmp_path / "custom-data"
    eclipse_dir = data_root / "eclipse"
    eclipse_dir.mkdir(parents=True, exist_ok=True)

    config_path.write_text(
        "ides:\n"
        "  - id: eclipse\n"
        "    name: Copilot for Eclipse\n"
        "    data_dir: eclipse\n"
        "    fetcher: eclipse\n",
        encoding="utf-8",
    )

    release = {
        "version": "1.0.0",
        "body_markdown": "### Added\n- New feature\n### Fixed\n- Bug fix\n",
        "copilot_mentions": [],
    }
    (eclipse_dir / "1.0.0.json").write_text(json.dumps(release), encoding="utf-8")

    updated = backfill(config_path, data_root)

    assert updated == 1
    backfilled = json.loads((eclipse_dir / "1.0.0.json").read_text(encoding="utf-8"))
    assert backfilled["copilot_mentions"] == ["- New feature", "- Bug fix"]


def test_backfill_uses_default_paths(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    app_dir = tmp_path / "data" / "copilot-app"
    app_dir.mkdir(parents=True)
    (config_dir / "ides.yml").write_text(
        "ides:\n"
        "  - id: copilot-app\n"
        "    data_dir: data/copilot-app\n",
        encoding="utf-8",
    )
    release_path = app_dir / "1.0.0.json"
    release_path.write_text(
        json.dumps({"body_markdown": "- Projects coordinate work", "copilot_mentions": []}),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "scripts.backfill_copilot_mentions.__file__",
        str(tmp_path / "scripts" / "backfill_copilot_mentions.py"),
    )

    assert backfill() == 1
    assert json.loads(release_path.read_text(encoding="utf-8"))["copilot_mentions"] == [
        "- Projects coordinate work"
    ]
    assert backfill() == 0


def test_copilot_app_backfill_indexes_all_features(tmp_path: pathlib.Path) -> None:
    config_path = tmp_path / "ides.yml"
    data_root = tmp_path / "data"
    app_dir = data_root / "copilot-app"
    app_dir.mkdir(parents=True)
    config_path.write_text(
        "ides:\n"
        "  - id: copilot-app\n"
        "    name: GitHub Copilot app\n"
        "    data_dir: data/copilot-app\n"
        "    fetcher: copilot_app\n",
        encoding="utf-8",
    )
    release = {
        "version": "1.0.0",
        "release_date": "2026-01-01",
        "url": "https://example.com/releases/1.0.0",
        "body_markdown": "### Added\n- Copilot session\n- Projects coordinate work\n",
        "copilot_mentions": ["- Copilot session"],
    }
    (app_dir / "1.0.0.json").write_text(json.dumps(release), encoding="utf-8")
    fallback = {
        **release,
        "version": "1.0.1",
        "body_markdown": "- Search history",
        "copilot_mentions": [],
    }
    (app_dir / "1.0.1.json").write_text(json.dumps(fallback), encoding="utf-8")

    before_backfill = build_search_index(config_path, data_root)["records"]
    assert any(record["snippet"] == "Search history" for record in before_backfill)
    assert backfill(config_path, data_root) == 2
    assert backfill(config_path, data_root) == 0
    snippets = [record["snippet"] for record in build_search_index(config_path, data_root)["records"]]
    assert snippets == ["Copilot session", "Projects coordinate work", "Search history"]
