# US daily stock and ETF prices

The historical snapshot covers December 1, 2016 through November 30, 2026. It contains 1,304,055 daily bars for 556 of 562 requested symbols. The archive contains one CSV per available ticker with date, OHLC and provider-adjusted close where available. Missing dates and blank fields are preserved. See [coverage](snapshot/coverage.csv), [session annotations](snapshot/session_annotations.csv) and [documented listing ends](snapshot/boundaries.json).

Download the [historical ZIP](https://raw.githubusercontent.com/water80email/stock-data-usa/main/snapshot/daily_prices.zip). After the snapshot, new USD daily bars are stored in `data/daily/YYYY-MM-DD.csv` by US exchange session date. Each row has ticker, date, open, high, low, close, adjusted_close and volume. Historical prices come from the StockGPT recovery archive with mixed provider adjustment histories. Incremental rows come from Yahoo Finance daily charts and preserve the values available at collection time. Later corporate actions can change the vendor's historical adjusted series.

The publisher checks the exchange calendar, including holidays and early closes, and requests missing bars only after the regular session ends. During the close window the schedule requests a run every ten minutes, with additional overnight retries. GitHub can delay scheduled runs. Available symbols publish together, and later runs fill outstanding gaps. The updater tracks historical symbols with usable data except those with documented final sessions. The generated `data/status.json` lists complete sessions and symbols still missing on partial sessions.

## Reading from another GitHub Actions workflow

Public downloads require no repository secret. For a consistent snapshot across files, replace `main` with one commit SHA. This example reads AAPL history.

```yaml
- name: Read public US price history
  shell: bash
  run: |
    curl -fsSL --retry 3 https://raw.githubusercontent.com/water80email/stock-data-usa/main/snapshot/daily_prices.zip -o prices.zip
    unzip -p prices.zip AAPL.csv > AAPL.csv
```

For incremental data, read `https://raw.githubusercontent.com/water80email/stock-data-usa/main/data/status.json`, then request the CSV for the desired date from the same revision. A partial session may have no CSV yet if the provider has returned no valid bars.
