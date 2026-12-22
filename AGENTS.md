# Guide for AI coding agents

Retail sales pipeline: Excel and PDF in, one validated 14-column dataset out.
Read [docs/architecture.md](docs/architecture.md) for the data flow.

## Commands

```bash
uv sync --locked                      # set up
uv run pytest                         # tests, about 10 seconds
uv run ruff check . && uv run ruff format --check .
uv run retail-etl demo                # full run on generated data, writes demo/
uv run retail-etl schema              # output contract as JSON Schema
```

## Where things live

| To change | Edit |
|---|---|
| Output columns, types or descriptions | `CONTRACT` in `src/retail_etl/schema.py`, then regenerate `docs/output.schema.json` |
| A cleaning rule or quality check | `src/retail_etl/clean.py` |
| PDF layout handling | `src/retail_etl/pdf.py` |
| File formats or the run report | `src/retail_etl/output.py` |
| Findings and workbook layout | `src/retail_etl/analysis.py` |
| Generated test data | `src/retail_etl/synthetic.py` |

## Rules

1. Never replace an unreadable value with zero, blank or a guess. Raise `DataError` with examples.
2. Cleaning rules must not depend on other rows in the file. Excel and PDF are cleaned separately and
   have to agree.
3. Keep names as text. Excel supplies some as numbers or booleans, and `.str` methods turn those
   into nulls.
4. Months with only zeros are missing data. Do not calculate growth from them.
5. Never commit real sales data or name the data's owner. Use `synthetic.py` for examples and tests.
6. A new cleaning rule needs a test, and `retail-etl demo` must still exit with code 0.

The code is all rights reserved. See [LICENSE](LICENSE).
