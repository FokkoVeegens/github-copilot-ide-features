# GitHub Copilot features per IDE

[![CI](https://github.com/FokkoVeegens/github-copilot-ide-features/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/FokkoVeegens/github-copilot-ide-features/actions/workflows/ci.yml)

This repository collects release notes for GitHub Copilot features across different IDEs. Scheduled GitHub Actions workflows collect the release notes from the official IDEs and IDE extensions/plugins and store these in json files.

## Usage

The repository contains a **Skill** that can be used along with GitHub Copilot or another AI coding assistant to query the collected release notes data. For example, you can ask:

`/find-feature Next Edit Suggestions (NES)`

It would then return a summary of the release notes for that feature across all IDEs, including which IDE versions support it. The repository data is updated daily by scheduled GitHub Actions workflows, so you can be confident that the information is up to date. Pull the latest changes in this repository before asking the Skill so you have the latest data.

## Website

The repository hosts a **searchable feature matrix** on GitHub Pages at [https://FokkoVeegens.github.io/github-copilot-ide-features/](https://FokkoVeegens.github.io/github-copilot-ide-features/).

### How it works

- Enter a keyword or exact phrase (minimum 3 characters) to search across Copilot feature mentions in all IDEs. Matching is case-insensitive and only finds whole words, not parts of words.
- Results are shown as one row per IDE release that mentions the feature (IDE, version, date released, feature description), grouped by IDE and sorted oldest first. IDEs with no matching release notes are collapsed into a single "N/A" row at the bottom.
- Clicking on a version badge links to the official release notes.
- The **Only launch announcements** filter (enabled by default) hides mentions that describe incremental changes or fixes. Uncheck the box to see all mentions.
- The GitHub logo in the header links to this repository.
- The disclaimer's **the data on this site** link opens a dedicated source directory for every supported IDE. It links to the official release notes, plugin version histories, and feature matrices used by the collectors, including the Xcode changelog and both SSMS release-note sources. The footer also links to the directory next to Privacy.

The source directory is maintained in `site/sources.html`; keep its links aligned with the fetcher endpoints in `config/ides.yml`, using readable source pages rather than API or raw-file URLs.

Each source row also shows a **Last updated** date: the release date of the newest release collected for that IDE, taken across all of its sources (for example both SSMS sources). `scripts/build_search_index.py` writes these dates to `meta.json` as `ide_last_updated` (IDE id → `YYYY-MM-DD`, or `null` when no dated release exists). `site/sources.js` shows each date relative to today (for example "2 days ago"), with the exact date in `dd-MMM-yyyy` format as a hover tooltip. Without JavaScript or a known date, the cell reads "Not available".

Each source has its own **Releases per month** bar chart. All charts show the current month and previous five months, with a shared vertical scale and zero-release months included. Counts are always visible above each bar, including zeros, with month labels underneath; tooltips work across the full month column rather than just the bar. The chart's accessible name includes the count for every month. The build writes `ide_release_history` to `meta.json`, keyed by IDE id, with `months` (`YYYY-MM` → release count). These counts include collected releases without searchable Copilot snippets and count each release once regardless of its number of snippets. Records without a valid release date (such as the `0.0.0`/`0.0.1` placeholder columns from the docs feature matrix for Xcode and Vim/Neovim) are left out entirely. Charts require JavaScript.

### Running the site locally

In VS Code, use **Run and Debug** with the `Open Website` launch configuration, or run the `Run website locally` task from **Tasks: Run Task**. This installs Python requirements, rebuilds the search index, and serves the site at [http://localhost:8000/](http://localhost:8000/).

To run the same steps manually:

```bash
# Install Python dependencies
python -m pip install -r requirements.txt

# Build the search index
python -m scripts.build_search_index --output site

# Serve locally
python -m http.server -d site 8000

# Visit http://localhost:8000/
```

The site is a pure client-side application: HTML, CSS, and ES module JavaScript. It loads a pre-built search index at page load and performs all searching in the browser.

The published site loads the [Umami Cloud](https://umami.is/) tracking script for cookie-free usage analytics. Tracking is limited to `fokkoveegens.github.io` via `data-domains`, so local previews and tests do not send analytics; the site keeps working when the script is blocked. A `search` event records the trimmed query after a one-second pause, the visible result count, and whether launch-only filtering is enabled. View search terms under the site's **Events** report in Umami and break down the `search` event by its `query` property. The footer links to `site/privacy.html`, which explains what is collected and offers an opt-out toggle (it sets Umami's `umami.disabled` flag in local storage).

## Repository layout

```
config/ides.yml              – single source of truth for IDE configuration
data/<ide>/<version>.json    – one JSON file per release; presence = already processed
data/<ide>/index.json        – auto-generated index of all versions with metadata
scripts/run.py               – CLI entry point
scripts/build_search_index.py – Build search index for the GitHub Pages site
scripts/common/              – shared utilities (config, HTTP, extraction, I/O)
scripts/fetchers/            – one module per IDE
site/                        – static GitHub Pages site (HTML, CSS, JavaScript)
site/images/                 – site favicon and IDE logos
site/responsive.spec.mjs     – Playwright browser tests for the responsive layout
tests/                       – pytest test suite
```

Fetcher endpoints are configured centrally in [config/ides.yml](config/ides.yml), including `source_url` and any per-IDE URL templates or canonical plugin URLs needed by a fetcher.
The Visual Studio 2026 fetcher uses `history_url` to resolve dates missing from release notes (Stable rows first, then LTSC rows). If neither page provides a date for a version, that version is skipped with a warning instead of failing the run, and is retried on the next scheduled fetch.

### Index files

Each IDE directory contains an automatically-generated `index.json` file that provides a quick reference to all available versions. The index contains an array of objects with the following properties. Releases whose source does not provide an exact date use `null` and are listed after dated releases.

```json
[
  {
    "version": "1.122.0",
    "release_date": "2026-05-28",
    "filename": "1.122.0.json"
  }
]
```

The index is sorted by `release_date` in descending order (newest first) and is regenerated each time the fetch workflow runs.

## Supported IDEs

| ID | Name |
|----|------|
| `eclipse` | Copilot for Eclipse |
| `copilot-cli` | GitHub Copilot CLI |
| `copilot-app` | GitHub Copilot App |
| `jetbrains` | GitHub Copilot for JetBrains |
| `xcode` | GitHub Copilot for Xcode |
| `vim-neovim` | GitHub Copilot for Vim/Neovim |
| `vs-code` | GitHub Copilot for VS Code |
| `visual-studio-2022` | Visual Studio 2022 |
| `visual-studio-2026` | Visual Studio 2026 |

## Running a fetcher locally

```bash
pip install -r requirements.txt

# Fetch (or update) release notes for a single IDE:
python -m scripts.run --ide xcode

# Set GITHUB_TOKEN for higher API rate limits (recommended):
GITHUB_TOKEN=ghp_... python -m scripts.run --ide eclipse
```

Re-running the same command is safe: existing files are never overwritten (idempotent).

### GitHub token scopes

The fetchers that call the GitHub REST API (Eclipse, GitHub Copilot CLI, and GitHub Copilot app) only read **public** repositories, so no specific OAuth scopes are required. Xcode also reads a public GitHub changelog. GitHub Actions provides its own `GITHUB_TOKEN` to every fetch workflow; locally, supplying a token is optional.

| Token type | Required scopes |
|-----------|----------------|
| Personal access token (classic) | *(none — leave all scopes unchecked)* |
| Fine-grained PAT | `Public Repositories (read-only)` access (the default) |
| GitHub Actions `GITHUB_TOKEN` | Default permissions are sufficient; no extra configuration needed |

Without a token the API allows **60 requests per hour per IP address**. Authenticated requests have higher limits, which depend on the token type. Tokens are sent only to known GitHub HTTPS hosts, not third-party sources. Rate-limited requests are retried up to four times with exponential backoff, respecting `Retry-After` and rate-limit reset headers; a requested wait over one hour fails instead of retrying early.

## Running the tests

```bash
pip install -r requirements.txt
ruff check scripts tests
pytest
node --test site/search.test.mjs

# Browser tests (responsive layout)
npm ci
npx playwright install chromium
npx playwright test
```

**Python**: Both `ruff` and `pytest` must pass before committing.  
**JavaScript**: All Node.js tests in `site/search.test.mjs` must pass.  
**Browser**: The Playwright tests in `site/responsive.spec.mjs` render the real page in Chromium and verify the table layout on wide viewports and the stacked card layout below 600px.
GitHub Actions CI runs the same test suite on pushes to `main`, pull requests, and manual dispatches. Pushes and pull requests that change only files under `data/` skip CI; changes outside `data/` still trigger it, even when release-note updates are included. Manual dispatches always run. The Pages workflow still tests, builds, and deploys data updates. CI also runs `python -m compileall scripts tests` as a fast syntax check before `pytest`.

## Output format

Each file under `data/<ide>/` follows the JSON schema defined in `scripts/common/schema.json`. Key fields:

| Field | Description |
|-------|-------------|
| `ide` | IDE identifier matching `config/ides.yml` |
| `version` | Normalised version string (e.g. `0.16.0`) |
| `release_date` | ISO-8601 date (`YYYY-MM-DD`), or `null` when the source has no exact date |
| `body_markdown` | Full release notes as Markdown |
| `copilot_mentions` | Lines from the notes matching a Copilot/AI heuristic |
| `source` | How the data was obtained (`api`, `feed`, `html`, …) |
| `neovim_era` | Vim/Neovim-only era key (for example `neovim-latest`, `neovim-2024`) |

## GitHub Pages configuration

The website is deployed from GitHub Actions to GitHub Pages. To configure it for a new repository:

1. **Settings → Pages** → Set *Build and deployment* → **Source = GitHub Actions** (not "Deploy from a branch")
2. **Settings → Environments** → Confirm `github-pages` environment exists; optionally restrict to `main` branch
3. **Settings → Actions → General** → Ensure workflow permissions allow OIDC (usually default; no change needed)
4. **Deploys**: `deploy-pages.yml` runs on pushes to `main` affecting `data/`, `site/`, `scripts/`, or `config/ides.yml`, and nightly at 23:00 UTC. The nightly run picks up release-note PRs merged with `GITHUB_TOKEN`, which do not trigger the push event. You can also trigger it manually on `main` via **Actions**; manual runs on other branches test and build without deploying.
5. **Site URL**: `https://<owner>.github.io/<repo-name>/` — all relative URLs in the site use `./` to work correctly from the sub-path
