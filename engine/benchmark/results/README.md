# Results

The files in this folder come from the current harness. Each run has a JSON file with every measurement, a readable `.md`, and for ClickHouse the schema it used.

- `*-10m-run3*` and `10m-run3-*.md`: 10M logs and 10M spans, with all three systems on one machine. This is a test of the harness, not a scored run.
- `equivalence-stock.md` and `equivalence-tuned.md`: the check that ClickHouse and Olly give the same answers.

`run1/` and `run2/` hold two earlier runs at 100M logs and 20M spans. They used earlier versions of the harness (commits `21dafab` and `8bad952`). Those versions measured cold runs, the phase under load and several SQL forms differently. The files are kept as history. Do not compare their numbers with the current ones.
