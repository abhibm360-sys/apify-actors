# PDF Table Extractor to Excel, CSV and JSON

Pull every table out of PDF files (invoices, bank statements, price lists, financial reports, timetables) and get them back as an **Excel workbook**, **CSV files** and **JSON rows** you can use in Google Sheets, Excel, databases or AI agents.

## What it does
- Reads one or many PDFs from URLs
- Finds **ruled tables** (drawn with lines) and **borderless tables** (columns lined up by text)
- Cleans the cells: joins wrapped lines, drops empty rows and columns, pads ragged rows
- Converts numbers like `1,234.50`, `$24.00`, `(45.00)` and `12%` so Excel can add them up
- Lets you pick pages (`1-3,5`) and skip tiny fragments with a minimum row count
- Opens password-protected PDFs if you supply the password (stored as a secret)

## Output
- **Dataset:** one item per table with the source URL, page number, table number, size, the header row and all rows (`data`).
- **Excel:** one `.xlsx` per PDF, one sheet per table (`p2-t3` = page 2, table 3), with a styled header row. The link is in each dataset item (`excelUrl`) and in the `OUTPUT` record.
- **CSV (optional):** one file per table (`csvUrl`).
- Files that can't be read get an item with an `error` message; the run carries on with the rest.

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

## Tips
- **Scanned PDFs** (pictures of pages) have no text layer, so there is nothing to extract. Run them through OCR first.
- If a borderless table comes out split or merged, try **Ruled tables only** or **Borderless tables** instead of Auto.
- Very large PDFs: use the page range to read only the pages you need.

## Pricing
You pay per PDF page read. Pages without tables still count, so use the page range on long documents.

## Support
Open an issue on the Actor's Issues tab with a link to a sample PDF (remove any private data) and I'll take a look.
