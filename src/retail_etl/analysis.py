"""Write a workbook holding a short written analysis next to the cleaned data."""

from pathlib import Path

import pandas as pd
import xlsxwriter

VALUE = "Total Value Excl"


def _millions(value: float) -> str:
    return f"R{value / 1e6:,.1f}m"


def _share_table(sales: pd.DataFrame, column: str, top: int = 8) -> pd.DataFrame:
    totals = sales.groupby(column)[VALUE].sum().sort_values(ascending=False).head(top)
    return pd.DataFrame({VALUE: totals, "Share": totals / sales[VALUE].sum()}).reset_index()


def build_findings(df: pd.DataFrame) -> dict:
    """Compute every number and sentence shown on the analysis sheet."""
    by_month = df.groupby("Sale YYYYMM")[[VALUE, "Qty"]].sum()
    active = by_month.index[(by_month[VALUE] != 0) | (by_month["Qty"] != 0)]
    if active.empty:
        raise ValueError("no sales in the dataset")
    empty = by_month.index.difference(active)
    sales = df[df["Sale YYYYMM"].isin(active)]
    monthly = by_month.loc[active].reset_index()
    total = sales[VALUE].sum()

    peak = monthly.loc[monthly[VALUE].idxmax()]
    typical = monthly[VALUE].median()
    weak = monthly[monthly[VALUE] < typical / 2]

    per_customer = sales.pivot_table(
        index="Sale YYYYMM", columns="Customer", values=VALUE, aggfunc="sum"
    )
    gaps = [
        f"{customer} {month[:7]}"
        for customer in per_customer
        for month in per_customer.index
        if per_customer.at[month, customer] == 0
    ]
    absent = [
        f"{customer} {month[:7]}"
        for customer in per_customer
        for month in per_customer.index
        if pd.isna(per_customer.at[month, customer])
    ]

    products = sales.groupby("Brand SKU Id")[VALUE].sum().sort_values(ascending=False)
    top_n = max(1, round(len(products) * 0.1))
    category = _share_table(sales, "Brand Category")
    province = _share_table(sales, "Province")
    customer = _share_table(sales, "Customer")
    supplier = _share_table(sales, "Brand Supplier/Manufacturer")

    observations = [
        f"Sales total {_millions(total)} excl. VAT on {sales['Qty'].sum():,} units between "
        f"{active[0][:7]} and {active[-1][:7]}.",
        f"{peak['Sale YYYYMM'][:7]} is the peak month at {_millions(peak[VALUE])}, "
        f"{peak[VALUE] / typical:.1f} times the median month.",
        f"{category.iloc[0, 0]} leads the categories with {category['Share'][0]:.0%} of value; "
        f"the top three make up {category['Share'][:3].sum():.0%}.",
        f"{province.iloc[0, 0]} is the largest province ({province['Share'][0]:.0%}); "
        f"the top three make up {province['Share'][:3].sum():.0%}.",
        f"Sales are concentrated: the top 10% of products ({top_n:,} of {len(products):,}) "
        f"bring in {products.head(top_n).sum() / total:.0%} of value.",
    ]
    if len(weak):
        months = ", ".join(m[:7] for m in weak["Sale YYYYMM"])
        observations.append(f"Months below half the median: {months}.")

    limitations = []
    if len(empty):
        rows = int(df["Sale YYYYMM"].isin(empty).sum())
        limitations.append(
            f"{len(empty)} months ({empty[0][:7]} to {empty[-1][:7]}, {rows:,} rows) hold only "
            "zeros. They are treated as missing, not as zero sales, so no year-on-year growth "
            "is reported."
        )
    if gaps:
        limitations.append(
            f"Rows exist but every value is zero for: {', '.join(gaps)}. This looks like a failed "
            "load; that month's total and the customer's share are understated."
        )
    if absent:
        limitations.append(f"No rows at all for: {', '.join(absent)}.")
    if any(m[:7] in ("2020-04", "2020-05", "2020-07") for m in weak["Sale YYYYMM"]):
        limitations.append(
            "The weak 2020 months coincide with South Africa's COVID-19 alcohol sales bans. "
            "That is outside knowledge; the dataset itself does not show the cause."
        )
    limitations += [
        "Negative rows are assumed to be returns or credits and are kept in all totals.",
        "The source gives a month only; dates use the first day of that month.",
    ]
    return {
        "observations": observations,
        "limitations": limitations,
        "monthly": monthly,
        "tables": [category, province, customer, supplier],
    }


def write_workbook(df: pd.DataFrame, report: dict[str, int], path: Path) -> None:
    findings = build_findings(df)
    with xlsxwriter.Workbook(path) as book:
        sheet = book.add_worksheet("Analysis")
        title = book.add_format({"bold": True, "font_size": 16, "font_color": "#1F3A5F"})
        heading = book.add_format({"bold": True, "font_size": 12, "font_color": "#1F3A5F"})
        head = book.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "#FFFFFF"})
        head_right = book.add_format(
            {"bold": True, "bg_color": "#1F3A5F", "font_color": "#FFFFFF", "align": "right"}
        )
        wrap = book.add_format({"text_wrap": True, "valign": "top"})
        number = book.add_format({"num_format": "#,##0"})
        percent = book.add_format({"num_format": "0.0%"})

        sheet.hide_gridlines(2)
        sheet.set_column("A:A", 42)
        sheet.set_column("B:C", 17)
        sheet.set_column("D:D", 3)
        sheet.set_column("E:M", 10)
        sheet.write(0, 0, "Retail sales analysis", title)
        row = 2
        for name in ("observations", "limitations"):
            label = "Key observations" if name == "observations" else "Assumptions and limitations"
            sheet.write(row, 0, label, heading)
            row += 1
            for text in findings[name]:
                sheet.merge_range(row, 0, row, 12, f"•  {text}", wrap)
                sheet.set_row(row, 32 if len(text) > 175 else 17)
                row += 1
            row += 1

        chart_row = row
        monthly = findings["monthly"]
        sheet.write(row, 0, "Sales by month", heading)
        for col, name in enumerate(["Month", VALUE, "Qty"]):
            sheet.write(row + 1, col, name, head_right if col else head)
        first = row + 2
        for offset, (month, value, qty) in enumerate(monthly.itertuples(index=False)):
            sheet.write(first + offset, 0, month[:7])
            sheet.write(first + offset, 1, value, number)
            sheet.write(first + offset, 2, qty, number)
        last = first + len(monthly) - 1
        row = last + 2

        chart = book.add_chart({"type": "column"})
        chart.add_series(
            {
                "categories": ["Analysis", first, 0, last, 0],
                "values": ["Analysis", first, 1, last, 1],
                "fill": {"color": "#2F6DB5"},
                "gap": 60,
            }
        )
        chart.set_title({"name": "Sales value by month (R million)", "name_font": {"size": 12}})
        chart.set_legend({"none": True})
        chart.set_y_axis(
            {
                "num_format": '#,##0.0,,"m"',
                "major_gridlines": {"visible": True, "line": {"color": "#E3E3E3"}},
                "line": {"none": True},
            }
        )
        chart.set_x_axis({"num_font": {"rotation": -45}})
        chart.set_size({"width": 680, "height": 300})
        sheet.insert_chart(chart_row, 4, chart)

        for table in findings["tables"]:
            for col, name in enumerate(table.columns):
                sheet.write(row, col, name, head_right if col else head)
            for offset, (label, value, share) in enumerate(table.itertuples(index=False), 1):
                sheet.write(row + offset, 0, label)
                sheet.write(row + offset, 1, value, number)
                sheet.write(row + offset, 2, share, percent)
            row += len(table) + 2

        sheet.write(row, 0, "Data quality checks", head)
        sheet.write(row, 1, "Count", head_right)
        for offset, (name, count) in enumerate(report.items(), 1):
            sheet.write(row + offset, 0, name)
            sheet.write(row + offset, 1, count, number)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)

        # Writing rows directly is far quicker than DataFrame.to_excel on 450,000 rows.
        data = book.add_worksheet("Cleaned data")
        data.write_row(0, 0, df.columns, head)
        for index, values in enumerate(df.itertuples(index=False), 1):
            data.write_row(index, 0, values)
        data.freeze_panes(1, 0)
        data.autofilter(0, 0, len(df), len(df.columns) - 1)
        data.set_column(0, len(df.columns) - 1, 18)
