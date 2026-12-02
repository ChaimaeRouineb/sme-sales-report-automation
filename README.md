# SME sales report automation

Every month, each branch of a company sends its sales in its own file: one in Excel, one in CSV
with semicolons and decimal commas, one with English headers; dates written three different ways;
"Fès", "FES" and "Fez" for the same city; a few duplicated lines, missing quantities and typos.
Someone then spends a day cleaning it all by hand to build the monthly report.

This project does that in **one command**: it reads the raw branch files, cleans and validates
every line, logs every problem it finds, loads the valid rows into a SQL database, computes the
KPIs and produces a **formatted Excel workbook, a PDF report and an HTML dashboard**.

> **All data in this repository is synthetic.** The company ("Atlas Distribution"), its
> customers, products, prices, targets and sales are invented by
> [`scripts/generate_data.py`](scripts/generate_data.py) to look like what a Moroccan
> distributor's branches really send (amounts in MAD, six cities, French and English files).
> No real business data is used.

![HTML dashboard](docs/dashboard.png)

## Run it

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
sme-report run                    # latest month; or: sme-report run --month 2025-05
pytest                            # 64 tests
```

Output, in `output/`:

| File | For whom |
|---|---|
| `rapport_ventes_2025-06.xlsx` | Management and finance: summary with charts, monthly, products, customers, payments, data-quality log, and a **"Lignes à corriger"** tab listing every rejected line with its file, row and reason, to send back to the branches |
| `rapport_ventes_2025-06.pdf` | Two-page report to email ([page 1](docs/report_pdf_page1.png)) |
| `dashboard_2025-06.html` | Single self-contained page (no internet needed), light and dark mode, values on hover |
| `data_quality_2025-06.csv` | Every problem found, one line each |
| `sales.db` | SQLite database to query with any SQL tool |

The reports are in French, the working language of most Moroccan SMEs; the code and this
documentation are in English. GitHub Actions also produces the sample reports on every push
(download them from the run's artifacts).

## What the pipeline does

![Pipeline](docs/pipeline.png)

**Before** (lines from the synthetic Fès and Rabat files):

```text
2 juin 2025;FES-2506-0017;Supérette Al Fath FES-21;Fez;TH-001;12;42,00;Espèces
01-06-25;FES-2506-0054;Supérette Atlas FES-20;Fez;CO-002;20;24,00 MAD;Carte bancaire
2025-06-01,RAB-2506-0005,Épicerie Assalam RAB-05,rabat,TH-002,6,MAD 78.00,Virement
```

**After** (table `fact_sales`): one date format, one spelling per city, numeric amounts, and the
source file and row kept on every line.

1. **Read** Excel and CSV files (`,` or `;`, UTF-8 or Windows-1252) and map French or English
   column names to one schema.
2. **Clean and validate** each line. A rule either fixes the value and logs it, or sets the line
   aside and logs why. Nothing is dropped silently.
3. **Stop instead of publishing** if more than 20 % of the lines are rejected, or if the
   integrity checks after loading are not all zero (orphan product or city, amount ≠ quantity ×
   price, date outside its month).
4. **Load** into SQLite in a single transaction (all or nothing) and run the KPI queries in
   [`kpis.sql`](src/smereport/sql/kpis.sql).
5. **Report** in Excel (openpyxl), PDF (ReportLab) and HTML (Jinja2, inline SVG charts).

The rules and the database are described in the [data dictionary](docs/data_dictionary.md).

## Results on the sample data

Measured by `sme-report run` and the tests, on the synthetic data set committed here (seed 42):

| Measure | Value |
|---|---|
| Files read | 36 (6 branches × 6 months), 6,043 lines |
| Lines loaded | 5,637 (93.3 %) |
| Lines set aside for correction | 406 (duplicates 164, unreadable dates 65, invalid quantities 45, missing quantities 42, unknown products 36, abnormal prices 32, dates outside the month 22) |
| Lines fixed automatically | 74 (missing price from the catalogue 41, missing city from the file 33) |
| City names standardised | 4,455 |
| Injected problems detected | 480 of 480, with no other line flagged |
| KPIs cross-checked | revenue, invoices and year-to-date revenue computed in SQL equal the same totals computed independently with pandas |
| Run time | about 1 second on a laptop |

How to read the detection result: the generator injects known problems and records where (in
`data/ground_truth/`, which the pipeline never reads), and the tests check that each one is
caught. The rules were written knowing which kinds of problems the generator makes, so this is a
**regression test**, not proof that every problem in real files would be caught. Real files will
bring new cases; the rules are meant to be extended (each is a few lines in
[`cleaning.py`](src/smereport/cleaning.py)).

## Adapting it to a real company

* Put the branch files in a folder named `sales_<branch>_<YYYY-MM>.csv|xlsx`, with
  `products.csv` and `targets.xlsx` next to them, and run `sme-report run --raw <folder>`.
* New column names: add them to `COLUMN_ALIASES`. New cities: `CITIES` and `CITY_ALIASES`.
* New KPIs: add a query to `kpis.sql`; it is loaded by name.
* Scheduling: a monthly Windows Task Scheduler job or cron line running `sme-report run`.

## Project layout

```text
scripts/generate_data.py     synthetic branch files and the list of injected problems
src/smereport/
  cleaning.py                reading, parsing, validation rules, problem log
  database.py                SQLite schema load, KPI queries, integrity checks
  sql/schema.sql, kpis.sql
  report_data.py             KPIs and quality figures shared by the three reports
  charts.py                  PNG charts (Excel, PDF)
  excel_report.py, pdf_report.py, html_report.py, templates/
  pipeline.py                the `sme-report run` command
tests/                       parsers, cleaning against injected problems, KPIs, reports, CLI
data/raw/                    synthetic input files
data/ground_truth/           where problems were injected (tests only)
```

## Limitations

* Synthetic data: real files will contain problems the rules do not know yet.
* Returns, credit notes and VAT are not modelled.
* One currency (MAD) and one company; no user interface for editing rules.
* SQLite is enough for one company's monthly files; a larger volume would move to PostgreSQL.

## License

MIT.
