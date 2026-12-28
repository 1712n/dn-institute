# How to prepare your trade file

A CSV is a spreadsheet saved as a text file. Download `trades-template.csv` to see six example trades, or fill in `trades-template-empty.csv` with your own trades.

Each row must describe a **completed trade**. Do not include orders that were never completed or orders that were cancelled.

## The six details we need

| Column in the template | What it means | Example |
| --- | --- | --- |
| time_exchange | When the trade happened | 2026-01-01T10:00:00.000Z |
| price | Price for one unit of the asset being traded | 101.25 |
| base_amount | Number of units traded | 0.75 |
| taker_side | BUY if the account accepting an existing order bought; SELL if it sold | BUY |
| user_taker_id | ID of the account that accepted the existing order | account-001 |
| user_maker_id | ID of the account that placed that existing order | account-002 |

An exchange calls the account placing an order a **maker** and the account accepting it a **taker**. Either can be the buyer. Do not guess these roles from the account numbers: use the information from your data source.

You can keep your own column names. The website lets you choose which column contains each detail.

## Before uploading

1. Save the spreadsheet as UTF-8 CSV, with column names in the first row. Commas, semicolons or tabs can separate the columns.
2. Write decimals with a dot, such as `0.75`. Prices and amounts must be greater than zero. Do not include currency symbols or thousands separators.
3. Keep account IDs as text so that `00123` does not become `123`.
4. Use dates like the example above. `Z` means UTC. You can use explicit timezone offsets instead, such as `+01:00`. If the source does not give a timezone, do not invent one. Do not mix timestamps with and without timezone information.
5. Check one market at a time, such as BTC-USDT. If your file contains several markets, select the relevant column and market name on the website.
6. Keep the original records. Repeated rows are kept unless the source confirms they are duplicates. Rows that cannot be read are saved separately with a reason; they are not silently repaired.

## What happens after the check?

- `normalized.csv` contains the rows the analysis could read, in a consistent format, with original row numbers.
- `quarantine.csv` contains the rows left out and the reason for each.
- `manifest.json` records the file fingerprint, column choices, settings and which accounts were checked.

The sample's six trades show the format. There are too few to trigger most default checks, and they are not examples of suspicious activity. The blank template needs trades added before it can be analyzed.

The invented practice file is different: it contains one deliberately unreadable row to demonstrate how rows are saved separately.

## How much analysis does my file get?

Your file uses the general checks for repeated trading, group relationships and similar timing. The complete investigation on the original challenge file also includes deeper checks written for that particular file. The website keeps these two types of analysis clearly identified.
