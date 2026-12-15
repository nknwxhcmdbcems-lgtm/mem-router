# Changelog

All notable changes to **MemRouter** are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]
- Added open-source governance docs (`CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, and GitHub Issue/PR templates).

## [0.2.0] - 2026-12-15
### Added
- **Claude Code adapter (`claude_code`)**: harvests `$CLAUDE_HOME/CLAUDE.md` and `projects/*/memory/*.md` with YAML frontmatter type mapping and marker-block stripping; adds `$CLAUDE_HOME/CLAUDE.md` as a managed injection target.
- **Cursor adapter (`cursor`)**: harvests `$CURSOR_HOME/rules/*.{mdc,md}` (respecting `alwaysApply`) and legacy `.cursorrules`; adds `$CURSOR_HOME/rules/mem-router.mdc` as a managed injection target.
- Dedicated unit test suite (`tests/test_harvest_claude_cursor.py`) covering Claude Code and Cursor parsing, marker stripping, secret filtering, and idempotent harvesting (43 tests total).

## [0.1.0] - 2026-12-15
### Added
- Initial zero-dependency open-source release built on Python 3.10+ stdlib and SQLite FTS5.
- CJK bigram + ASCII tokenization, exact/near-duplicate collapsing, and 2-source auto-promotion.
- Collectors and marker-bounded hot-memory injectors for Codex, Hermes, DeepSeek Harness (DSH), WorkBuddy, and Obsidian.
- Built-in secret-rejection gate (`sk-*`, `ghp_*`, `xox*`, `api_key=`) and automatic timestamped backups (retains last 10 snapshots per file).
- Cross-platform GitHub Actions CI matrix (Ubuntu & Windows, Python 3.10–3.12).
