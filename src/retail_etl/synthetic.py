"""Generate a workbook and PDF that share the source files' layout and quirks.

Brands, suppliers and figures are invented. Nothing is derived from real sales.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from .schema import SOURCE_COLUMNS

SUPPLIERS = ["Karoo Spirits", "Atlantic Cellars", "Highveld Drinks", "Protea Trading", "TBC", 7041]
# Includes a number and a boolean, which is how Excel stores names such as "1850" and "True".
BRANDS = [
    "Blue Crane", "Table Rock", "Old Harbour", "Veld Fire", "Silver Mist", "Red Dune",
    "Cape Lantern", "Storm River", "Quiver Tree", "Night Heron", "Copper Kloof", 1850, True,
]  # fmt: skip
CATEGORIES = {"Whisky": 260, "Gin": 230, "Brandy": 170, "Vodka": 130, "Liqueurs": 120, "Rum": 140}
SEGMENTS = ["Proprietary", "Premium", "Super Premium", "Sub Proprietary", "Sub-Proprietary"]
VARIANTS = ["Classic", "Reserve", "Citrus", "Berry", "Gold"]
SIZES = {0.75: "750ML", 1.0: "1000ML", 0.2: "200ML", 0.375: "375ML"}
PROVINCES = {
    "Gauteng": 9, "Western Cape": 7, "KwaZulu-Natal": 5, "Eastern Cape": 3, "Limpopo": 1.5,
    "Free State": 1.2, "North West": 1.2, "Export": 0.8, "Unknown": 0.2,
}  # fmt: skip
CUSTOMERS = {"Retailer 1": 1.8, "Retailer 2": 2.4, "Retailer 3": 3.1}
EMPTY_MONTHS = 6  # leading months that hold rows but no sales
SEASON = {"201912": 2.4, "202004": 0.03, "202005": 0.05, "202007": 0.35}


def _products(rng: np.random.Generator, count: int) -> pd.DataFrame:
    rows = []
    for sku in rng.choice(np.arange(1000, 30000), count, replace=False):
        brand = BRANDS[rng.integers(len(BRANDS))]
        category = str(rng.choice(list(CATEGORIES)))
        size = float(rng.choice(list(SIZES), p=[0.7, 0.1, 0.1, 0.1]))
        gap = "  " if rng.random() < 0.03 else " "
        name = f"{brand}{gap}{rng.choice(VARIANTS)} {category}"
        rows.append(
            {
                "Brand Category": category,
                "Brand Segment": str(rng.choice(SEGMENTS, p=[0.45, 0.2, 0.15, 0.1, 0.1])),
                "Brand Supplier/Manufacturer": SUPPLIERS[rng.integers(len(SUPPLIERS))],
                "Brand Group": brand,
                "Brand SKU Id": int(sku),
                "Brand Name": name,
                "Brand Name (Full)": f"{name} {SIZES[size]}",
                "Brand Volume": size,
                "Brand Pack Type": "Bottle",
                "Origin Country": str(rng.choice(["South Africa", "Scotland", "Unknown"])),
                "Style": str(rng.choice(["N/A", "Blend"], p=[0.8, 0.2])),
                "price": CATEGORIES[category] * size / 0.75 * rng.uniform(0.7, 1.5),
                "popularity": rng.pareto(1.3) + 0.05,
            }
        )
    return pd.DataFrame(rows)


def generate(rows: int = 20_000, seed: int = 7) -> pd.DataFrame:
    """Return rows in source layout, unique by customer, month, province and product."""
    rng = np.random.default_rng(seed)
    months = pd.period_range("2019-05", "2020-10", freq="M").strftime("%Y%m").tolist()
    products = _products(rng, max(12, rows // 300))
    combos = len(CUSTOMERS) * len(months) * len(PROVINCES) * len(products)
    picked = np.sort(rng.choice(combos, min(rows, combos), replace=False))
    customer, month, province, product = np.unravel_index(
        picked, (len(CUSTOMERS), len(months), len(PROVINCES), len(products))
    )
    df = products.iloc[product].reset_index(drop=True)
    df["Customer"] = np.array(list(CUSTOMERS))[customer]
    df["Sale YYYYMM"] = np.array(months, dtype=int)[month]
    df["Sale MM"] = df["Sale YYYYMM"] % 100
    df["Province"] = np.array(list(PROVINCES))[province]

    level = (
        df["popularity"]
        * df["Customer"].map(CUSTOMERS)
        * df["Province"].map(PROVINCES)
        * df["Sale YYYYMM"].astype(str).map(SEASON).fillna(1.0)
    )
    qty = np.ceil(level * rng.lognormal(1, 0.4, len(df))).astype(int)
    value = (qty * df["price"] * rng.normal(1, 0.04, len(df))).round(2)

    credit = rng.random(len(df)) < 0.0005
    qty = np.where(credit, -np.minimum(qty, 40), qty)
    value = np.where(credit, -np.abs(value).clip(upper=9000), value)
    value = np.where(rng.random(len(df)) < 0.0002, -value, value)  # sign errors
    failed_load = (df["Customer"] == "Retailer 1") & (df["Sale YYYYMM"] == 202008)
    empty = (month < EMPTY_MONTHS) | failed_load
    df["Qty"] = np.where(empty, 0, qty)
    df["Total Value Excl"] = np.where(empty, 0.0, value).round(2)
    return df[SOURCE_COLUMNS]


# Column widths in points and the columns Excel would right-align.
_WIDTHS = [20, 25, 18, 21, 27, 28, 27, 56, 42, 28, 14, 84, 96, 27, 28, 26, 14]
_NUMERIC = {"Sale YYYYMM", "Sale MM", "Total Value Excl", "Brand SKU Id", "Qty", "Brand Volume"}


def write_pdf(df: pd.DataFrame, path: Path) -> None:
    """Print one table per customer, letting tables run across page breaks."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen.canvas import Canvas

    size, step, left, top, bottom = 2.5, 3.37, 15.0, 735.0, 350.0
    edges = np.cumsum([left, *_WIDTHS]).tolist()
    # invariant=1 keeps the file byte-identical between runs.
    canvas = Canvas(str(path), pagesize=letter, invariant=1)
    y = top

    def advance() -> None:
        nonlocal y
        y -= step
        if y < bottom:
            canvas.showPage()
            y = top

    for _, table in df.groupby("Customer", sort=True):
        canvas.setFillColorRGB(0.12, 0.23, 0.37)
        canvas.rect(left, y - 0.8, edges[-1] - left, step, stroke=0, fill=1)
        canvas.setFillColorRGB(1, 1, 1)
        canvas.setFont("Helvetica", size)
        for i, name in enumerate(SOURCE_COLUMNS):
            canvas.drawCentredString((edges[i] + edges[i + 1]) / 2, y, name)
        advance()
        for row in table.itertuples(index=False):
            canvas.setFillColorRGB(0, 0, 0)
            canvas.setFont("Helvetica", size)
            for i, (name, value) in enumerate(zip(SOURCE_COLUMNS, row, strict=True)):
                if name in _NUMERIC:
                    canvas.drawRightString(edges[i + 1] - 0.4, y, f"{value:.10g}")
                else:
                    canvas.drawString(edges[i] + 0.4, y, str(value))
            advance()
    canvas.save()


def write_sources(folder: Path, rows: int = 20_000, pdf_rows: int = 320) -> tuple[Path, Path]:
    """Write source_sales.xlsx and a PDF print-out of a small part of it."""
    folder.mkdir(parents=True, exist_ok=True)
    df = generate(rows)
    workbook, pdf = folder / "source_sales.xlsx", folder / "source_sales.pdf"
    df.to_excel(workbook, sheet_name="data", index=False, engine="xlsxwriter")
    last_month = df[df["Sale YYYYMM"] == 202010]
    per_customer = max(1, pdf_rows // len(CUSTOMERS))
    write_pdf(last_month.groupby("Customer").head(per_customer), pdf)
    return workbook, pdf
