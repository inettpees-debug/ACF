"""Task 1 of the Advanced Corporate Finance term assignment: event study of acquirer
announcement returns for US acquisitions, 2010 to 2015.

Run standalone from the module root with

    uv run python 20-work/analysis-adv-corp-fin-group-assignment-task-1.py
    uv run python 20-work/analysis-adv-corp-fin-group-assignment-task-1.py --deals <file> --prices <file> --log <file>

or import it from the report, which calls `run()` without arguments. Every number in the report
is computed here; the report only displays the objects that `run()` returns. Without arguments,
the two data files are looked up next to this script, first under their Moodle names, then under
the names used in this folder; the run stops with a message naming both if neither exists. The
data files are read and never written; their hashes are compared before and after the run. Each
run overwrites the run log (by default next to this file) and records which files were used.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.metadata
import platform
import sys
from difflib import SequenceMatcher
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

# --- files ---------------------------------------------------------------------------------

DIR_WORK = Path(__file__).resolve().parent

# default data files, looked up next to this script in this order: the name as downloaded from
# Moodle, then the name used in this folder; the first that exists is used
FILES_DEALS = (
    DIR_WORK / "Data-Acquisitions.xlsx",
    DIR_WORK / "data-acquisitions-adv-corp-fin-group-assignment.xlsx",
)
FILES_PRICES = (
    DIR_WORK / "share price data.xlsx",
    DIR_WORK / "data-share-prices-adv-corp-fin-group-assignment.xlsx",
)
FILE_LOG = DIR_WORK / "log-adv-corp-fin-group-assignment-task-1.txt"

# --- column names ----------------------------------------------------------------------------

# given column names mapped to snake_case, general to specific; the mapping is the only change
# made at load time, so every column can be traced back to the Moodle file
COLUMNS_DEALS = {
    "Announcement Date": "date_announcement",
    "AcquirorName": "acquirer_name",
    "TargetName": "target_name",
    "deal_value": "deal_value",
    "TargetNation": "target_nation",
    "AcquirorCUSIP": "acquirer_cusip",
    "Acquiror Primary SIC Code": "acquirer_sic",
    "Acquiror Ticker": "acquirer_ticker",
}

COLUMNS_PRICES = {
    "PERMNO": "permno",
    "Date": "date",
    "Ticker": "ticker",
    "Company Name": "company_name",
    "Share Price": "price",
    "Shares Outstanding": "shares_outstanding",
    "Return on S&P500": "return_market",
}

# identifiers are read as text so that codes keep their exact form (CUSIP, ticker)
DTYPES_DEALS = {"AcquirorCUSIP": str, "Acquiror Ticker": str}
DTYPES_PRICES = {"Ticker": str, "Company Name": str}

# expected pandas dtype kind per column after loading: M datetime, f float, i integer, O text
KINDS_DEALS = {
    "date_announcement": "M",
    "acquirer_name": "O",
    "target_name": "O",
    "deal_value": "f",
    "target_nation": "O",
    "acquirer_cusip": "O",
    "acquirer_sic": "i",
    "acquirer_ticker": "O",
}

KINDS_PRICES = {
    "permno": "i",
    "date": "M",
    "ticker": "O",
    "company_name": "O",
    "price": "f",
    "shares_outstanding": "f",
    "return_market": "f",
}

PACKAGES_LOGGED = ("pandas", "numpy", "scipy", "statsmodels", "openpyxl")


# --- input files and integrity -----------------------------------------------------------------


def find_file(candidates: tuple[Path, ...], role: str) -> Path:
    """Return the first candidate file that exists, or stop with a message naming all of them."""
    for path in candidates:
        if path.is_file():
            return path
    names = " or ".join(f"'{path.name}'" for path in candidates)
    raise FileNotFoundError(f"{role} file not found in {candidates[0].parent}: expected {names}; "
                            f"pass its path with --{role}")


def describe_path(path: Path) -> str:
    """A path for the run log: relative to this script's folder if inside it, else absolute."""
    path = path.resolve()
    return str(path.relative_to(DIR_WORK)) if path.is_relative_to(DIR_WORK) else str(path)


def hash_file(path: Path) -> str:
    """Return the SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_kinds(table: pd.DataFrame, kinds: dict[str, str], name: str) -> None:
    """Stop with a clear message if a column is missing or has an unexpected type."""
    missing = [column for column in kinds if column not in table.columns]
    if missing:
        raise ValueError(f"{name}: columns missing after load: {missing}")
    wrong = {
        column: str(table[column].dtype)
        for column, kind in kinds.items()
        if not (table[column].dtype.kind == kind or (kind == "O" and pd.api.types.is_string_dtype(table[column])))
    }
    if wrong:
        raise TypeError(f"{name}: unexpected column types: {wrong}")


# --- loading ---------------------------------------------------------------------------------


def load_deals(path: Path) -> pd.DataFrame:
    """Read the acquisitions file as given; only the column names change."""
    deals = pd.read_excel(path, dtype=DTYPES_DEALS).rename(columns=COLUMNS_DEALS)
    check_kinds(deals, KINDS_DEALS, "deals")
    return deals


def load_prices(path: Path) -> pd.DataFrame:
    """Read the share price file as given; only the column names change."""
    prices = pd.read_excel(path, dtype=DTYPES_PRICES).rename(columns=COLUMNS_PRICES)
    check_kinds(prices, KINDS_PRICES, "prices")
    return prices


# --- audit (G2a): findings only, no data is changed ----------------------------------------------

# widest windows under consideration, in trading days around the announcement; the windows of the
# analysis are fixed at G3, these only bound the coverage checks
AUDIT_DAYS_BEFORE = 300
AUDIT_DAYS_AFTER = 20

AUDIT_SHARES_CHANGE_MIN = 0.10  # relative change in shares outstanding flagged as a capital event
AUDIT_RETURN_JUMP_MIN = 0.20  # absolute daily price return flagged as a jump
AUDIT_VALUE_TOLERANCE = 0.10  # |price ratio x shares ratio - 1| below this: market value continuous
AUDIT_STALE_RUN_MIN = 3  # consecutive zero returns flagged as stale prices
AUDIT_NAME_SIMILARITY_MIN = 0.6  # normalised name similarity below this is flagged
AUDIT_CLUSTER_DAYS = 10  # event days of two deals this close (trading days) are listed as clustered

DEAL_VALUE_MIN = 100  # $ million, brief
DEAL_YEARS = (2010, 2015)  # brief

TOKENS_NAME_IGNORED = {
    "inc", "corp", "corporation", "co", "company", "ltd", "plc", "nv", "lp", "llc", "the",
    "del", "holdings", "holding", "group", "intl", "international", "new",
}


def profile_table(table: pd.DataFrame) -> pd.DataFrame:
    """Return per column: type, missing values, unique values, minimum and maximum."""
    rows = []
    for column in table.columns:
        values = table[column]
        is_ordered = pd.api.types.is_numeric_dtype(values) or pd.api.types.is_datetime64_any_dtype(values)
        rows.append({
            "column": column,
            "dtype": str(values.dtype),
            "n_missing": int(values.isna().sum()),
            "n_unique": int(values.nunique()),
            "min": values.min() if is_ordered else None,
            "max": values.max() if is_ordered else None,
        })
    return pd.DataFrame(rows)


def audit_duplicates(deals: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Count exact duplicate rows and duplicate keys in both tables."""
    keys_prices = prices.duplicated(["permno", "date"], keep=False)
    rows_prices = prices.duplicated(keep=False)
    return pd.DataFrame([
        {"check": "deals: identical rows", "n_rows": int(deals.duplicated(keep=False).sum())},
        {"check": "deals: same acquirer ticker and date", "n_rows": int(deals.duplicated(["acquirer_ticker", "date_announcement"], keep=False).sum())},
        {"check": "prices: identical rows", "n_rows": int(rows_prices.sum())},
        {"check": "prices: same permno and date", "n_rows": int(keys_prices.sum())},
        {"check": "prices: same permno and date, different values", "n_rows": int((keys_prices & ~rows_prices).sum())},
    ])


def audit_validity(deals: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Check values against their valid ranges and the sample definition in the brief."""
    def describe(mask: pd.Series, table: pd.DataFrame, label: str) -> str:
        return ", ".join(table.loc[mask, label].astype(str).unique()[:12])

    checks = [
        ("prices: price missing", prices["price"].isna(), prices, "ticker"),
        ("prices: price zero or negative", prices["price"] <= 0, prices, "ticker"),
        ("prices: shares outstanding missing", prices["shares_outstanding"].isna(), prices, "ticker"),
        ("prices: shares outstanding zero or negative", prices["shares_outstanding"] <= 0, prices, "ticker"),
        ("prices: market return missing", prices["return_market"].isna(), prices, "date"),
        ("deals: deal value below $100M", deals["deal_value"] < DEAL_VALUE_MIN, deals, "acquirer_name"),
        ("deals: announced outside 2010 to 2015", ~deals["date_announcement"].dt.year.between(*DEAL_YEARS), deals, "acquirer_name"),
        ("deals: target outside the United States", deals["target_nation"] != "United States", deals, "acquirer_name"),
        ("deals: CUSIP shorter than 6 characters", deals["acquirer_cusip"].str.len() < 6, deals, "acquirer_name"),
        ("deals: CUSIP starts with a letter (non-US issuer)", deals["acquirer_cusip"].str.match(r"^[A-Za-z]"), deals, "acquirer_name"),
        ("deals: ticker with share class suffix", deals["acquirer_ticker"].str.contains(".", regex=False), deals, "acquirer_name"),
    ]
    return pd.DataFrame([
        {"check": label, "n_rows": int(mask.sum()), "affected": describe(mask, table, column)}
        for label, mask, table, column in checks
    ])


def build_calendar(prices: pd.DataFrame) -> pd.DataFrame:
    """Return the trading calendar: every date in the price file with its market return."""
    calendar = (
        prices.groupby("date")["return_market"]
        .agg(return_market="first", n_values="nunique")
        .reset_index()
        .sort_values("date", ignore_index=True)
    )
    calendar["position"] = range(len(calendar))
    return calendar


def audit_market(calendar: pd.DataFrame) -> pd.DataFrame:
    """Check the market return column for consistency across firms and gaps."""
    weekday = calendar["date"].dt.day_of_week
    gaps_days = calendar["date"].diff().dt.days
    is_gap = gaps_days > 4
    is_large = calendar["return_market"].abs() > 0.05

    def list_dates(mask: pd.Series) -> str:
        return ", ".join(calendar.loc[mask, "date"].dt.strftime("%Y-%m-%d"))

    return pd.DataFrame([
        {"check": "trading days in the calendar", "n": len(calendar), "dates": ""},
        {"check": "dates with more than one market return", "n": int((calendar["n_values"] > 1).sum()), "dates": ""},
        {"check": "dates without a market return", "n": int(calendar["return_market"].isna().sum()), "dates": ""},
        {"check": "calendar dates on a weekend", "n": int((weekday >= 5).sum()), "dates": ""},
        {"check": "gaps of more than 4 calendar days (date after the gap)", "n": int(is_gap.sum()), "dates": list_dates(is_gap)},
        {"check": "trading days with |market return| above 5%", "n": int(is_large.sum()), "dates": list_dates(is_large)},
        {"check": "smallest and largest market return", "n": 2,
         "dates": f"{calendar['return_market'].min():.4f}, {calendar['return_market'].max():.4f}"},
    ])


def audit_series(prices: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Return per PERMNO: tickers, names, coverage, missing prices and calendar gaps."""
    dates_calendar = calendar["date"]
    rows = []
    for permno, series in prices.groupby("permno"):
        date_first, date_last = series["date"].min(), series["date"].max()
        dates_expected = dates_calendar[dates_calendar.between(date_first, date_last)]
        rows.append({
            "permno": permno,
            "tickers": " / ".join(series["ticker"].dropna().unique()),
            "names": " / ".join(series["company_name"].dropna().unique()),
            "date_first": date_first,
            "date_last": date_last,
            "n_obs": len(series),
            "n_price_missing": int(series["price"].isna().sum()),
            "n_calendar_gaps": int((~dates_expected.isin(series["date"])).sum()),
        })
    return pd.DataFrame(rows)


def normalize_name(name: str) -> str:
    """Lower-case a company name, join CRSP's spaced initials (C V S) and drop legal forms."""
    text = str(name).lower().replace("&", "")
    tokens = "".join(char if char.isalnum() else " " for char in text).split()
    merged, initials = [], ""
    for token in tokens:
        if len(token) == 1:
            initials += token
            continue
        if initials:
            merged.append(initials)
            initials = ""
        merged.append(token)
    if initials:
        merged.append(initials)
    return " ".join(token for token in merged if token not in TOKENS_NAME_IGNORED)


def match_candidates(deals: pd.DataFrame, series: pd.DataFrame) -> pd.DataFrame:
    """List every price series that could belong to each deal, by ticker, without choosing one."""
    tickers_series = series["tickers"].str.split(" / ")
    rows = []
    for deal in deals.itertuples():
        ticker = deal.acquirer_ticker
        ticker_root = ticker.split(".")[0]
        has_ticker = tickers_series.apply(lambda tickers, value=ticker: value in tickers)
        has_root = tickers_series.apply(lambda tickers, value=ticker_root: value in tickers)
        match = "exact" if has_ticker.any() else ("root" if has_root.any() else "none")
        matched = series[has_ticker] if match == "exact" else series[has_root]
        if matched.empty:
            rows.append({"deal_id": deal.deal_id, "acquirer_ticker": ticker, "acquirer_name": deal.acquirer_name,
                         "date_announcement": deal.date_announcement, "ticker_match": match})
            continue
        for candidate in matched.itertuples():
            name_deal, name_series = normalize_name(deal.acquirer_name), normalize_name(candidate.names.split(" / ")[0])
            rows.append({
                "deal_id": deal.deal_id,
                "acquirer_ticker": ticker,
                "acquirer_name": deal.acquirer_name,
                "date_announcement": deal.date_announcement,
                "ticker_match": match,
                "permno": candidate.permno,
                "names": candidate.names,
                "name_similarity": round(SequenceMatcher(None, name_deal, name_series).ratio(), 2),
                "date_first": candidate.date_first,
                "date_last": candidate.date_last,
                "is_active": candidate.date_first <= deal.date_announcement <= candidate.date_last,
            })
    candidates = pd.DataFrame(rows)
    candidates["permno"] = candidates["permno"].astype("Int64")
    candidates["is_name_flagged"] = candidates["name_similarity"] < AUDIT_NAME_SIMILARITY_MIN
    return candidates


def audit_coverage(candidates: pd.DataFrame, prices: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """For each active candidate: is the announcement a trading day, and which days are available."""
    dates_calendar = calendar["date"]
    rows = []
    for candidate in candidates[candidates["is_active"].fillna(False).astype(bool)].itertuples():
        position_event = int(dates_calendar.searchsorted(candidate.date_announcement))
        date_event = dates_calendar.iloc[position_event]
        series = prices[(prices["permno"] == candidate.permno) & prices["price"].notna()]
        positions_series = calendar.loc[dates_calendar.isin(series["date"]), "position"] - position_event
        window = positions_series[positions_series.between(-AUDIT_DAYS_BEFORE, AUDIT_DAYS_AFTER)]
        market_near = calendar.loc[calendar["position"].between(position_event - 2, position_event + 2), "return_market"]
        rows.append({
            "deal_id": candidate.deal_id,
            "permno": candidate.permno,
            "acquirer_ticker": candidate.acquirer_ticker,
            "date_announcement": candidate.date_announcement,
            "weekday_announcement": candidate.date_announcement.day_name(),
            "is_trading_day": bool(date_event == candidate.date_announcement),
            "date_event_next": date_event,
            "n_days_before": int((positions_series < 0).sum()),
            "n_days_after": int((positions_series > 0).sum()),
            "n_missing_in_window": int(AUDIT_DAYS_BEFORE + AUDIT_DAYS_AFTER + 1 - len(window)),
            "return_market_event": round(float(calendar.loc[position_event, "return_market"]), 4),
            "return_market_near_max": round(float(market_near.abs().max()), 4),
        })
    return pd.DataFrame(rows)


def compute_changes(prices: pd.DataFrame) -> pd.DataFrame:
    """Day-on-day price return and shares ratio per PERMNO; base of the audit and of the returns."""
    changes = (
        prices.dropna(subset=["price"])
        .drop_duplicates(["permno", "date"])
        .sort_values(["permno", "date"], ignore_index=True)
    )
    grouped = changes.groupby("permno")
    changes["price_previous"] = grouped["price"].shift()
    changes["return_price"] = changes["price"] / changes["price_previous"] - 1
    changes["shares_ratio"] = changes["shares_outstanding"] / grouped["shares_outstanding"].shift()
    changes["value_ratio"] = (1 + changes["return_price"]) * changes["shares_ratio"]
    return changes


def audit_capital_events(changes: pd.DataFrame) -> pd.DataFrame:
    """Flag share changes and price jumps and classify them by market value continuity."""
    is_shares = (changes["shares_ratio"] - 1).abs() >= AUDIT_SHARES_CHANGE_MIN
    is_jump = changes["return_price"].abs() >= AUDIT_RETURN_JUMP_MIN
    is_continuous = (changes["value_ratio"] - 1).abs() < AUDIT_VALUE_TOLERANCE
    # a split moves the price by the inverse of the share change; requiring at least half of that
    # move separates splits from small issuances that leave market value roughly unchanged by chance
    move_implied = (1 / changes["shares_ratio"] - 1).abs()
    is_split = is_shares & is_continuous & (changes["return_price"].abs() >= 0.5 * move_implied)
    events = changes.loc[is_shares | is_jump, ["permno", "ticker", "date", "price_previous", "price",
                                               "return_price", "shares_ratio", "value_ratio"]].copy()
    events["kind"] = "jump, shares unchanged"
    events.loc[is_split, "kind"] = "split-like (price moves inversely, value continuous)"
    events.loc[is_shares & ~is_split & is_jump, "kind"] = "shares change and jump, value not continuous"
    events.loc[is_shares & ~is_split & ~is_jump, "kind"] = "shares change, price not inversely moved"
    return events.reset_index(drop=True)


def locate_events(events: pd.DataFrame, coverage: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Place each capital event in event time of every deal of the same PERMNO, within the audit range."""
    position = dict(zip(calendar["date"], calendar["position"]))
    rows = []
    for deal in coverage.itertuples():
        position_event = position[deal.date_event_next]
        for event in events[events["permno"] == deal.permno].itertuples():
            day = position[event.date] - position_event
            if -AUDIT_DAYS_BEFORE <= day <= AUDIT_DAYS_AFTER:
                rows.append({"deal_id": deal.deal_id, "acquirer_ticker": deal.acquirer_ticker, "date": event.date,
                             "day_event": day, "kind": event.kind, "return_price": event.return_price,
                             "shares_ratio": event.shares_ratio})
    return pd.DataFrame(rows, columns=["deal_id", "acquirer_ticker", "date", "day_event", "kind", "return_price", "shares_ratio"])


def audit_stale(changes: pd.DataFrame, coverage: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Per deal: share of zero price returns and the longest run of them within the audit range."""
    position = dict(zip(calendar["date"], calendar["position"]))
    changes = changes.assign(position=changes["date"].map(position))
    rows = []
    for deal in coverage.itertuples():
        position_event = position[deal.date_event_next]
        window = changes[(changes["permno"] == deal.permno)
                         & changes["position"].between(position_event - AUDIT_DAYS_BEFORE, position_event + AUDIT_DAYS_AFTER)]
        is_zero = window["return_price"].eq(0)
        runs = is_zero.groupby((~is_zero).cumsum()).sum()
        rows.append({"deal_id": deal.deal_id, "acquirer_ticker": deal.acquirer_ticker,
                     "share_zero_returns": round(float(is_zero.mean()), 4), "run_zero_max": int(runs.max())})
    stale = pd.DataFrame(rows)
    stale["is_stale"] = stale["run_zero_max"] >= AUDIT_STALE_RUN_MIN
    return stale


def audit_repeat(coverage: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Distance in trading days between event days of deals on the same PERMNO."""
    position = dict(zip(calendar["date"], calendar["position"]))
    rows = []
    for permno, group in coverage.groupby("permno"):
        if len(group) < 2:
            continue
        days = sorted(position[date] for date in group["date_event_next"])
        rows.append({"permno": permno, "acquirer_ticker": group["acquirer_ticker"].iloc[0],
                     "deal_ids": " / ".join(map(str, group["deal_id"])),
                     "days_between": days[1] - days[0],
                     "is_overlap": days[1] - days[0] <= AUDIT_DAYS_BEFORE + AUDIT_DAYS_AFTER})
    return pd.DataFrame(rows, columns=["permno", "acquirer_ticker", "deal_ids", "days_between", "is_overlap"])


def audit_clustering(coverage: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Pairs of deals on different PERMNOs whose event days lie close together in calendar time."""
    position = dict(zip(calendar["date"], calendar["position"]))
    deals = coverage.drop_duplicates("deal_id")[["deal_id", "permno", "acquirer_ticker", "date_event_next"]]
    deals = deals.assign(position=deals["date_event_next"].map(position)).sort_values("position")
    rows = []
    records = deals.to_dict("records")
    for index, first in enumerate(records):
        for second in records[index + 1:]:
            distance = second["position"] - first["position"]
            if distance > AUDIT_CLUSTER_DAYS:
                break
            if first["permno"] != second["permno"]:
                rows.append({"deal_ids": f"{first['deal_id']} / {second['deal_id']}",
                             "tickers": f"{first['acquirer_ticker']} / {second['acquirer_ticker']}",
                             "dates_event": f"{first['date_event_next']:%Y-%m-%d} / {second['date_event_next']:%Y-%m-%d}",
                             "days_between": distance})
    return pd.DataFrame(rows, columns=["deal_ids", "tickers", "dates_event", "days_between"])


def run_audit(deals_raw: pd.DataFrame, prices_raw: pd.DataFrame) -> SimpleNamespace:
    """Run every audit check on the raw tables; nothing is changed or dropped."""
    deals = deals_raw.assign(deal_id=range(1, len(deals_raw) + 1))
    calendar = build_calendar(prices_raw)
    series = audit_series(prices_raw, calendar)
    candidates = match_candidates(deals, series)
    coverage = audit_coverage(candidates, prices_raw, calendar)
    changes = compute_changes(prices_raw)
    events = audit_capital_events(changes)
    return SimpleNamespace(
        profile_deals=profile_table(deals_raw),
        profile_prices=profile_table(prices_raw),
        duplicates=audit_duplicates(deals_raw, prices_raw),
        validity=audit_validity(deals_raw, prices_raw),
        market=audit_market(calendar),
        series=series,
        candidates=candidates,
        coverage=coverage,
        events=events,
        events_located=locate_events(events, coverage, calendar),
        stale=audit_stale(changes, coverage, calendar),
        repeat=audit_repeat(coverage, calendar),
        clustering=audit_clustering(coverage, calendar),
    )


def describe_audit(audit: SimpleNamespace) -> list[str]:
    """Return log lines with every audit table in full."""
    lines = ["AUDIT (G2a): findings only, no data changed"]
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.max_colwidth", 70):
        for name, table in vars(audit).items():
            lines += ["", f"--- audit.{name} ({len(table)} rows)", table.to_string(index=False)]
    return lines


# --- sample and returns (G2b): treatments decided at G2a (vault note 50, D1 to D7) ---------------

# D2: the deal file names Berkshire's class A shares; both classes trade as BRK in the price file.
# 17778 is the A series (prices up to $249,711, no split), 83443 the B series (50:1 split in 2010)
PERMNO_SHARE_CLASS = {"BRK.A": 17778}

# D3: split ratios are simple fractions (2, 3/2, 1/3, 1/4, 50); the observed shares ratio must lie
# within 1% of the nominal ratio it is rounded to
SPLIT_DENOMINATOR_MAX = 4
SPLIT_RATIO_TOLERANCE = 0.01

# event-time panel: the widest windows under consideration (as in the audit); the windows of the
# analysis are fixed at G3 and must lie inside these bounds
DAYS_PANEL_BEFORE = AUDIT_DAYS_BEFORE
DAYS_PANEL_AFTER = AUDIT_DAYS_AFTER
WINDOW_EVENT_WIDEST = (-20, 20)
WINDOW_ESTIMATION_BRIEF = (-250, -50)  # suggested in the brief, used here only to count returns


def match_deals(deals: pd.DataFrame, candidates: pd.DataFrame) -> pd.DataFrame:
    """D1, D2, D6: assign each deal the one series that trades on its announcement date."""
    rows = []
    for deal in deals.itertuples():
        options = candidates[(candidates["deal_id"] == deal.deal_id) & candidates["is_active"].fillna(False).astype(bool)]
        if deal.acquirer_ticker in PERMNO_SHARE_CLASS:
            options = options[options["permno"] == PERMNO_SHARE_CLASS[deal.acquirer_ticker]]
        if len(options) > 1:
            raise ValueError(f"deal {deal.deal_id}: more than one series trades on the announcement date")
        option = options.iloc[0] if len(options) else None
        rows.append({
            "deal_id": deal.deal_id,
            "acquirer_name": deal.acquirer_name,
            "acquirer_ticker": deal.acquirer_ticker,
            "target_name": deal.target_name,
            "date_announcement": deal.date_announcement,
            "deal_value": deal.deal_value,
            "permno": option["permno"] if option is not None else pd.NA,
            "name_series": option["names"] if option is not None else None,
            "name_similarity": option["name_similarity"] if option is not None else None,
            "is_included": option is not None,
            "reason_excluded": None if option is not None else "no share prices on the announcement date",
        })
    matched = pd.DataFrame(rows)
    matched["permno"] = matched["permno"].astype("Int64")
    return matched


def round_split_ratio(ratio: float) -> Fraction:
    """Round an observed shares ratio to its nominal split ratio, or stop if none fits."""
    nominal = Fraction(ratio).limit_denominator(SPLIT_DENOMINATOR_MAX)
    if abs(ratio / float(nominal) - 1) > SPLIT_RATIO_TOLERANCE:
        raise ValueError(f"shares ratio {ratio:.6f} is not within {SPLIT_RATIO_TOLERANCE:.0%} of a simple split ratio")
    return nominal


def compute_returns(changes: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """D3: daily price returns per PERMNO, the split days adjusted by the nominal split ratio."""
    splits = events.loc[events["kind"].str.startswith("split-like"), ["permno", "date", "shares_ratio"]].copy()
    splits["split_ratio"] = splits["shares_ratio"].map(lambda ratio: float(round_split_ratio(ratio)))
    returns = changes.merge(splits[["permno", "date", "split_ratio"]], on=["permno", "date"], how="left")
    returns["split_ratio"] = returns["split_ratio"].fillna(1.0)
    returns["return_stock"] = returns["price"] * returns["split_ratio"] / returns["price_previous"] - 1
    return returns[["permno", "date", "price", "split_ratio", "return_stock", "return_market"]]


def build_panel(sample: pd.DataFrame, returns: pd.DataFrame, calendar: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """D4: event day is the first trading day on or after the announcement; one row per deal and day."""
    dates_calendar = calendar["date"]
    events, frames = [], []
    for deal in sample.itertuples():
        position_event = int(dates_calendar.searchsorted(deal.date_announcement))
        date_event = dates_calendar.iloc[position_event]
        events.append({"deal_id": deal.deal_id, "date_event": date_event,
                       "is_shifted": bool(date_event != deal.date_announcement)})
        days = calendar[calendar["position"].between(position_event - DAYS_PANEL_BEFORE, position_event + DAYS_PANEL_AFTER)]
        frame = days[["date", "position", "return_market"]].assign(deal_id=deal.deal_id, permno=deal.permno,
                                                                    day_event=days["position"] - position_event)
        stock = returns.loc[returns["permno"] == deal.permno, ["date", "return_stock", "split_ratio"]]
        frames.append(frame.merge(stock, on="date", how="left"))
    panel = pd.concat(frames, ignore_index=True)[["deal_id", "permno", "day_event", "date", "return_stock",
                                                    "return_market", "split_ratio"]]
    return pd.DataFrame(events), panel


def validate_panel(panel: pd.DataFrame, sample: pd.DataFrame) -> SimpleNamespace:
    """G2b checks on the cleaned data: coverage per deal, remaining jumps, split days in windows."""
    has_return = panel["return_stock"].notna()
    in_event = panel["day_event"].between(*WINDOW_EVENT_WIDEST)
    in_brief = panel["day_event"].between(*WINDOW_ESTIMATION_BRIEF)
    coverage = (
        panel.assign(is_before=has_return & (panel["day_event"] < 0),
                     is_brief=has_return & in_brief,
                     is_event=has_return & in_event)
        .groupby("deal_id")[["is_before", "is_brief", "is_event"]].sum()
        .rename(columns={"is_before": "n_returns_before", "is_brief": "n_returns_estimation_brief",
                         "is_event": "n_returns_event_widest"})
        .reset_index()
        .merge(sample[["deal_id", "acquirer_ticker"]], on="deal_id")
    )
    days_event_widest = WINDOW_EVENT_WIDEST[1] - WINDOW_EVENT_WIDEST[0] + 1
    jumps = panel.loc[panel["return_stock"].abs() >= AUDIT_RETURN_JUMP_MIN]
    splits = panel.loc[panel["split_ratio"].fillna(1.0) != 1.0]
    if (coverage["n_returns_event_widest"] < days_event_widest).any():
        raise ValueError("a deal lacks returns inside the widest event window")
    if (splits["return_stock"].abs() >= AUDIT_RETURN_JUMP_MIN).any():
        raise ValueError("a split day still shows a jump after adjustment")
    return SimpleNamespace(coverage=coverage, jumps=jumps, splits=splits,
                           is_event_covered=bool((coverage["n_returns_event_widest"] == days_event_widest).all()))


def build_issues_table(audit: SimpleNamespace, matched: pd.DataFrame, events_sample: pd.DataFrame,
                       returns: pd.DataFrame, panel_check: SimpleNamespace, prices_raw: pd.DataFrame) -> pd.DataFrame:
    """Data issues, their treatment and the effect on the sample, for section 1.3 of the report."""
    n_excluded = int((~matched["is_included"]).sum())
    n_splits = int((returns["split_ratio"] != 1.0).sum())
    # deals with a split inside an estimation window of the grid (G3); splits further back touch no estimate
    day_estimation_first = min(start for start, _ in WINDOWS_ESTIMATION.values())
    deals_split_window = panel_check.splits.loc[panel_check.splits["day_event"] >= day_estimation_first, "deal_id"].nunique()
    n_shifted = int(events_sample["is_shifted"].sum())
    n_estimation_kmi = int(panel_check.coverage.loc[panel_check.coverage["acquirer_ticker"] == "KMI",
                                                     "n_returns_estimation_brief"].iloc[0])
    n_rows_dropped = len(prices_raw) - len(returns)
    tickers_shared = audit.candidates[audit.candidates["ticker_match"] == "exact"].groupby("deal_id").filter(lambda group: len(group) > 1)
    n_tickers_shared = int(tickers_shared["deal_id"].nunique())
    return pd.DataFrame([
        ("No share prices on the announcement date (Dell, prices end in October 2013)", n_excluded, "Excluded", -n_excluded),
        ("Two share classes of Berkshire Hathaway under one ticker", 1, "Class A shares, as named in the deal file", 0),
        ("Two price series under one ticker (Google, Charter)", n_tickers_shared, "Series trading on the announcement date", 0),
        (f"Stock splits in the price series ({n_splits} in total; deals with one inside an estimation window)", deals_split_window,
         "Split-day return adjusted by the split ratio", 0),
        ("Announcement on a Sunday", n_shifted, "Event day set to the next trading day", 0),
        ("Short price history (Kinder Morgan, prices from February 2011)", 1,
         f"Kept; {n_estimation_kmi} of 201 returns in the suggested estimation window", 0),
        ("Acquirer incorporated outside the US (NXP Semiconductors)", 1, "Kept", 0),
        ("Missing prices and duplicate rows at the end of unused series", 0, f"{n_rows_dropped} rows dropped", 0),
        ("Prices exclude dividends", len(events_sample), "Stated as a limitation", 0),
        ("Time of day of the announcement unknown", len(events_sample), "Stated as a limitation", 0),
    ], columns=["issue", "n_deals", "treatment", "effect_n"])


def build_sample(deals_raw: pd.DataFrame, prices_raw: pd.DataFrame, audit: SimpleNamespace) -> SimpleNamespace:
    """Apply D1 to D7 to the raw tables; the raw tables themselves stay unchanged."""
    deals = deals_raw.assign(deal_id=range(1, len(deals_raw) + 1))
    calendar = build_calendar(prices_raw)
    matched = match_deals(deals, audit.candidates)
    sample = matched[matched["is_included"]].reset_index(drop=True)
    returns = compute_returns(compute_changes(prices_raw), audit.events)
    events_sample, panel = build_panel(sample, returns, calendar)
    sample = sample.merge(events_sample, on="deal_id")
    panel_check = validate_panel(panel, sample)
    reconciliation = pd.DataFrame([
        ("Deals in the acquisitions file", len(matched)),
        ("Without share prices on the announcement date", -int((~matched["is_included"]).sum())),
        ("Sample", len(sample)),
    ], columns=["step", "n_deals"])
    return SimpleNamespace(
        calendar=calendar,
        matched=matched,
        sample=sample,
        returns=returns,
        panel=panel,
        panel_check=panel_check,
        reconciliation=reconciliation,
        issues=build_issues_table(audit, matched, events_sample, returns, panel_check, prices_raw),
    )


def describe_sample(data: SimpleNamespace) -> list[str]:
    """Return log lines documenting the sample construction and the G2b checks."""
    check = data.panel_check
    lines = ["SAMPLE AND RETURNS (G2b): treatments D1 to D7 applied"]
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.max_colwidth", 70):
        for name, table in [("reconciliation", data.reconciliation), ("issues", data.issues),
                            ("matched", data.matched), ("sample", data.sample),
                            ("panel_check.coverage", check.coverage), ("panel_check.splits", check.splits),
                            ("panel_check.jumps", check.jumps)]:
            lines += ["", f"--- {name} ({len(table)} rows)", table.to_string(index=False)]
    lines += ["", f"panel: {len(data.panel):,} rows, days {DAYS_PANEL_BEFORE} before to {DAYS_PANEL_AFTER} after",
              f"every deal has all returns in the widest event window {WINDOW_EVENT_WIDEST}: "
              + ("yes" if check.is_event_covered else "NO")]
    return lines


# --- specification (G3): committed on 2026-11-16 before any abnormal return was computed --------
# (vault note 22); every choice below carries its reason there and in section 2 of the report

# market model per deal on the S&P 500 return; estimation windows in trading days, baseline first.
# the short window gives a more recent beta, the long one more data and ends just before the widest
# event window; none starts before day -278, so FirstEnergy and Schlumberger 2010 keep full windows
WINDOWS_ESTIMATION = {
    "baseline": WINDOW_ESTIMATION_BRIEF,
    "short": (-150, -50),
    "long": (-250, -11),
}
MODEL_MARKET_ADJUSTED = "market-adjusted"  # AR = R_i - R_m (alpha 0, beta 1), no estimation
N_ESTIMATION_MIN = 100  # deals with fewer estimation returns are left out of that specification

# event windows: day 0 answers b), -1 to +1 and -2 to +2 answer c); the others are sensitivity (i):
# 0 to +1 for announcements after the close, the wide ones for leaks and slow reactions
WINDOWS_EVENT_BASELINE = ((0, 0), (-1, 1), (-2, 2))
WINDOWS_EVENT_SENSITIVITY = ((0, 1), (-5, 5), (-10, 10))

# sensitivity (ii): CAR more than 3 robust standard deviations (1.4826 x MAD) from the median is an
# outlier; winsorizing at 5/95 (1/99 changes nothing at N = 49); named cases from the audit
OUTLIER_MAD_MAX = 3.0
MAD_SCALE_NORMAL = 1.4826
QUANTILES_WINSOR = (0.05, 0.95)
DEALS_NAMED = {
    "without Kinder Morgan (short history)": (26,),
    "without Southern Co and Schlumberger 2015 (market move on the event day)": (39, 37),
}

SIGNIFICANCE_LEVELS = (0.10, 0.05, 0.01)  # all tests two-sided

# G4 hand check (verification only, not submitted): Sunday announcement, split inside the
# estimation window, clean deal
DEALS_HAND_CHECK = {4: "Amgen, Sunday announcement", 9: "Centene, split at day -92", 1: "AbbVie, clean"}

DAYS_PATH = (-10, 10)  # event days shown in the AAR and CAAR path
LEVEL_CONFIDENCE = 0.95  # confidence interval of the CAAR
POWER_TARGET = 0.80  # power at which the detectable CAAR is reported

# addendum to the specification (vault note 22), written after G4 and before any G5 cell: how the
# grid is read. primary cells have event windows of at most 5 days; the verdict fails if a primary
# cell is significantly positive and is sharpened only if a significantly negative result holds
# with all deals kept (winsorized mean, median)
DAYS_PRIMARY_MAX = 5
LEVEL_TEST = 0.05
ESTIMATIONS = (*WINDOWS_ESTIMATION, MODEL_MARKET_ADJUSTED)


# --- market model, abnormal returns and tests (G4) ---------------------------------------------


def label_window(window: tuple[int, int]) -> str:
    """Name an event or estimation window, e.g. 'day 0' or '-2 to +2'."""
    start, end = window
    return f"day {start}" if start == end else f"{start:+d} to {end:+d}".replace("+0 ", "0 ")


def estimate_market_model(panel: pd.DataFrame, window: tuple[int, int]) -> pd.DataFrame:
    """OLS of the stock return on the S&P 500 return per deal over the estimation window."""
    is_window = panel["day_event"].between(*window) & panel["return_stock"].notna()
    rows = []
    for deal_id, days in panel[is_window].groupby("deal_id"):
        fit = sm.OLS(days["return_stock"], sm.add_constant(days["return_market"])).fit()
        rows.append({
            "deal_id": deal_id,
            "n_estimation": int(fit.nobs),
            "alpha": fit.params["const"],
            "beta": fit.params["return_market"],
            "t_alpha": fit.tvalues["const"],
            "t_beta": fit.tvalues["return_market"],
            "p_alpha": fit.pvalues["const"],
            "p_beta": fit.pvalues["return_market"],
            "r2": fit.rsquared,
            "r2_adj": fit.rsquared_adj,
            # standard deviation of the estimation-window abnormal returns (STDEV.S, as in the workbook)
            "sigma_residual": float(fit.resid.std(ddof=1)),
        })
    models = pd.DataFrame(rows)
    models["is_estimated"] = models["n_estimation"] >= N_ESTIMATION_MIN
    return models


def build_market_adjusted(panel: pd.DataFrame, window: tuple[int, int] = WINDOW_ESTIMATION_BRIEF) -> pd.DataFrame:
    """Market-adjusted model: alpha 0, beta 1; the window only measures the abnormal return volatility."""
    is_window = panel["day_event"].between(*window) & panel["return_stock"].notna()
    excess = panel[is_window].assign(excess=lambda frame: frame["return_stock"] - frame["return_market"])
    models = excess.groupby("deal_id")["excess"].agg(n_estimation="count", sigma_residual="std").reset_index()
    return models.assign(alpha=0.0, beta=1.0, is_estimated=True)


def compute_abnormal(panel: pd.DataFrame, models: pd.DataFrame) -> pd.DataFrame:
    """AR = actual return minus the return the model expects, for every deal that passes the minimum."""
    frame = panel.merge(models.loc[models["is_estimated"], ["deal_id", "alpha", "beta", "sigma_residual"]], on="deal_id")
    frame["return_expected"] = frame["alpha"] + frame["beta"] * frame["return_market"]
    frame["return_abnormal"] = frame["return_stock"] - frame["return_expected"]
    return frame[["deal_id", "day_event", "date", "return_stock", "return_market", "return_expected",
                  "return_abnormal", "sigma_residual"]]


def compute_cars(abnormal: pd.DataFrame, window: tuple[int, int]) -> pd.DataFrame:
    """CAR per deal over an event window; stops if a deal lacks a return inside the window."""
    days = abnormal[abnormal["day_event"].between(*window)]
    cars = (
        days.groupby("deal_id")
        .agg(car=("return_abnormal", "sum"), n_days=("return_abnormal", "count"), sigma_residual=("sigma_residual", "first"))
        .reset_index()
    )
    if (cars["n_days"] != window[1] - window[0] + 1).any():
        raise ValueError(f"a deal lacks abnormal returns in the event window {window}")
    return cars


def test_cars(cars: pd.DataFrame) -> dict:
    """The four committed tests of H0: mean (or median) CAR is zero; all two-sided."""
    values = cars["car"]
    n = len(values)
    caar = float(values.mean())
    t_cross = caar / (values.std(ddof=1) / np.sqrt(n))
    # MacKinlay (1997) J1: variance of the CAAR from each deal's estimation-window volatility
    z_series = caar / np.sqrt((cars["n_days"] * cars["sigma_residual"] ** 2).sum() / n ** 2)
    n_positive = int((values > 0).sum())
    se_cross = values.std(ddof=1) / np.sqrt(n)
    t_critical = stats.t.ppf(1 - (1 - LEVEL_CONFIDENCE) / 2, n - 1)
    return {
        "n_deals": n,
        "caar": caar,
        "ci_low": caar - t_critical * se_cross,
        "ci_high": caar + t_critical * se_cross,
        # smallest true CAAR the cross-sectional test detects with 80% power at this dispersion
        "caar_detectable": (t_critical + stats.t.ppf(POWER_TARGET, n - 1)) * se_cross,
        "car_median": float(values.median()),
        "share_positive": n_positive / n,
        "t_cross": float(t_cross),
        "p_cross": float(2 * stats.t.sf(abs(t_cross), n - 1)),
        "z_series": float(z_series),
        "p_series": float(2 * stats.norm.sf(abs(z_series))),
        "p_sign": float(stats.binomtest(n_positive, n, 0.5).pvalue),
        "p_wilcoxon": float(stats.wilcoxon(values).pvalue),
    }


def flag_outliers(values: pd.Series) -> pd.DataFrame:
    """Robust z-score around the median (1.4826 x MAD) and the committed flag above 3."""
    median = values.median()
    mad = (values - median).abs().median()
    z_robust = (values - median) / (MAD_SCALE_NORMAL * mad)
    return pd.DataFrame({"z_robust": z_robust, "is_outlier": z_robust.abs() > OUTLIER_MAD_MAX})


def compute_path(abnormal: pd.DataFrame, days: tuple[int, int] = DAYS_PATH) -> pd.DataFrame:
    """AAR per event day with its cross-sectional t-statistic, and the CAAR cumulated from the first day."""
    window = abnormal[abnormal["day_event"].between(*days)]
    path = window.groupby("day_event")["return_abnormal"].agg(aar="mean", sd="std", n_deals="count").reset_index()
    path["t_cross"] = path["aar"] / (path["sd"] / np.sqrt(path["n_deals"]))
    path["caar"] = path["aar"].cumsum()
    return path.drop(columns="sd")


def count_overlaps(events_sample: pd.DataFrame, calendar: pd.DataFrame, windows: tuple) -> pd.DataFrame:
    """Pairs of deals whose event windows share at least one trading day (calendar clustering)."""
    position = dict(zip(calendar["date"], calendar["position"]))
    positions = events_sample["date_event"].map(position).to_numpy()
    distances = np.abs(positions[:, None] - positions[None, :])[np.triu_indices(len(positions), k=1)]
    return pd.DataFrame([
        {"window": label_window(window), "n_pairs_overlapping": int((distances <= window[1] - window[0]).sum()),
         "n_pairs": len(distances)}
        for window in windows
    ])


def summarize_models(models: pd.DataFrame) -> pd.DataFrame:
    """Distribution of alpha, beta and adjusted R-squared across deals, for item a)."""
    rows = []
    for column, label in [("alpha", "alpha"), ("beta", "beta"), ("r2_adj", "adjusted R-squared")]:
        values = models[column]
        rows.append({"statistic": label, "mean": values.mean(), "median": values.median(), "sd": values.std(ddof=1),
                     "min": values.min(), "q25": values.quantile(0.25), "q75": values.quantile(0.75), "max": values.max()})
    return pd.DataFrame(rows)


def build_study(data: SimpleNamespace) -> SimpleNamespace:
    """Baseline event study: market model on days -250 to -50, CARs over the baseline windows."""
    models = estimate_market_model(data.panel, WINDOWS_ESTIMATION["baseline"])
    abnormal = compute_abnormal(data.panel, models)
    windows_all = WINDOWS_EVENT_BASELINE + WINDOWS_EVENT_SENSITIVITY
    cars = {window: compute_cars(abnormal, window) for window in WINDOWS_EVENT_BASELINE}
    tests = pd.DataFrame([{"window": label_window(window), **test_cars(frame)} for window, frame in cars.items()])

    deals = data.sample[["deal_id", "acquirer_name", "acquirer_ticker", "date_announcement", "date_event"]].merge(models, on="deal_id")
    outliers = []
    for window, frame in cars.items():
        label = label_window(window)
        flags = flag_outliers(frame.set_index("deal_id")["car"])
        deals = deals.merge(frame[["deal_id", "car"]].rename(columns={"car": f"car {label}"}), on="deal_id")
        flagged = flags[flags["is_outlier"]].reset_index().assign(window=label)
        outliers.append(flagged.merge(frame[["deal_id", "car"]], on="deal_id"))
    outliers = pd.concat(outliers, ignore_index=True).merge(data.sample[["deal_id", "acquirer_ticker"]], on="deal_id")

    beta = models["beta"]
    return SimpleNamespace(
        models=models,
        models_summary=summarize_models(models),
        n_beta_significant=int((models["p_beta"] < 0.05).sum()),
        n_alpha_significant=int((models["p_alpha"] < 0.05).sum()),
        n_excluded_minimum=int((~models["is_estimated"]).sum()),
        abnormal=abnormal,
        cars=cars,
        tests=tests,
        path=compute_path(abnormal),
        deals=deals,
        outliers_flagged=outliers[["window", "deal_id", "acquirer_ticker", "car", "z_robust"]],
        overlaps=count_overlaps(data.sample[["deal_id", "date_event"]], data.calendar, windows_all),
        is_beta_plausible=bool(beta.between(0, 3).all()),
    )


def describe_study(study: SimpleNamespace) -> list[str]:
    """Return log lines with the estimation output per deal, the tests and the flagged deals."""
    lines = [
        "EVENT STUDY (G4): baseline specification of vault note 22",
        (f"market model on days {WINDOWS_ESTIMATION['baseline']}, minimum {N_ESTIMATION_MIN} returns; "
         f"deals below the minimum: {study.n_excluded_minimum}"),
        (f"betas significant at 5%: {study.n_beta_significant} of {len(study.models)}; "
         f"alphas significant at 5%: {study.n_alpha_significant}; all betas between 0 and 3: {study.is_beta_plausible}"),
    ]
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.max_colwidth", 50,
                           "display.float_format", "{:.6f}".format):
        for name, table in [("models (per deal OLS output)", study.models), ("models_summary", study.models_summary),
                            ("tests", study.tests), ("path", study.path), ("deals (CARs per deal)", study.deals),
                            ("outliers_flagged (flagged, not removed)", study.outliers_flagged),
                            ("overlaps", study.overlaps)]:
            lines += ["", f"--- {name} ({len(table)} rows)", table.to_string(index=False)]
    return lines


# --- checks before the sensitivity analysis (G5): data error or genuine reaction ----------------


def check_dates(abnormal: pd.DataFrame, sample: pd.DataFrame, days: tuple[int, int] = DAYS_PATH) -> pd.DataFrame:
    """Per deal: the event day of the largest standardized abnormal move (|AR| / sigma) within the window.
    A date carries information if the largest moves cluster on day 0 and +1."""
    window = abnormal[abnormal["day_event"].between(*days)].assign(
        z=lambda frame: frame["return_abnormal"] / frame["sigma_residual"])
    rows = []
    for deal_id, days_deal in window.groupby("deal_id"):
        top = days_deal.loc[days_deal["z"].abs().idxmax()]
        z_by_day = days_deal.set_index("day_event")["z"]
        rows.append({"deal_id": deal_id, "day_max": int(top["day_event"]), "z_max": float(top["z"]),
                     "ar_max": float(top["return_abnormal"]), "z_day_0": float(z_by_day[0]), "z_day_1": float(z_by_day[1])})
    dates = pd.DataFrame(rows).merge(sample[["deal_id", "acquirer_ticker", "date_event"]], on="deal_id")
    dates["is_peak_announcement"] = dates["day_max"].between(0, 1)
    return dates


def check_flagged(study: SimpleNamespace, data: SimpleNamespace, audit: SimpleNamespace) -> pd.DataFrame:
    """For each deal flagged by the outlier rule: is the move a data error (reversal, capital event,
    share change on the day) or a lasting repricing on the event day?"""
    rows = []
    for deal_id in study.outliers_flagged["deal_id"].unique():
        deal = data.sample.loc[data.sample["deal_id"] == deal_id].iloc[0]
        prices = data.panel.loc[data.panel["deal_id"] == deal_id, ["day_event", "date"]].merge(
            data.returns.loc[data.returns["permno"] == deal["permno"], ["date", "price"]], on="date").set_index("day_event")["price"]
        shares = audit.events_located[(audit.events_located["deal_id"] == deal_id)
                                      & audit.events_located["day_event"].between(*WINDOW_EVENT_WIDEST)]
        move = prices[0] - prices[-1]
        rows.append({
            "deal_id": deal_id,
            "acquirer_ticker": deal["acquirer_ticker"],
            "target_name": deal["target_name"],
            "price_day_minus_1": prices[-1],
            "price_day_0": prices[0],
            "price_day_5": prices[5],
            # share of the day-0 move undone by day +5; a typo price would be undone almost fully
            "share_reversed": float(-(prices[5] - prices[0]) / move),
            "n_capital_events_in_window": len(shares),
        })
    flagged = pd.DataFrame(rows)
    flagged["is_data_error_suspected"] = (flagged["share_reversed"] > 0.5) | (flagged["n_capital_events_in_window"] > 0)
    return flagged


# --- sensitivity (G5): the grid committed at G3, read by the addendum ---------------------------


def estimate_models(panel: pd.DataFrame, estimation: str) -> pd.DataFrame:
    """Normal-return model for one estimation choice of the grid."""
    if estimation == MODEL_MARKET_ADJUSTED:
        return build_market_adjusted(panel)
    return estimate_market_model(panel, WINDOWS_ESTIMATION[estimation])


def winsorize(values: pd.Series, quantiles: tuple[float, float] = QUANTILES_WINSOR) -> pd.Series:
    """Cap values at the given quantiles (pandas linear interpolation)."""
    low, high = values.quantile(list(quantiles))
    return values.clip(lower=low, upper=high)


def build_sensitivity(data: SimpleNamespace, study: SimpleNamespace, audit: SimpleNamespace) -> SimpleNamespace:
    """(i) every event window under every estimation choice; (ii) outlier variants on the baseline."""
    rows = []
    for estimation in ESTIMATIONS:
        models = estimate_models(data.panel, estimation)
        abnormal = compute_abnormal(data.panel, models)
        for window in WINDOWS_EVENT_BASELINE + WINDOWS_EVENT_SENSITIVITY:
            rows.append({"estimation": estimation, "window": label_window(window),
                         "is_primary": window[1] - window[0] + 1 <= DAYS_PRIMARY_MAX,
                         "n_excluded_minimum": int((~models["is_estimated"]).sum()),
                         **test_cars(compute_cars(abnormal, window))})
    windows = pd.DataFrame(rows)

    # tickers of repeat acquirers carry the announcement year (WDC 2011, SLB 2015)
    is_repeat = data.sample["acquirer_ticker"].duplicated(keep=False)
    tickers = (data.sample["acquirer_ticker"]
               + np.where(is_repeat, " " + data.sample["date_announcement"].dt.year.astype(str), "")).set_axis(data.sample["deal_id"])
    rows = []
    for window, cars in study.cars.items():
        flags = flag_outliers(cars.set_index("deal_id")["car"])
        ids_outlier = tuple(flags.index[flags["is_outlier"]])
        variants = [("all deals", ())] + [("without outliers (MAD rule)", ids_outlier)] + list(DEALS_NAMED.items())
        for variant, ids_dropped in variants:
            kept = cars[~cars["deal_id"].isin(ids_dropped)]
            rows.append({"variant": variant, "window": label_window(window),
                         "deals_dropped": ", ".join(tickers[list(ids_dropped)]) or "none", **test_cars(kept)})
        rows.append({"variant": "winsorized 5/95", "window": label_window(window), "deals_dropped": "none",
                     **test_cars(cars.assign(car=winsorize(cars["car"])))})
    outliers = pd.DataFrame(rows)
    order = ["all deals", "without outliers (MAD rule)", "winsorized 5/95", *DEALS_NAMED]
    outliers = outliers.sort_values(["window", "variant"], key=lambda column: column.map(
        {**{label_window(window): index for index, window in enumerate(WINDOWS_EVENT_BASELINE)},
         **{variant: index for index, variant in enumerate(order)}}), ignore_index=True)

    primary = windows[windows["is_primary"]]
    is_significant = primary["p_cross"] < LEVEL_TEST
    is_significant_outliers = outliers["p_cross"] < LEVEL_TEST
    keeps_all = outliers["variant"].isin(["all deals", "winsorized 5/95"])
    survival = {
        "n_cells": len(windows),
        "n_primary": len(primary),
        "n_primary_negative": int((primary["caar"] < 0).sum()),
        "n_primary_significant_positive": int((is_significant & (primary["caar"] > 0)).sum()),
        "n_primary_significant_negative": int((is_significant & (primary["caar"] < 0)).sum()),
        "n_cells_significant": int((windows["p_cross"] < LEVEL_TEST).sum()),
        "n_outlier_rows_significant_negative": int((is_significant_outliers & (outliers["caar"] < 0)).sum()),
        "n_outlier_rows_significant_negative_all_deals": int((is_significant_outliers & (outliers["caar"] < 0) & keeps_all).sum()),
        "n_outlier_medians_significant_negative": int(((outliers["p_wilcoxon"] < LEVEL_TEST) & (outliers["car_median"] < 0)
                                                       & keeps_all).sum()),
    }
    survival["is_failed"] = survival["n_primary_significant_positive"] > 0
    survival["is_sharpened"] = survival["n_outlier_rows_significant_negative_all_deals"] > 0

    dates = check_dates(study.abnormal, data.sample)
    return SimpleNamespace(
        windows=windows,
        outliers=outliers,
        survival=survival,
        flagged=check_flagged(study, data, audit),
        dates=dates,
        n_dates_peak_announcement=int(dates["is_peak_announcement"].sum()),
        n_dates_peak_expected=len(dates) * 2 / (DAYS_PATH[1] - DAYS_PATH[0] + 1),
    )


def describe_sensitivity(sensitivity: SimpleNamespace) -> list[str]:
    """Return log lines with the pre-checks, both sensitivity tables and the survival tally."""
    lines = [
        "SENSITIVITY (G5): grid of vault note 22, read by its addendum",
        (f"largest abnormal move on day 0 or +1: {sensitivity.n_dates_peak_announcement} of {len(sensitivity.dates)} deals "
         f"(by chance: {sensitivity.n_dates_peak_expected:.1f})"),
        *[f"survival  {key:<52}{value}" for key, value in sensitivity.survival.items()],
    ]
    with pd.option_context("display.width", 300, "display.max_columns", 30, "display.max_colwidth", 60,
                           "display.float_format", "{:.6f}".format):
        for name, table in [("flagged (data error or genuine)", sensitivity.flagged), ("dates", sensitivity.dates),
                            ("windows (i)", sensitivity.windows), ("outliers (ii)", sensitivity.outliers)]:
            lines += ["", f"--- {name} ({len(table)} rows)", table.to_string(index=False)]
    return lines


# --- facts for the report text (G6): every scalar the prose cites, computed once here ----------


def build_facts(deals_raw: pd.DataFrame, prices_raw: pd.DataFrame, data: SimpleNamespace,
                study: SimpleNamespace, sensitivity: SimpleNamespace) -> dict:
    """Named scalars quoted in the report text; tables stay in their own objects."""
    coverage = data.panel_check.coverage.set_index("acquirer_ticker")
    days_before = data.panel_check.coverage.set_index("deal_id")["n_returns_before"]
    splits_all = data.returns[data.returns["split_ratio"] != 1.0]
    splits_panel = data.panel_check.splits
    dispersion = {}
    for window, cars in study.cars.items():
        sd_implied = np.sqrt((cars["n_days"] * cars["sigma_residual"] ** 2).mean())
        dispersion[label_window(window)] = float(cars["car"].std(ddof=1) / sd_implied)
    path = study.path.set_index("day_event")
    tests = study.tests.set_index("window")
    flagged = sensitivity.flagged.set_index("acquirer_ticker")
    return {
        "n_deals_file": len(deals_raw),
        "n_deals": len(data.sample),
        "n_rows_prices": len(prices_raw),
        "n_permnos": int(prices_raw["permno"].nunique()),
        "date_prices_first": prices_raw["date"].min(),
        "date_prices_last": prices_raw["date"].max(),
        "date_announcement_first": deals_raw["date_announcement"].min(),
        "date_announcement_last": deals_raw["date_announcement"].max(),
        "n_trading_days": len(data.calendar),
        # price range of the two Berkshire series (class A is the one named in the deal file)
        "price_range_brk": {share_class: (float(series["price"].min()), float(series["price"].max()))
                            for share_class, permno in (("A", PERMNO_SHARE_CLASS["BRK.A"]), ("B", 83443))
                            for series in [prices_raw[prices_raw["permno"] == permno]]},
        "deal_value_median": float(data.sample["deal_value"].median()),
        "deal_value_min": float(data.sample["deal_value"].min()),
        "deal_value_max": float(data.sample["deal_value"].max()),
        "n_targets_non_us": int((data.sample.merge(deals_raw.assign(deal_id=range(1, len(deals_raw) + 1))[["deal_id", "target_nation"]],
                                                   on="deal_id")["target_nation"] != "United States").sum()),
        "return_market_event": data.calendar.set_index("date")["return_market"].reindex(
            data.sample.set_index("deal_id")["date_event"]).set_axis(data.sample["deal_id"]).to_dict(),
        "n_splits": len(splits_all),
        "n_splits_estimation": int(splits_panel["day_event"].between(*WINDOW_ESTIMATION_BRIEF).sum()),
        "n_shifted": int(data.sample["is_shifted"].sum()),
        "n_estimation_baseline": WINDOW_ESTIMATION_BRIEF[1] - WINDOW_ESTIMATION_BRIEF[0] + 1,
        "n_estimation_kmi": int(coverage.loc["KMI", "n_returns_estimation_brief"]),
        "n_days_before_min_full": int(days_before[days_before >= -WINDOWS_ESTIMATION["baseline"][0]].min()),
        "dispersion_ratio": dispersion,
        "dispersion_ratio_min": min(dispersion.values()),
        "dispersion_ratio_max": max(dispersion.values()),
        "path_t_max": float(path["t_cross"].abs().max()),
        "path_t_critical": float(stats.t.ppf(1 - LEVEL_TEST / 2, len(data.sample) - 1)),
        "caar_path_end": float(path["caar"].iloc[-1]),
        "caar_day_2": float(path.loc[2, "caar"]),
        "n_positive": {window: round(row["share_positive"] * row["n_deals"]) for window, row in tests.iterrows()},
        "share_reversed": flagged["share_reversed"].to_dict(),
        "spread_estimation_primary": float(sensitivity.windows[sensitivity.windows["is_primary"]]
                                           .groupby("window")["caar"].agg(lambda values: values.max() - values.min()).max()),
    }


# --- run log ---------------------------------------------------------------------------------


def describe_table(table: pd.DataFrame, name: str) -> list[str]:
    """Return log lines with the shape and column types of a table."""
    lines = [f"{name}: {len(table):,} rows, {table.shape[1]} columns"]
    lines += [f"  {column:<20} {str(dtype)}" for column, dtype in table.dtypes.items()]
    return lines


def write_log(lines: list[str], path: Path) -> None:
    """Overwrite the run log with the collected lines."""
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --- run -------------------------------------------------------------------------------------


def run(file_deals: Path | str | None = None, file_prices: Path | str | None = None,
        file_log: Path | str | None = None) -> SimpleNamespace:
    """Compute every object the report uses and write the run log; paths not given are looked up
    next to this script (data files) or default to the run log next to it."""
    time_start = dt.datetime.now().astimezone()
    file_deals = Path(file_deals) if file_deals is not None else find_file(FILES_DEALS, "deals")
    file_prices = Path(file_prices) if file_prices is not None else find_file(FILES_PRICES, "prices")
    file_log = Path(file_log) if file_log is not None else FILE_LOG
    files_input = (file_deals, file_prices)
    hashes_before = {path.name: hash_file(path) for path in files_input}

    deals_raw = load_deals(file_deals)
    prices_raw = load_prices(file_prices)
    audit = run_audit(deals_raw, prices_raw)
    data = build_sample(deals_raw, prices_raw, audit)
    study = build_study(data)
    sensitivity = build_sensitivity(data, study, audit)
    facts = build_facts(deals_raw, prices_raw, data, study, sensitivity)

    hashes_after = {path.name: hash_file(path) for path in files_input}
    is_input_unchanged = hashes_before == hashes_after
    if not is_input_unchanged:
        raise RuntimeError("an input file changed during the run")

    log = [
        "Run log: Task 1 event study (analysis-adv-corp-fin-group-assignment-task-1.py)",
        f"started      {time_start.isoformat(timespec='seconds')}",
        f"python       {platform.python_version()} ({sys.platform})",
        *[f"{package:<13}{importlib.metadata.version(package)}" for package in PACKAGES_LOGGED],
        "",
        "files used (relative to the script's folder if inside it)",
        f"  deals        {describe_path(file_deals)}",
        f"  prices       {describe_path(file_prices)}",
        f"  log          {describe_path(file_log)}",
        "",
        "input files (SHA-256, unchanged after the run: " + ("yes" if is_input_unchanged else "NO") + ")",
        *[f"  {name}  {digest}" for name, digest in hashes_before.items()],
        "",
        *describe_table(deals_raw, "deals_raw"),
        "",
        *describe_table(prices_raw, "prices_raw"),
        "",
        *describe_audit(audit),
        "",
        *describe_sample(data),
        "",
        *describe_study(study),
        "",
        *describe_sensitivity(sensitivity),
        "",
        "FACTS quoted in the report text",
        *[f"  {key:<28}{value}" for key, value in facts.items()],
    ]
    time_end = dt.datetime.now().astimezone()
    log += ["", f"finished     {time_end.isoformat(timespec='seconds')}"]
    write_log(log, file_log)

    return SimpleNamespace(
        deals_raw=deals_raw,
        prices_raw=prices_raw,
        audit=audit,
        data=data,
        study=study,
        sensitivity=sensitivity,
        facts=facts,
        files_used=SimpleNamespace(deals=file_deals, prices=file_prices, log=file_log),
        hashes_input=hashes_before,
        time_run=time_start,
    )


def parse_arguments(arguments: list[str] | None = None) -> argparse.Namespace:
    """Command-line options for the three paths; each defaults as in `run()`."""
    parser = argparse.ArgumentParser(description="Task 1 event study: computes every result and writes the run log.")
    def describe_default(candidates: tuple[Path, ...]) -> str:
        return "default: next to this script, " + ", else ".join(f"'{path.name}'" for path in candidates)

    parser.add_argument("--deals", type=Path, help=f"acquisitions file ({describe_default(FILES_DEALS)})")
    parser.add_argument("--prices", type=Path, help=f"share price file ({describe_default(FILES_PRICES)})")
    parser.add_argument("--log", type=Path, help=f"run log (default: {FILE_LOG.name} next to this script)")
    return parser.parse_args(arguments)


if __name__ == "__main__":
    arguments = parse_arguments()
    try:
        results = run(arguments.deals, arguments.prices, arguments.log)
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from None
    print(f"run log written to {results.files_used.log}")
