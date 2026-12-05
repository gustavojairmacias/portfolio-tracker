# Portfolio tracker for the Substack Portfolio page

Every weekday after the US market closes, a GitHub Action pulls closing prices and dividends, works out the total return of each position and of the S&P 500 over the same period, and writes four CSV files. Datawrapper reads those files straight from GitHub, so the tables and chart embedded on Substack update without you republishing anything.

```
positions.csv  ──(GitHub Action, 22:15 UTC Mon–Fri)──►  portfolio_live.csv  ─► Datawrapper table  ─┐
 (you edit)                                              summary.csv         ─► Datawrapper table  ─┼─► Substack Portfolio page
                                                         history.csv         ─► Datawrapper chart  ─┤
                                                         closed.csv          ─► Datawrapper table  ─┘
```

## How returns are calculated

- **Total return per position, in local currency:** (last close + dividends per share with an ex-date after your entry) ÷ your average entry price − 1. Dividends count as cash and aren't reinvested. Stock splits are handled automatically.
- **Benchmark:** the same total return for SPY (S&P 500 ETF), measured from each position's own entry date. "Excess" is your return minus that.
- **Portfolio figures:** a simple, equal-weighted average of the per-position returns. No weights or share counts are used or shown.

---

## 1. One-time setup on GitHub (about 10 minutes)

1. Create a free account at github.com if you don't have one. Then go to **New repository**, name it `portfolio-tracker` and set it to **Public**. Datawrapper can only read files from a public repository. Don't add a README.
2. On the empty repo page, click **uploading an existing file**. From the unzipped folder, drag in `README.md`, `requirements.txt` and the `data` and `scripts` folders, then click **Commit changes**.
3. The `.github` folder is hidden in macOS Finder, so create the workflow by hand. Go to **Add file → Create new file** and type this as the name: `.github/workflows/update-portfolio.yml`. Paste in the contents of that file from the zip and commit.
4. Go to **Settings → Actions → General → Workflow permissions**, choose **Read and write permissions** and save.
5. Go to **Actions → Update portfolio snapshot → Run workflow**. After about a minute, `data/` should contain `portfolio_live.csv`, `summary.csv`, `history.csv` and `closed.csv`.
6. Open `portfolio_live.csv` on GitHub and check that the *Last close* and *Total return %* figures look right compared with your broker.

Your data URLs follow this pattern. Replace `YOUR-USER` with your GitHub username:

```
https://raw.githubusercontent.com/YOUR-USER/portfolio-tracker/main/data/portfolio_live.csv
https://raw.githubusercontent.com/YOUR-USER/portfolio-tracker/main/data/summary.csv
https://raw.githubusercontent.com/YOUR-USER/portfolio-tracker/main/data/history.csv
https://raw.githubusercontent.com/YOUR-USER/portfolio-tracker/main/data/closed.csv
```

## 2. Datawrapper (one visual per CSV)

For each visual: **Create new → Table** (or **Chart**) → **Upload data** → **Link external dataset** → paste the raw URL → choose **Serve data file directly** (not "Use Datawrapper server", which stops updating after 30 days). Leave every cell unedited in *Check & Describe*, because cell edits break when fresh data loads.

### A. Open positions: `portfolio_live.csv` (Table)

In **Visualize → Columns**:
- **Company** and **Status** contain HTML: a link to the thesis and a colored status badge. Datawrapper renders them automatically.
- **Total return %**: number format `+0.0`, suffix `%`, and turn on **Show as bar**. Use your brand navy for positive values and a muted red for negative ones.
- **S&P 500 same period %**: number format `+0.0`, suffix `%`.
- **Excess (pts)**: number format `+0.0`, and turn on **Heatmap** with a diverging palette centered on 0.
- **Mini chart:** go to *Add mini chart → Line*, select columns **s01 to s30** (the last 30 trading days of total return) and name it "30 days". Then hide s01–s30.
- Optionally hide **Currency** and **Dividends/share**. Everything is in USD for now, and dividends are already included in the total return.
- **Sort** by Total return %, descending. Turn on **Make sortable** so readers can sort by any column.

In **Annotate**:
- Title: *Open positions*
- Description: *Total return since my entry, in local currency, dividends included. Updated automatically after every US market close.*
- Notes: *Not a recommendation. It's a record. Company names link to the full thesis.*

### B. Summary strip: `summary.csv` (Table)

This is a single row of headline figures: average return, the gap to the S&P 500, open positions, how many are beating the index, and the date of the prices. Under **Visualize → Appearance**, increase the row font size and turn off striping. Leave the title empty so it reads as a header strip.

### C. Performance chart: `history.csv` (Chart → Lines)

- Two lines: **Portfolio** in brand navy at 2.5 px, and **S&P 500** in gray or gold at 1.5 px.
- Y-axis suffix `%`. Turn on **Label lines directly**, and use *Highlight last value* on both lines.
- Title: *Portfolio vs S&P 500 since inception*
- Description: *Equal-weighted average total return of the positions held on each day, against the S&P 500 over the same holding periods.*

### D. Closed positions: `closed.csv` (Table)

This file has headers only until you close your first position, so build this table after your first exit. Use the same formats as table A.

Publish each one. Under **Share & Embed**, choose **Visualization only** and copy the URL.

## 3. Substack page

Edit the Portfolio page and paste each Datawrapper URL on its own line, in this order. Substack turns each URL into an embed. Pasting works on desktop browsers.

1. One intro line: *Every position where I've published a thesis and put money in. Prices update automatically after each US market close; thesis status is reviewed monthly.*
2. Summary strip (B)
3. Open positions (A)
4. Performance chart (C)
5. Closed positions (D), once you have any
6. Status definitions, followed by your line: *This is not a recommendation. It's a record.*

Remove the manual "Last updated" date. The summary strip now shows the price date.

## 4. Day-to-day: you only edit `positions.csv`

Open `data/positions.csv` on GitHub, click the pencil icon, edit and commit. The workflow reruns on every change to this file, so the page reflects your edit within a couple of minutes.

| What happened | What to change |
|---|---|
| New position | Add a row: ticker, name, entry date (YYYY-MM-DD), average price, currency, status, thesis URL |
| Added to a position | Update `entry_price` to your new average. Keep the original `entry_date` |
| Status change | Edit `status`: `On track`, `Watching`, `Re-underwriting` or `Closed` |
| Exited | Set `status` to `Closed` and fill in `exit_date`, `exit_price` and `closing_post_url` |
| Non-US stock | Use the Yahoo Finance ticker (e.g. `ITX.MC`, `ASML.AS`) and set `currency` (e.g. `EUR`). Returns stay in local currency |

## Notes

- **Timing:** the job runs at 22:15 UTC, which is 23:15 in Madrid in winter and 00:15 in summer. GitHub sometimes starts scheduled jobs a few minutes late. To refresh by hand, use **Actions → Run workflow**.
- **Caching:** GitHub caches raw files for about 5 minutes, so a fresh update can take a few minutes to show on Substack.
- **Data source:** prices come from Yahoo Finance via `yfinance` (free and unofficial). If it ever fails, the run shows a red ✗ under Actions and the page keeps showing the previous day's figures until the next successful run. To switch provider, change only the `load_prices` function in the script.
- **Keeping the schedule alive:** GitHub pauses scheduled workflows in repositories with no activity for 60 days. The daily data commits count as activity, so this shouldn't happen. If it ever does, re-enable the workflow under **Actions**.
