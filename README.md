# Retail sales ETL: Excel and PDF to one reconciled dataset

The same retail sales data arrives twice: as a messy Excel workbook and as a tiny-print PDF.
This project cleans both into an identical 14-column file, **proves the two agree**, and writes a
short analysis next to the cleaned data.

**Python · pandas · pdfplumber · Parquet · pytest · uv · GitHub Actions**

![Analysis sheet produced by the demo](docs/analysis.png)

*Output of the demo. All brands, retailers and figures are invented.*

## Try it

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed:

```bash
uv run retail-etl demo
```

This generates a source workbook and PDF, runs every step and writes the results to `demo/`.

No local setup? Choose **Code → Codespaces → Create codespace** and run the same command there.

## How it works

```mermaid
flowchart LR
    X["<b>Excel workbook</b><br/>17 mixed columns"] --> RX["<b>Read</b><br/>keep N/A as text"]
    P["<b>PDF print-out</b><br/>no lines or gaps"] --> RP["<b>Extract</b><br/>locate columns<br/>by position"]
    RX --> C["<b>Clean and validate</b><br/>202010 → 2020-10-01<br/>R 1,234.50 → 1234.5<br/>17 → 14 columns"]
    RP --> C
    C --> O["<b>Store</b><br/>CSV or Parquet<br/>+ run report"]
    O --> R["<b>Reconcile</b><br/>PDF = Excel<br/>in every column?"]
    C --> A["<b>Analyse</b><br/>findings, limits,<br/>chart"]

    classDef source fill:#E8EEF6,stroke:#1F3A5F,color:#1F3A5F
    classDef step fill:#FFFFFF,stroke:#2F6DB5,color:#1F2933
    classDef result fill:#E6F4EC,stroke:#2E7D4F,color:#1B4D31
    class X,P source
    class RX,RP,C step
    class O,R,A result
```

**[Full architecture](docs/architecture.md)**: what each stage changes and guarantees, with one row
shown before and after.

| Step | Code | Command |
|---|---|---|
| Clean the workbook | [`excel.py`](src/retail_etl/excel.py), [`clean.py`](src/retail_etl/clean.py) | `retail-etl excel source.xlsx out.csv` |
| Extract the PDF | [`pdf.py`](src/retail_etl/pdf.py) | `retail-etl pdf source.pdf out.csv` |
| Compare the outputs | [`reconcile.py`](src/retail_etl/reconcile.py) | `retail-etl reconcile pdf.csv excel.csv` |
| Write the analysis | [`analysis.py`](src/retail_etl/analysis.py) | `retail-etl analyse source.xlsx out.xlsx` |

Prefix each command with `uv run`. Outputs ending in `.csv` are pipe-delimited UTF-8; those ending in
`.parquet` keep dates and numbers typed, ready for a warehouse or DuckDB.

## Built for data teams and AI tools

- **Data contract:** [`output.schema.json`](docs/output.schema.json) describes every column's type and
  meaning. A test keeps it in step with the code.
- **Lineage:** each output comes with a JSON run report holding file hashes, row counts and every
  quality check.
- **Automation:** commands exit with a non-zero code on bad data or a mismatch, so a scheduler can
  stop on them.
- **AI agents:** [`AGENTS.md`](AGENTS.md) gives coding assistants the commands, code map and data rules.

## Problems worth solving

**A PDF table with no lines and no gaps.** Numbers are printed hard against the next column
(`782.56Vodka`), so standard table detection merges and splits cells. Header labels are centred in
their columns, though. Starting from the left edge of the header band, each column's right edge can
be calculated from its label. The last edge must land on the right edge of the band, which checks
the whole calculation.

**Names that are not text.** Excel stores a brand called "1850" as a number and "True" as a boolean.
Pandas string methods silently turn those into blanks. Here they are kept as text.

**Zeros that mean "missing".** Whole months of rows with zero sales would produce a spectacular and
false growth figure. The analysis detects them, leaves them out and says so.

**Failing loudly.** A value that cannot be interpreted stops the run with examples. Replacing it with
zero would give a file that looks finished and is wrong.

## Assumptions

- The source gives only a month, so dates use the first day of that month.
- Negative rows are treated as returns or credits. They are kept and counted.
- `Sub-Proprietary` and `Sub Proprietary` are treated as one segment. Similar brand-group spellings
  are counted for review, not changed.
- Exact duplicate rows are removed and counted.
- PDF extraction expects this print layout and rejects anything else. It does not read scans.

## Tests

```bash
uv run pytest
```

The generator reproduces the quirks above, so the tests know the right answer. GitHub Actions runs
them on Linux and Windows. Dependencies are locked in `uv.lock`.

## About this project

It began as a take-home data engineering exercise. The company, brief and data are deliberately not
included. AI assistance was used in development.

Copyright © 2026 Robynn Robyn. All rights reserved: you are welcome to read and run it for
evaluation, but not to reuse it. See [LICENSE](LICENSE).
