"""
Daily portfolio snapshot for the Substack Portfolio page.

Reads  data/positions.csv   (the only file you edit by hand)
Writes data/portfolio_live.csv   -> Datawrapper table: open positions
       data/summary.csv          -> Datawrapper table: summary strip
       data/history.csv          -> Datawrapper line chart: portfolio vs S&P 500
       data/closed.csv           -> Datawrapper table: closed positions

Return definitions
- Total return per position, in the stock's local currency:
      (last close + dividends per share with ex-date after entry) / entry price - 1
  Dividends are counted in cash, not reinvested. Stock splits after entry are
  applied to the entry price, so returns stay correct through a split.
- Benchmark: the same total return for SPY (S&P 500 ETF) over the same window,
  using SPY's close on the entry date (or the last trading day before it).
- Portfolio figures are the simple, equal-weighted average of per-position returns.
"""

from __future__ import annotations

import html
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BENCHMARK = "SPY"
BENCHMARK_LABEL = "S&P 500"
SPARK_DAYS = 30

STATUS_STYLE = {
    "on track":        ("On track",        "#E3F1DF", "#2E6B1F"),
    "watching":        ("Watching",        "#FBEFD5", "#7A5208"),
    "re-underwriting": ("Re-underwriting", "#F9E1E1", "#8E2626"),
    "closed":          ("Closed",          "#ECEAE4", "#4D4C48"),
}


# ---------------------------------------------------------------- price data
def load_prices(ticker: str, start: date) -> pd.DataFrame:
    """Daily close, dividends and splits since `start` (index = date).

    Close is split-adjusted but NOT dividend-adjusted (auto_adjust=False),
    so dividends can be added back explicitly.
    """
    import time
    import yfinance as yf

    hist, last_err = pd.DataFrame(), None
    for attempt in range(4):  # Yahoo occasionally rate-limits cloud runners
        try:
            hist = yf.Ticker(ticker).history(
                start=(start - timedelta(days=10)).isoformat(),
                auto_adjust=False,
                actions=True,
            )
            if not hist.empty:
                break
        except Exception as err:  # noqa: BLE001
            last_err = err
        time.sleep(15 * (attempt + 1))
    if hist.empty:
        raise RuntimeError(f"No price data returned for {ticker}: {last_err}")
    hist.index = pd.to_datetime(hist.index).tz_localize(None).normalize()
    out = pd.DataFrame(index=hist.index)
    out["close"] = hist["Close"].astype(float)
    out["dividends"] = hist.get("Dividends", 0.0)
    out["splits"] = hist.get("Stock Splits", 0.0)
    out = out.fillna(0.0)
    return out[~out.index.duplicated(keep="last")].sort_index()


# ---------------------------------------------------------------- math
def split_factor_after(prices: pd.DataFrame, d: pd.Timestamp) -> float:
    s = prices.loc[prices.index > d, "splits"]
    s = s[s > 0]
    return float(s.prod()) if len(s) else 1.0


def total_return_series(prices: pd.DataFrame, entry_date: pd.Timestamp,
                        entry_price: float | None = None,
                        end_date: pd.Timestamp | None = None) -> pd.Series:
    """Total return (as a fraction) for every trading day from entry to end.

    If entry_price is None (benchmark), the close on the entry date, or the last
    trading day before it, is used as the base.
    """
    if entry_price is None:
        base = prices.loc[prices.index <= entry_date, "close"]
        if base.empty:
            raise RuntimeError("No benchmark price on or before entry date")
        base_price = float(base.iloc[-1])
    else:
        base_price = float(entry_price) / split_factor_after(prices, entry_date)

    window = prices.loc[prices.index >= entry_date]
    if end_date is not None:
        window = window.loc[window.index <= end_date]
    cum_div = prices["dividends"].where(prices.index > entry_date, 0.0).cumsum()
    cum_div = cum_div.reindex(window.index)
    return (window["close"] + cum_div) / base_price - 1.0


# ---------------------------------------------------------------- formatting
def pct(x: float) -> float:
    return round(100.0 * x, 2)


def status_badge(status: str) -> str:
    label, bg, fg = STATUS_STYLE.get(status.strip().lower(),
                                     (status.strip(), "#ECEAE4", "#4D4C48"))
    return (f'<span style="background:{bg};color:{fg};padding:2px 8px;'
            f'border-radius:4px;white-space:nowrap">{html.escape(label)}</span>')


def company_link(name: str, url: str) -> str:
    if isinstance(url, str) and url.strip():
        return (f'<a href="{html.escape(url.strip(), quote=True)}" '
                f'target="_blank">{html.escape(name)}</a>')
    return html.escape(name)


def nice_date(d: pd.Timestamp) -> str:
    return f"{d.day} {d.strftime('%b %Y')}"


# ---------------------------------------------------------------- main
def build(positions: pd.DataFrame, price_loader=load_prices) -> dict[str, pd.DataFrame]:
    positions = positions.copy()
    positions.columns = [c.strip().lower() for c in positions.columns]
    # Accept "average_price" (preferred) or the older "entry_price" header.
    if "entry_price" not in positions.columns and "average_price" in positions.columns:
        positions = positions.rename(columns={"average_price": "entry_price"})
    if "entry_price" not in positions.columns:
        raise SystemExit("positions.csv needs an 'average_price' column")
    for col in ("thesis_url", "closing_post_url", "currency", "exit_date", "exit_price"):
        if col not in positions.columns:
            positions[col] = None
    positions["entry_date"] = pd.to_datetime(positions["entry_date"])
    positions["exit_date"] = pd.to_datetime(positions.get("exit_date"), errors="coerce")
    positions["status_key"] = positions["status"].str.strip().str.lower()
    for col in ("thesis_url", "closing_post_url", "currency"):
        positions[col] = positions[col].astype(object).where(positions[col].notna(), "").astype(str)

    start = positions["entry_date"].min().date()
    prices = {t: price_loader(t, start) for t in sorted(set(positions["ticker"]) | {BENCHMARK})}
    bench = prices[BENCHMARK]
    as_of = min(p.index.max() for p in prices.values())  # last day every series has

    live_rows, closed_rows, hist_pos, hist_bench = [], [], {}, {}

    for _, p in positions.iterrows():
        px = prices[p["ticker"]].loc[lambda df: df.index <= as_of]
        is_closed = p["status_key"] == "closed" and pd.notna(p["exit_date"])
        end = p["exit_date"] if is_closed else None

        tr = total_return_series(px, p["entry_date"], float(p["entry_price"]), end)
        btr = total_return_series(bench.loc[bench.index <= as_of], p["entry_date"], None, end)
        if tr.empty:
            print(f"WARNING: no trading days yet for {p['ticker']}", file=sys.stderr)
            continue

        divs = float(px.loc[(px.index > p["entry_date"]) &
                            (px.index <= (end if end is not None else as_of)),
                            "dividends"].sum())

        if is_closed:
            exit_adj = float(p["exit_price"]) / split_factor_after(px, p["exit_date"])
            entry_adj = float(p["entry_price"]) / split_factor_after(px, p["entry_date"])
            final = (exit_adj + divs) / entry_adj - 1.0
            tr.iloc[-1] = final
            closed_rows.append({
                "Company": company_link(p["name"], p["thesis_url"]),
                "Ticker": p["ticker"],
                "Held": f"{nice_date(p['entry_date'])} to {nice_date(p['exit_date'])}",
                "Average price": round(float(p["entry_price"]), 2),
                "Exit price": round(float(p["exit_price"]), 2),
                "Total return %": pct(final),
                f"{BENCHMARK_LABEL} same period %": pct(btr.iloc[-1]),
                "Excess (pts)": round(pct(final) - pct(btr.iloc[-1]), 2),
                "Closing post": company_link("Read", p["closing_post_url"]) if p["closing_post_url"] else "",
            })
        else:
            last_close = float(px["close"].iloc[-1])
            spark = [pct(v) for v in tr.iloc[-SPARK_DAYS:]]
            spark = [None] * (SPARK_DAYS - len(spark)) + spark
            row = {
                "Company": company_link(p["name"], p["thesis_url"]),
                "Ticker": p["ticker"],
                "Status": status_badge(p["status"]),
                "Since": nice_date(p["entry_date"]),
                "Average price": round(float(p["entry_price"]), 2),
                "Last close": round(last_close, 2),
                "Currency": p["currency"],
                "Dividends/share": round(divs, 2),
                "Total return %": pct(tr.iloc[-1]),
                f"{BENCHMARK_LABEL} same period %": pct(btr.iloc[-1]),
                "Excess (pts)": round(pct(tr.iloc[-1]) - pct(btr.iloc[-1]), 2),
            }
            # Fixed column names so Datawrapper settings survive daily refreshes.
            for i, v in enumerate(spark, start=1):
                row[f"s{i:02d}"] = v
            live_rows.append(row)

        hist_pos[p["ticker"]] = tr
        hist_bench[p["ticker"]] = btr

    live = pd.DataFrame(live_rows).sort_values("Total return %", ascending=False) \
        if live_rows else pd.DataFrame()
    closed = pd.DataFrame(closed_rows, columns=[
        "Company", "Ticker", "Held", "Average price", "Exit price", "Total return %",
        f"{BENCHMARK_LABEL} same period %", "Excess (pts)", "Closing post"])

    # History: equal-weighted average of positions held on each day.
    # A closed position drops out after its exit date.
    pos_df = pd.DataFrame(hist_pos)
    bench_df = pd.DataFrame(hist_bench).reindex(pos_df.index)
    history = pd.DataFrame({
        "date": pos_df.index.strftime("%Y-%m-%d"),
        "Portfolio": (100 * pos_df.mean(axis=1, skipna=True)).round(2).values,
        BENCHMARK_LABEL: (100 * bench_df.mean(axis=1, skipna=True)).round(2).values,
    })

    if not live.empty:
        avg = live["Total return %"].mean()
        avg_b = live[f"{BENCHMARK_LABEL} same period %"].mean()
        beating = int((live["Excess (pts)"] > 0).sum())
        summary = pd.DataFrame([{
            "Average return": f"{avg:+.1f}%",
            f"vs {BENCHMARK_LABEL}": f"{avg - avg_b:+.1f} pts",
            "Open positions": str(len(live)),
            f"Beating the {BENCHMARK_LABEL}": f"{beating} of {len(live)}",
            "Prices as of": f"Close {as_of.strftime('%a')} {nice_date(as_of)}",
        }])
    else:
        summary = pd.DataFrame()

    return {"portfolio_live": live, "summary": summary,
            "history": history, "closed": closed}


def main() -> None:
    positions = pd.read_csv(DATA / "positions.csv", dtype={"ticker": str})
    outputs = build(positions)
    for name, df in outputs.items():
        path = DATA / f"{name}.csv"
        df.to_csv(path, index=False)
        print(f"wrote {path.relative_to(ROOT)} ({len(df)} rows)")


if __name__ == "__main__":
    main()
