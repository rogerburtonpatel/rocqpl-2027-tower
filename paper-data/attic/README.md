# Superseded

Every script here measured or transcribed data for an earlier, three-checkpoint
version of the experiment. `collect-data.py` replaced all of them: it measures
all five corners, validates the diagram, and writes `paper/data/numbers.tex`
itself.

They are kept because they are the record of how the earlier numbers were
produced, not because anything still runs them. Nothing in the paper reads
their output.

| file | what it did | replaced by |
|---|---|---|
| `measure.py` | measured three checkpoints into `metrics.csv` | `collect-data.py` |
| `measure_library.py` | compared the two libraries into `library.csv` | `collect-data.py --library` |
| `collect.sh` | drove `measure.py` | `collect-data.py` |
| `tactic-names.py` | listed tactic names per checkpoint | the tactic table in `collect-data.py` |
| `gen-tables.py` | built `chart.csv`, `derived.csv`, `headline.csv` | `collect-data.py --emit` |
| `gen-timing.py` | built `tbl-timing.tex` from `timings.csv` | `collect-data.py --buildtime`, then `--emit` |
| `sync-data.sh` | copied `paper-data/*.csv` into `paper/data/` | `collect-data.py --emit` writes there directly |
| `check-numbers.py` | re-derived prose numbers from `metrics.csv` | `--emit` reports which macros it owns; `check-placeholders.py` checks the rest |

The stale CSVs they wrote are still in `paper-data/` and `paper/data/`:
`data.csv`, `metrics.csv`, `metrics-tactics.csv`, `library.csv`, and in
`paper/data/` also `chart.csv`, `derived.csv`, `headline.csv`, `timings.csv`,
`timing-macros.tex`. Nothing reads them.
