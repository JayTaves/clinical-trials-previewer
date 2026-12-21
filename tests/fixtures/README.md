# Test fixtures

Full ClinicalTrials.gov records (contacts stripped), chosen for edge cases. `normalized/` holds the expected `normalize()` output, generated with `uv run python -m pipeline.normalize --write-fixtures tests/fixtures` and reviewed by hand. The web app's parity test uses the same files.

- `NCT06590857`: combined Phase 1/2, recruiting
- `NCT07853703`: phase NA feasibility; HbA1c criteria
- `NCT07760649`: observational registry, future start
- `NCT06421636`: Phase 2 terminated with whyStopped
- `NCT01941563`: Phase 3, month-precision start, mixed intervention types
- `NCT00993538`: status UNKNOWN, phase NA
- `NCT05776160`: expanded access, no phase
