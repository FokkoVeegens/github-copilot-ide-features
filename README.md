# GitHub Copilot features by IDE

**When did a GitHub Copilot feature reach your IDE?** Daily jobs collect official release notes across IDEs and Copilot clients so you can compare versions without digging through separate changelogs.

[![Search the GitHub Pages feature matrix](https://img.shields.io/badge/Search_the_feature_matrix-GitHub_Pages-0969da?logo=github&logoColor=white)](https://fokkoveegens.github.io/github-copilot-ide-features/)

## Find a feature in your browser

Search the [feature matrix](https://fokkoveegens.github.io/github-copilot-ide-features/) for a feature such as **Next Edit Suggestions**. Compare matching releases across IDEs, click a version to open its official release notes, or uncheck **Only launch announcements** to include later mentions. The [source directory](https://fokkoveegens.github.io/github-copilot-ide-features/sources.html) shows where the data comes from.

[![The feature matrix showing Next Edit Suggestions search results across IDEs](docs/feature-matrix.png)](https://fokkoveegens.github.io/github-copilot-ide-features/)

## Get a more detailed answer with Copilot

Clone or update this repository, then open it in a GitHub Copilot client that supports repository agent skills. In chat, run:

```text
/find-feature Next Edit Suggestions
```

The [`find-feature` skill](.github/skills/find-feature/SKILL.md) reads the full release notes in your checkout, not just the site's matching snippets. It reports the first preview and stable versions separately for each IDE when the notes make that distinction. No local web server or fetcher is needed.

---

[Contributing and development setup](CONTRIBUTING.md)
