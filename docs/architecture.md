# Architecture

How data moves through the pipeline and what changes at each stage.

```mermaid
flowchart TB
    subgraph S1["1 · Sources"]
        direction LR
        X["<b>Excel workbook</b><br/>17 columns,<br/>mixed types"]
        P["<b>PDF print-out</b><br/>several tables<br/>across pages"]
    end
    subgraph S2["2 · Extract"]
        direction LR
        RX["<b>excel.py</b><br/>read cells,<br/>keep N/A as text"]
        RP["<b>pdf.py</b><br/>find column edges,<br/>place characters,<br/>join the tables"]
    end
    subgraph S3["3 · Clean and validate (clean.py)"]
        direction LR
        T["<b>Text</b><br/>1850 → '1850'<br/>trim spaces,<br/>one segment spelling"]
        N["<b>Dates and numbers</b><br/>202010 → 2020-10-01<br/>R 1,234.50 → 1234.5"]
        D["<b>Rows and columns</b><br/>drop duplicates,<br/>17 → 14 columns"]
        T --> N --> D
    end
    subgraph S4["4 · Store (output.py)"]
        direction LR
        O["<b>Clean data</b><br/>CSV or Parquet"]
        M["<b>Run report</b><br/>file hashes,<br/>counts, checks"]
    end
    STOP["<b>Stop with examples</b><br/>no guessing,<br/>no zero-filling"]
    R["<b>5 · Reconcile</b><br/>PDF = Excel<br/>in every column?"]
    A["<b>5 · Analyse</b><br/>findings, limits,<br/>chart, clean data"]

    X --> RX
    P --> RP
    S2 --> S3
    S3 -. "unreadable value" .-> STOP
    S3 --> S4
    S3 --> A
    S4 --> R

    classDef source fill:#E8EEF6,stroke:#1F3A5F,color:#1F3A5F
    classDef step fill:#FFFFFF,stroke:#2F6DB5,color:#1F2933
    classDef result fill:#E6F4EC,stroke:#2E7D4F,color:#1B4D31
    classDef stop fill:#FBE9E7,stroke:#B3402A,color:#7A2A1B
    classDef stage fill:#F6F8FA,stroke:#C5CDD6,color:#1F2933
    class X,P source
    class RX,RP,T,N,D step
    class O,M,R,A result
    class STOP stop
    class S1,S2,S3,S4 stage
```

Excel and PDF rows go through stage 3 **separately but with the same code**. That is what makes the
comparison in stage 5 meaningful.

## One row, before and after

An invented row from the demo workbook:

| Column | Source | Output | What happened |
|---|---|---|---|
| Sale YYYYMM | `202010` | `2020-10-01` | Month code to date |
| Customer | `Retailer 1` | `Retailer 1` | |
| Province | `Gauteng` | `Gauteng` | |
| Brand Category | `Rum` | `Rum` | |
| Brand Segment | `Sub-Proprietary` | `Sub Proprietary` | One spelling per segment |
| Brand Supplier/Manufacturer | `Karoo Spirits` | `Karoo Spirits` | |
| Brand Group | `1850` (a number) | `1850` (text) | Name kept, not blanked |
| Brand SKU Id | `29803` | `29803` | |
| Brand Name | `1850 Berry Rum` | `1850 Berry Rum` | |
| Brand Name (Full) | `1850 Berry Rum 1000ML` | `1850 Berry Rum 1000ML` | |
| Brand Volume | `1` | `1.0` | Decimal number |
| Brand Pack Type | `Bottle` | `Bottle` | |
| Qty | `4` | `4` | Moved to column 13 |
| Total Value Excl | `660.28` | `660.28` | Moved to column 14 |
| Sale MM, Origin Country, Style | `10`, `Unknown`, `N/A` | | Not in the contract |

## What each stage guarantees

| Stage | Guarantee | If it cannot be met |
|---|---|---|
| Extract | Every PDF line belongs to a table with a recognised header | Stops |
| Clean | Dates, numbers and key columns are present and valid | Stops and shows examples |
| Clean | Questionable but valid values are kept | Counted in the run report |
| Store | Output has the 14 columns in [`output.schema.json`](output.schema.json) | Stops |
| Reconcile | Every PDF row equals its Excel row | Exits with code 1 and counts differences by column |

## Run report

Each output gets a `<name>.report.json` beside it, so a file can be traced to its input:

```json
{
  "pipeline_version": "1.0.0",
  "finished_at": "2026-12-22T11:15:19+00:00",
  "source": { "file": "source_sales.pdf", "sha256": "8a1096cc…" },
  "output": { "file": "pdf_clean.csv", "sha256": "93ab2f23…" },
  "checks": { "rows read": 318, "exact duplicate rows removed": 0, "rows written": 318 }
}
```

(Shortened: the real report lists every check.)
