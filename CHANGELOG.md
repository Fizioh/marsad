# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- README describing the goal, planned MCP tools, roadmap and data sources.
- Contributing guide, code of conduct and security policy.
- Python package structure with ruff and pytest.
- Continuous integration for lint, unit tests and database tests.
- Local PostgreSQL + PostGIS (with raster support) through Docker Compose.
- Pre-commit hooks, including a Conventional Commits message check.
- Data licences and required attribution for GEBCO, EMODnet Bathymetry, Marine Regions and
  CelesTrak (`DATA_LICENSES.md`).
- Demonstration area polygon and depth control points with cited sources (`data/demo/`).
