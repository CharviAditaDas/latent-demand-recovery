# DemandLens — Reproducibility

## Principles
1. GitHub `main` is the source of truth for code, configuration, documentation, schemas, manifests and compact results.
2. The raw dataset is never committed. It is re-obtained from the pinned HF revision and verified by SHA-256.
3. Every run is recorded in the experiment registry (`docs/experiment_registry.md`).
4. Seeds are fixed in configuration before data is examined (D-005).

## Recreating the environment

```bash
git clone https://github.com/CharviAditaDas/latent-demand-recovery.git
cd latent-demand-recovery
python -m venv .venv && .venv\Scripts\activate    # (Linux: source .venv/bin/activate)
pip install -r requirements.txt && pip install -e .
cp .env.example .env    # then set LDR_DATASET_DIR
python scripts/download_dataset.py
python scripts/verify_dataset.py
```

## Resuming in a new Claude Code session
1. Open the local clone, or in a cloud session clone the repo.
2. Read `README.md` (phase status), `docs/decision_log.md` (open decisions), `docs/research_log.md` (latest progress) and `CHANGELOG.md`.
3. Continue from the last committed phase gate.

## Frozen identifiers

| Item | Value |
|---|---|
| Dataset | Dingdong-Inc/FreshRetailNet-50K v1.0 |
| Revision | 01a4be637d72261d180f14a96c3c1aec8c0c1e1e |
| train.parquet SHA-256 (HF LFS) | 6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d |
| eval.parquet SHA-256 (HF LFS) | 1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e |
