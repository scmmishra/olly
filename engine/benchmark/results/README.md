# Results

The files in this folder come from the current harness. Each run has a JSON file with every measurement, a readable `.md`, and for ClickHouse the schema it used.

- `*-10m-run4*` and `10m-run4-*.md`: 10M logs and 10M spans, with all three systems on one machine. This is a test of the harness, not a scored run.
- `*-ccx23-100m-run3*` and `ccx23-100m-run3-*.md`: the scored run at 100M logs and 100M spans. `REPORT.md` one folder up is its write-up.
- `*-ccx23-hard-10m*`: Olly and the tuned ClickHouse on the `hard` corpus at 10M logs and 10M spans, a sensitivity check.
- `equivalence-*.md`: the check that ClickHouse and Olly give the same answers, for both profiles, and for the hard corpus.

`run3/` holds the same test with the harness before (commit `97467ce`), when the `tuned` profile had `JSON` columns. Do not compare them with the current numbers.

`run1/` and `run2/` hold two earlier runs at 100M logs and 20M spans. They used earlier versions of the harness (commits `21dafab` and `8bad952`). Those versions measured cold runs, the phase under load and several SQL forms differently. The files are kept as history. Do not compare their numbers with the current ones.
