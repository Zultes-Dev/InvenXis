# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- GitHub Actions CI (backend tests + coverage, frontend build & lint)
- Issue and pull request templates
- Security policy and contributing guidelines
- `GET /api/categorias/` exposes the product and supplier categories from the model choices

### Fixed
- Product and supplier forms no longer offer automotive categories (Llantas, Frenos, Aceites...); both now load the backend catalog, so the UI cannot send values the API rejects
- Product stock filter now sends the canonical values (`normal`, `bajo`, `sin_stock`); previously it sent display labels and the API ignored the filter
- Product/supplier search now uses the documented `search` parameter (with `q` kept as an alias); previously the API read only `q` and the UI sent `search`
- Sales list now filters by `estado`; previously the API accepted the parameter and silently returned every sale
- Unknown `estado`/`estado_stock` values return `400` with the allowed values instead of an unfiltered list

## [1.1.0] - 2026-08-19

### Added
- Django REST Framework backend with JWT authentication (SimpleJWT)
- Products, suppliers, purchase orders, and sales modules with automatic stock deduction
- Dashboard with KPIs, recent activity, and Chart.js visualizations
- PDF and Excel report exports
- React 19 + Vite + TypeScript single-page application with dark/light mode
- Automated backend test suite (pytest + factory-boy)
- Professional documentation (README, community and security guidelines)

## [1.0.0] - 2026-07-23

### Added
- Initial Django application with server-rendered templates
- SQLite development database, seed data command, and MIT license