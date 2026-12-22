# PDF Table Extractor to Excel, CSV and JSON

**Who it's for:** anyone retyping numbers out of PDFs: bookkeepers with invoices and bank statements, analysts with reports and price lists, and developers or AI agents that need PDF tables as rows.

**What you get:** every table in each PDF as an **Excel workbook** (one sheet per table), optional **CSV files**, and **JSON rows**. This is what it returns for page 1 of the sample file in this Actor's repository, an invoice (the item also carries `sourceUrl` and the file links):

```json
{
  "page": 1,
  "table": 1,
  "rows": 5,
  "columns": 4,
  "detectedBy": "lines",
  "header": ["Item", "Qty", "Unit price", "Total"],
  "data": [
    ["Item", "Qty", "Unit price", "Total"],
    ["Soy candle", "2", "$24.00", "$48.00"],
    ["Gift box", "1", "$45.00", "$45.00"],
    ["Discount", "", "", "(5.00)"]
  ]
}
```

Page 2 of the same file is a bank statement with no ruling lines; it comes out the same way, found from the column alignment (`"detectedBy": "text"`). In the Excel file, values like `$24.00`, `1,234.50`, `(5.00)` and `12%` are stored as numbers, so they add up.

**What it costs:** **$5 per 1,000 PDF pages read** (less on higher Apify plans), so a 10-page statement costs about 5 cents. Pages without tables still count, so use the page range on long documents. Files that can't be read cost nothing.

## Run it in three steps

1. **Paste the PDF links** (one or many). For a password-protected PDF, add the password; it is stored as a secret.
2. **Optional:** pick pages (`1-3,5`), choose ruled tables, borderless tables or Auto, and set a minimum row count to skip tiny fragments.
3. **Press Start.** Each table is a dataset item with a link to the Excel file (`excelUrl`) and, if you asked for it, its CSV (`csvUrl`). All file links are also in the `OUTPUT` record.

## Limits, and what it does not do

- **No OCR.** Scanned PDFs (pictures of pages) have no text layer, so there is nothing to extract. Run them through OCR first.
- **PDFs must be reachable by URL** and no larger than 50 MB.
- **Borderless tables are found by alignment**, which can split or merge columns on messy layouts. If that happens, try "Ruled tables only" or "Borderless tables" in place of Auto.
- It extracts tables, not running text, forms or images.
- A file that can't be read gets an item with an `error` message; the run carries on with the rest.

## What it does to the cells

- Joins wrapped lines, drops empty rows and columns, pads ragged rows
- One sheet per table, named by page and table (`p2-t3` = page 2, table 3), with a styled header row

## Input example

```json
{
  "pdfUrls": [{ "url": "https://example.com/statement.pdf" }],
  "pages": "1-3",
  "strategy": "auto",
  "minRows": 2,
  "excelFile": true,
  "csvFiles": false
}
```

## Support

Open an issue on the Actor's Issues tab with a link to a sample PDF (remove any private data) and I'll take a look.
