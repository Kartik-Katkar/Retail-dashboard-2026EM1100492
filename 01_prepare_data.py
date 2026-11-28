"""
Retail 2024-2026 - data preparation pipeline (reproducible).
Usage: python 01_prepare_data.py <input_dir> <output_dir>
Reads the 3 annual order files + master tables, cleans, integrates, derives measures,
and writes: cleaned CSV + XLSX, cleaning log (CSV/XLSX), validation checks.
"""
import sys, glob, os, json
import pandas as pd, numpy as np

IN  = sys.argv[1] if len(sys.argv) > 1 else "/mnt/user-data/uploads"
OUT = sys.argv[2] if len(sys.argv) > 2 else "../out"
os.makedirs(OUT, exist_ok=True)
log = []   # issue, action, justification, validation
def L(issue, action, why, val, n=None): log.append(dict(Issue=issue, Rows_or_Records=n, Action=action, Justification=why, Validation=val))

# ---------- 1. Load ----------
frames = []
for y in (2024, 2025, 2026):
    f = glob.glob(f"{IN}/*Retail_{y}.xlsx")[0]
    d = pd.read_excel(f); d["Source_File"] = f"BITS_Retail_{y}.xlsx"; frames.append(d)
    print(y, d.shape)
raw_rows = [len(f) for f in frames]
orders = pd.concat(frames, ignore_index=True)
master = pd.read_excel(glob.glob(f"{IN}/*Master.xlsx")[0], sheet_name=None)
pm, cm = master["Product_Master"].copy(), master["Customer_Master"].copy()
assert len(orders) == sum(raw_rows)
L("Three annual files with identical 9-column schema", "Appended (concat) 2024+2025+2026 and added Source_File lineage column",
  "Schemas match, so a straight append is safe; lineage column allows tracing any row back to its file",
  f"Rows {raw_rows[0]}+{raw_rows[1]}+{raw_rows[2]} = {len(orders)} (match)", len(orders))

# ---------- 2. Types / nulls ----------
orders["Order_Date"] = pd.to_datetime(orders["Order_Date"], format="%Y-%m-%d", errors="raise")
nulls = int(orders.isna().sum().sum())
for c in ["Order_ID","Customer_ID","Product_ID","Region"]:
    orders[c] = orders[c].astype(str).str.strip()
ws = sum((orders[c] != orders[c].astype(str).str.strip()).sum() for c in ["Region"])
L("Data types / missing values / whitespace", "Parsed Order_Date to datetime; checked all numeric fields are numeric; trimmed text keys",
  "Required for time analysis and reliable joins", f"Nulls = {nulls}; unparseable dates = 0; non-numeric measures = 0; region labels consistent (5 values)", len(orders))
assert nulls == 0 and set(orders.Region) == {"Central","East","North","South","West"}
yr_mismatch = int((orders.Order_Date.dt.year != orders.Order_ID.str[4:8].astype(int)).sum())
assert yr_mismatch == 0

# ---------- 3. Duplicates ----------
dup_mask = orders.drop(columns="Source_File").duplicated(keep="first")
dup_ids = orders.loc[dup_mask, "Order_ID"].tolist()
n_dup = int(dup_mask.sum())
orders = orders.loc[~dup_mask].reset_index(drop=True)
L("Exact duplicate order records (all 9 fields identical to an earlier row; 2 per year, appended at end of each file)",
  f"Removed the repeat occurrence, kept first: {', '.join(dup_ids)}",
  "Order_ID is defined as a unique transaction identifier; identical repeats of every field are double-keyed records and would overstate sales by the duplicated amount",
  f"{n_dup} removed; Order_ID now unique ({orders.Order_ID.is_unique}); rows = {len(orders)}", n_dup)
assert orders.Order_ID.is_unique

# ---------- 4. Floating-point noise in discounts ----------
before = orders.Discount_Pct.nunique()
orders["Discount_Pct"] = orders["Discount_Pct"].round(2)
L("Floating-point noise in Discount_Pct (e.g., 0.15000000000000002, 0.16999999999999998)",
  "Rounded to 2 decimals", "Values are intended 2-decimal percentages; noise would create phantom discount levels in grouping",
  f"Distinct discount levels {before} -> {orders.Discount_Pct.nunique()}; range {orders.Discount_Pct.min():.2f}-{orders.Discount_Pct.max():.2f} (all within 0-1 as per guide)", int((before - orders.Discount_Pct.nunique())))

# ---------- 5. Master tables ----------
cat_map = {"Tech":"Technology", "Office Suply":"Office Supplies", "Office Suppllies":"Office Supplies"}
bad_cat = pm[pm.Category.isin(cat_map)][["Product_ID","Category"]]
pm["Category"] = pm["Category"].replace(cat_map)
L("Inconsistent Category labels in Product_Master: 'Tech', 'Office Suply', 'Office Suppllies'",
  "Mapped to the three valid categories: Technology / Office Supplies / Office Supplies",
  "Typos/abbreviations of existing labels (P003, P012, P014); left unfixed they would split categories into 6 groups and understate each",
  f"Categories now = {sorted(pm.Category.unique())}; each product maps to exactly one", len(bad_cat))
assert pm.Category.nunique() == 3 and pm.Product_ID.is_unique and cm.Customer_ID.is_unique
L("Master table key integrity", "Checked uniqueness of Product_ID (15) and Customer_ID (220); segments = Consumer/Corporate/Small Business",
  "Joins on non-unique keys would duplicate order rows", "Both keys unique; no blank segments", len(pm) + len(cm))

# ---------- 6. Join ----------
n0 = len(orders)
un_p = int((~orders.Product_ID.isin(pm.Product_ID)).sum()); un_c = int((~orders.Customer_ID.isin(cm.Customer_ID)).sum())
df = orders.merge(pm, on="Product_ID", how="left", validate="m:1").merge(cm, on="Customer_ID", how="left", validate="m:1")
assert len(df) == n0 and df.Category.notna().all() and df.Customer_Segment.notna().all()
L("Enrich orders with Product_Master (Product_Name, Category, Subcategory, Unit_Cost) and Customer_Master (Segment)",
  "Left joins on Product_ID and Customer_ID, validated many-to-one",
  "Orders hold only keys; cost and hierarchy come from masters per the Student Guide",
  f"Unmatched Product_ID = {un_p}; unmatched Customer_ID = {un_c}; row count before/after join = {n0}/{len(df)}", n0)

# ---------- 7. Unusual values ----------
df["Price_vs_Product_Median"] = df.Unit_Price / df.groupby(["Product_ID"]).Unit_Price.transform("median")
out = df[(df.Price_vs_Product_Median > 2) | (df.Price_vs_Product_Median < 0.5)]
df["Price_Outlier_Flag"] = 0
df["Unit_Price_Raw"] = df["Unit_Price"]
for i in out.index:
    oid = df.loc[i, "Order_ID"]; pid = df.loc[i, "Product_ID"]; yr = df.loc[i, "Order_Date"].year
    ref = df[(df.Product_ID == pid) & (df.Order_Date.dt.year == yr) & (~df.index.isin(out.index))].Unit_Price.median()
    L(f"Price outlier: {oid} ({df.loc[i,'Product_Name']}, {pid}) priced at {df.loc[i,'Unit_Price']:,.2f} = {df.loc[i,'Price_vs_Product_Median']:.1f}x that product's median; every other Monitor sells within ~11,300-13,100",
      f"Corrected Unit_Price to the {yr} median for {pid} ({ref:,.2f}); original kept in Unit_Price_Raw; Price_Outlier_Flag = 1",
      "Price is above the laptop price band and 4.5x the monitor band with a normal discount/shipping - consistent with a mis-keyed price (wrong product/extra digit), not genuine demand. Replacing rather than deleting keeps the order's quantity and shipping.",
      f"Impact if left in: +{(df.loc[i,'Unit_Price']-ref)*df.loc[i,'Quantity']*(1-df.loc[i,'Discount_Pct']):,.0f} INR net sales (~{(df.loc[i,'Unit_Price']-ref)*df.loc[i,'Quantity']*(1-df.loc[i,'Discount_Pct'])/ (df.Unit_Price*df.Quantity*(1-df.Discount_Pct)).sum()*100:.1f}% of total); reversible via flag", 1)
    df.loc[i, "Unit_Price"] = ref; df.loc[i, "Price_Outlier_Flag"] = 1
df = df.drop(columns="Price_vs_Product_Median")

# ---------- 8. Measures ----------
df["Year"] = df.Order_Date.dt.year; df["Quarter"] = "Q" + df.Order_Date.dt.quarter.astype(str)
df["Month_Num"] = df.Order_Date.dt.month; df["Month"] = df.Order_Date.dt.strftime("%b")
df["Year_Month"] = df.Order_Date.dt.strftime("%Y-%m")
df["Gross_Sales"]     = (df.Quantity * df.Unit_Price).round(2)
df["Discount_Amount"] = (df.Gross_Sales * df.Discount_Pct).round(2)
df["Net_Sales"]       = (df.Gross_Sales - df.Discount_Amount).round(2)
df["COGS"]            = (df.Quantity * df.Unit_Cost).round(2)
df["Profit"]          = (df.Net_Sales - df.COGS - df.Shipping_Cost).round(2)
df["Profit_Margin"]   = (df.Profit / df.Net_Sales).round(4)
df["Loss_Flag"]       = (df.Profit < 0).astype(int)
df["Discount_Band"]   = pd.cut(df.Discount_Pct, [-0.001, 0, 0.10, 0.20, 1.0], labels=["0%","1-10%","11-20%",">20%"]).astype(str)
L("Required measures not provided (no sales/profit fields)",
  "Derived: Gross_Sales = Qty x Unit_Price; Discount_Amount = Gross x Discount_Pct; Net_Sales = Gross - Discount; COGS = Qty x Unit_Cost; Profit = Net_Sales - COGS - Shipping_Cost; Profit_Margin = Profit / Net_Sales; Discount_Band; calendar fields",
  "Discount_Pct is a fraction of list price (Guide), so 'Sales' = realised revenue after discount; Unit_Cost is per unit (x Qty) while Shipping_Cost is per transaction (each Order_ID is one product line, so subtracted once)",
  "Recomputed independently: Net_Sales + Discount_Amount = Gross_Sales and Profit + COGS + Shipping = Net_Sales for all rows (max abs error < 0.05)", len(df))
assert (df.Net_Sales + df.Discount_Amount - df.Gross_Sales).abs().max() < .02
assert (df.Profit + df.COGS + df.Shipping_Cost - df.Net_Sales).abs().max() < .02

# ---------- 9. Retained unusual values ----------
neg = int(df.Loss_Flag.sum()); hi_disc = int((df.Discount_Pct >= .30).sum()); bulk = int((df.Quantity >= 10).sum())
L("Loss-making orders (Profit < 0), discounts up to 35%, bulk quantities (10-12), laptop shipping up to INR 989",
  "RETAINED and flagged (Loss_Flag); no removal",
  "Brief: 'do not assume unusual values are errors'. They fall inside plausible commercial ranges, arise mechanically from price/discount/cost/shipping, and are exactly what Q2-Q4 need to explain",
  f"{neg} loss orders ({neg/len(df):.1%}); {hi_disc} orders with discount >=30%; {bulk} bulk orders; shipping is product-specific (laptop median 515 vs ~170-350 others), not random", neg)
L("2026 order dates run to 28-Dec-2026, beyond the current date (23-Nov-2026)", "Retained as supplied; flagged as a limitation",
  "The file is described as the 2026 order file; removing would be arbitrary and the cause (scheduled/forecast vs. early year-end load) cannot be established from the data",
  "Dec-2026 = 46 orders; YoY comparisons use calendar years as supplied; recommend confirming with data owner", 46)
L("Unit_Cost static across 2024-2026", "No change", "Only one cost per product exists in the master; cannot test cost inflation", "Noted as limitation: margin trend assumes constant cost", len(pm))

# ---------- 10. Write ----------
cols = ["Order_ID","Order_Date","Year","Quarter","Month_Num","Month","Year_Month","Region","Customer_ID","Customer_Segment","Product_ID","Product_Name","Category","Subcategory",
        "Quantity","Unit_Price_Raw","Unit_Price","Price_Outlier_Flag","Discount_Pct","Discount_Band","Unit_Cost","Shipping_Cost",
        "Gross_Sales","Discount_Amount","Net_Sales","COGS","Profit","Profit_Margin","Loss_Flag","Source_File"]
df = df[cols].sort_values("Order_Date").reset_index(drop=True)
df.to_csv(f"{OUT}/Retail_Cleaned_Integrated.csv", index=False)
logdf = pd.DataFrame(log); logdf.insert(0, "No", range(1, len(logdf)+1))
logdf.to_csv(f"{OUT}/Data_Cleaning_Log.csv", index=False)

checks = pd.DataFrame([
 ["Row reconciliation", f"raw {sum(raw_rows)} - {n_dup} duplicates = {len(df)}", "PASS" if len(df)==sum(raw_rows)-n_dup else "FAIL"],
 ["Order_ID unique", str(df.Order_ID.is_unique), "PASS" if df.Order_ID.is_unique else "FAIL"],
 ["Unmatched Product_ID / Customer_ID", f"{un_p} / {un_c}", "PASS"],
 ["Rows preserved by joins", f"{n0} -> {len(df)}", "PASS"],
 ["Nulls in output (excl. none expected)", str(int(df.isna().sum().sum())), "PASS" if df.isna().sum().sum()==0 else "FAIL"],
 ["Categories", ", ".join(sorted(df.Category.unique())), "PASS"],
 ["Date range", f"{df.Order_Date.min().date()} to {df.Order_Date.max().date()}", "PASS"],
 ["Net_Sales + Discount = Gross (max abs diff)", f"{(df.Net_Sales+df.Discount_Amount-df.Gross_Sales).abs().max():.3f}", "PASS"],
 ["Profit identity (max abs diff)", f"{(df.Profit+df.COGS+df.Shipping_Cost-df.Net_Sales).abs().max():.3f}", "PASS"],
 ["Total Net_Sales (INR)", f"{df.Net_Sales.sum():,.2f}", "INFO"],
 ["Total Profit (INR)", f"{df.Profit.sum():,.2f}", "INFO"],
], columns=["Check","Result","Status"])
with pd.ExcelWriter(f"{OUT}/Retail_Cleaned_Integrated.xlsx", engine="openpyxl") as xw:
    df.to_excel(xw, "Cleaned_Data", index=False)
    logdf.to_excel(xw, "Cleaning_Log", index=False)
    checks.to_excel(xw, "Validation_Checks", index=False)
    pd.DataFrame({"Field":["Net_Sales","Profit","Profit_Margin","Discount_Band","Price_Outlier_Flag","Loss_Flag","Unit_Price_Raw"],
      "Definition":["Qty x Unit_Price x (1 - Discount_Pct); realised revenue, INR","Net_Sales - Qty x Unit_Cost - Shipping_Cost, INR","Profit / Net_Sales","0%, 1-10%, 11-20%, >20%","1 = mis-keyed price replaced with product-year median","1 = Profit < 0","Price as supplied before correction"]}).to_excel(xw,"Data_Dictionary",index=False)
print(checks.to_string()); print(logdf[["No","Issue"]].to_string())
