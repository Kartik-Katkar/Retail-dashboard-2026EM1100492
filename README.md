# Retail Sales & Profitability Dashboard (2024–2026)

This folder contains a self-contained interactive HTML dashboard and the files used to rebuild it from the cleaned CSV.

## Open the dashboard locally

Double-click `index.html` or open it in a modern browser. The dashboard uses HTML, CSS and JavaScript and does not need a server or Python to run.

The entry page is `index.html`, which GitHub Pages can serve directly.

## Rebuild the dashboard after changing the cleaned CSV

Install Python and pandas, then run:

```bash
python -m pip install pandas
python build_dashboard.py BITS_Retail_Cleaned_Integrated.csv template.html index.html
```

This replaces the embedded order data in `index.html` using the rows in the cleaned CSV.

## Files

- `index.html` — ready-to-publish dashboard; all dashboard data is embedded in this file.
- `template.html` — dashboard layout and chart code, with a placeholder for data.
- `build_dashboard.py` — portable script to insert cleaned data into the template.
- `Retail_Cleaned_Integrated.csv` — cleaned dataset used by the dashboard.
- `Data_Cleaning_Log.csv` — record of data-quality issues and actions.
- `01_prepare_data.py` — original preparation pipeline. To rerun it, the three annual order workbooks and the master workbook supplied for the course are also required.

## Note

The supplied 2026 dataset includes 46 orders dated in December 2026. As of 28 November 2026, these dates are in the future and should be described as a limitation until confirmed.
