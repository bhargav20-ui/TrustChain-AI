# Build verification report

This report reflects checks performed while assembling this package. Re-run the commands below in the target environment before a hackathon submission or public deployment.

## Verification performed

- Python compilation: passed (`python -m compileall -q .`).
- Unit / integration tests: **21 passed** (`python -m pytest -q`).
- Synthetic benchmark: **8 cases** executed (`python scripts/run_evaluation.py`).
- Binary decisions: 4 of 8 cases (50% decision coverage).
- Selective accuracy: 4 of 4 binary decisions matched the synthetic expected labels (100% selective accuracy on this small synthetic set only).
- SQLite health check: passed; all required tables present.
- SQLite backup: created and verified with `PRAGMA integrity_check = ok`.

The benchmark deliberately includes abstentions. Report decision coverage alongside selective accuracy. A high selective accuracy on a small synthetic subset is not evidence of real-world accuracy; the bundled sample data is not a representative validation set.

## UI verification limitation

The environment used to assemble this ZIP did not have Streamlit installed, and package-index access was unavailable, so the browser UI could not be launched here. `app.py` passed Python compilation, but the full Streamlit interaction flow still needs a local run after dependencies are installed.

## Re-run

```bash
python -m pip install -r requirements.txt
python -m compileall -q .
python -m pytest -q
python scripts/run_evaluation.py
streamlit run app.py
```

The generated machine-readable benchmark output is written to `data/benchmark_report.json`.
