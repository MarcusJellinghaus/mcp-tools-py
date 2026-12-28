# Documentation Index

Complete documentation for MCP Tools Py.

---

## User Documentation

### Quick Start

| Document | Description |
|----------|-------------|
| [README](../README.md) | Project overview, features, and quick setup |
| [Installation Guide](../INSTALL.md) | Detailed installation instructions |

### Configuration

- **[Project Configuration](pyproject-configuration.md)** — How pylint and mypy read `pyproject.toml`, `[tool.mcp-tools-py]` subprocess timeouts, formatter selection and script folders (`script-directories`), migration from the old defaults, per-call overrides
- **[User Configuration](user-config.md)** — `[mcp_tools_py]` in `~/.mcp_coder/config.toml`: `pytest_workers` and `pylint_workers`, how `-n auto` and pylint's `--jobs` are sized
- **[Upgrade Notes](upgrade-notes.md)** — Behaviour changes to check when upgrading

### Python Best Practices

- **[Python Best Practices for Development with LLMs](python-best-practices/README.md)** — Which checks to use, why, and when to run them: maturity levels, tools and their configuration, CI and repository settings

---

## Technical Documentation

### Architecture & Design

- **[Architecture Overview](architecture/architecture.md)** — System architecture, layers, module patterns, and design decisions (Arc42)
- **[Architecture Maintenance](architecture/architecture-maintenance.md)** — Process for keeping architecture docs current
- **[Dependencies](architecture/dependencies/readme.md)** — Dependency management tools, contracts, and enforcement rules

### Testing & Quality

- Testing strategy and markers are documented in [Architecture Overview, Section 8](architecture/architecture.md#8-cross-cutting-concepts)

---

## Contributing

- **[CONTRIBUTING.md](../CONTRIBUTING.md)** — How to contribute, developer setup and checks
- Development setup instructions are in [INSTALL.md](../INSTALL.md) and [README.md](../README.md)
