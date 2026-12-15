# Contributing to MemRouter

Thank you for your interest in contributing to **MemRouter**!

## Design Principles

Before submitting a PR, please keep our core constraints in mind:
1. **Zero external dependencies**: Core runtime and tests must rely solely on the Python 3.10+ standard library (`sqlite3`, `unittest`, etc.).
2. **Never corrupt user files**: Any file modification must stay strictly inside `<!-- mem-router:start --> ... <!-- mem-router:end -->` markers and create a timestamped backup beforehand.
3. **No secrets in memory**: New collectors must pass entries through `memrouter.harvest.base.emit()` so the secret-rejection gate stays enforced.
4. **Idempotency**: Running `mem harvest` or `mem inject` twice in a row must produce zero duplicate entries and zero file diffs.

## Local Development

```bash
git clone https://github.com/nknwxhcmdbcems-lgtm/mem-router.git
cd mem-router
python -m unittest discover -s tests -t . -v
```

## Adding a New Agent Adapter

1. Add a collector module under `memrouter/harvest/<agent>.py` implementing `parse(path: Path) -> list[Item]`.
2. Strip MemRouter's own injected marker block via `inject.strip_block(...)` before parsing to prevent feedback loops.
3. Register the source and optional injection target in `memrouter/config.py` and `memrouter/harvest/__init__.py`.
4. Add unit tests covering parsing, secret rejection, marker stripping, and harvest idempotency under `tests/`.
5. Update `README.md`, `README.zh-CN.md`, and `CHANGELOG.md`.

## Pull Request Checklist

- [ ] All unit tests pass (`python -m unittest discover -s tests -t . -v`).
- [ ] Zero third-party runtime dependencies added.
- [ ] No personal paths, credentials, or private data included in tests or fixtures.
