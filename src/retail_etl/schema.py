"""Column definitions shared by every step."""

# Order in which the source workbook (and its PDF print-out) lays out its columns.
SOURCE_COLUMNS = [
    "Customer",
    "Sale YYYYMM",
    "Sale MM",
    "Province",
    "Total Value Excl",
    "Brand Category",
    "Brand Segment",
    "Brand Supplier/Manufacturer",
    "Brand Group",
    "Brand SKU Id",
    "Qty",
    "Brand Name",
    "Brand Name (Full)",
    "Brand Volume",
    "Brand Pack Type",
    "Origin Country",
    "Style",
]

# The output contract: every column in order, with its type and meaning.
# docs/output.schema.json is generated from this with `retail-etl schema`.
CONTRACT = {
    "Sale YYYYMM": ("date", "First day of the sales month"),
    "Customer": ("string", "Customer group name"),
    "Province": ("string", "Province, or Export or Unknown"),
    "Brand Category": ("string", "Product category, e.g. Vodka"),
    "Brand Segment": ("string", "Price segment, e.g. Premium"),
    "Brand Supplier/Manufacturer": ("string", "Supplier name; TBC when not yet known"),
    "Brand Group": ("string", "Umbrella brand"),
    "Brand SKU Id": ("integer", "Product identifier"),
    "Brand Name": ("string", "Short product name"),
    "Brand Name (Full)": ("string", "Product name including its size"),
    "Brand Volume": ("number", "Container volume in litres"),
    "Brand Pack Type": ("string", "Container type, e.g. Bottle"),
    "Qty": ("integer", "Units sold; negative for returns"),
    "Total Value Excl": ("number", "Sales value in rand excluding VAT; negative for credits"),
}
OUTPUT_COLUMNS = list(CONTRACT)


def _columns(kind: str) -> list[str]:
    return [name for name, (column_type, _) in CONTRACT.items() if column_type == kind]


INTEGER_COLUMNS = _columns("integer")
DECIMAL_COLUMNS = _columns("number")
TEXT_COLUMNS = _columns("string")

# One row per customer, month, province and product.
KEY_COLUMNS = ["Sale YYYYMM", "Customer", "Province", "Brand SKU Id"]


def json_schema() -> dict:
    """Describe one output row as JSON Schema, for people, catalogues and AI tools."""
    properties = {}
    for name, (kind, meaning) in CONTRACT.items():
        # Only descriptive text may be blank; cleaning rejects a blank key or number.
        blank_allowed = kind == "string" and name not in KEY_COLUMNS
        field = {"type": ["string", "null"] if blank_allowed else kind, "description": meaning}
        if kind == "date":
            field |= {"type": "string", "format": "date"}
        properties[name] = field
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Cleaned retail sales row",
        "description": f"One row per {', '.join(KEY_COLUMNS)}.",
        "type": "object",
        "properties": properties,
        "required": OUTPUT_COLUMNS,
        "additionalProperties": False,
    }
