# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 0.2.x | Yes |
| 0.1.x | Security fixes only |

## Built-in Protections

- **Local-only storage**: MemRouter stores all data locally in `~/.agent-memory/mem.db` and makes zero outbound network calls.
- **Secret rejection**: `store.add()` and `harvest.base.emit()` reject entries matching common secret patterns (`sk-*`, `ghp_*`, `gho_*`, `xox*`, `api_key=...`) before persistence.
- **Backup before edit**: `mem inject` creates timestamped backups under `~/.agent-memory/backups/` before modifying any agent instruction file.

## Reporting a Vulnerability

If you discover a security issue—such as a secret-filter bypass, path traversal, or unintended file overwrite—please **do not** open a public issue with exploit details. Instead, use GitHub's private vulnerability reporting on this repository or contact the maintainer directly via GitHub. We aim to acknowledge reports within 72 hours.
