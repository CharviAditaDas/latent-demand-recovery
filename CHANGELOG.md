# Changelog

All notable changes are recorded here. Dates are ISO-8601.

## [Unreleased]

### Phase 0: architecture and methodology freeze (2026-09-26)
- Created a private repository with `main` as the only authoritative branch.
- Added the frozen methodology specification, research questions, assumption register,
  experiment protocol and registry specification, validation rules,
  computation/thermal policy and dataset manifest specification.
- Added the repository skeleton (`src/ldr`, `configs`, `tests`, `artifacts`, `db`, `app`, `scripts`).

### Phase 1: dataset acquisition (2026-09-26)
- Added `scripts/download_dataset.py` and `scripts/verify_dataset.py`. They pin revision
  `01a4be637d72261d180f14a96c3c1aec8c0c1e1e` and verify SHA-256 against the Hugging Face LFS pointers.
