"""
Build the self-contained retail dashboard from the cleaned CSV.
Usage:
    python build_dashboard.py Retail_Cleaned_Integrated.csv template.html index.html
Requires pandas.
"""
import argparse
import json
from pathlib import Path
import pandas as pd

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", nargs="?", default="Retail_Cleaned_Integrated.csv")
    parser.add_argument("template", nargs="?", default="template.html")
    parser.add_argument("output", nargs="?", default="index.html")
    args = parser.parse_args()

    data = pd.read_csv(args.csv)
    required = [
        "Order_ID", "Year", "Month_Num", "Region", "Category", "Subcategory",
        "Customer_Segment", "Product_Name", "Discount_Pct", "Discount_Band",
        "Quantity", "Net_Sales", "Profit", "Gross_Sales", "Discount_Amount",
        "Profit_Margin"
    ]
    missing = [c for c in required if c not in data.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    records = []
    for r in data.itertuples(index=False):
        records.append({
            "id": str(getattr(r, "Order_ID")),
            "y": int(getattr(r, "Year")),
            "mo": int(getattr(r, "Month_Num")),
            "rg": str(getattr(r, "Region")),
            "ct": str(getattr(r, "Category")),
            "sc": str(getattr(r, "Subcategory")),
            "sg": str(getattr(r, "Customer_Segment")),
            "pn": str(getattr(r, "Product_Name")),
            "dp": round(float(getattr(r, "Discount_Pct")), 2),
            "db": str(getattr(r, "Discount_Band")),
            "q": int(getattr(r, "Quantity")),
            "s": round(float(getattr(r, "Net_Sales")), 2),
            "p": round(float(getattr(r, "Profit")), 2),
            "g": round(float(getattr(r, "Gross_Sales")), 2),
            "d": round(float(getattr(r, "Discount_Amount")), 2),
            "m": round(float(getattr(r, "Profit_Margin")), 4),
        })

    template = Path(args.template).read_text(encoding="utf-8")
    marker = "/*DATA*/[]"
    if marker not in template:
        raise ValueError(f"Template does not contain the expected marker: {marker}")
    html = template.replace(marker, json.dumps(records, separators=(",", ":"), ensure_ascii=False))
    Path(args.output).write_text(html, encoding="utf-8")
    print(f"Built {args.output} with {len(records):,} order records.")

if __name__ == "__main__":
    main()
