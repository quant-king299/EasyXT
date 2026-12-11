#!/usr/bin/env python3
"""Use a Windows EasyXT data node to reproduce the ETF 热门主题轮动 signal path.

This is intentionally a research/backtest helper.  It does not place orders.
Signals use the prior completed daily bar and execute on the next trading day's
open, matching the converted 大QMT strategy's ``closes[:-1]`` convention.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import numpy as np
import pandas as pd


DEFAULT_NODE = "http://wukunfeng.local:18820"
PREFIXES = ("51", "56", "58", "159")
MIN_VALID_LISTING_DATE = 19900101


def request_json(url: str, payload: dict | None = None, timeout: int = 180) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data else {}
    request = Request(url, data=data, headers=headers, method="POST" if data else "GET")
    # ``wukunfeng.local`` is a LAN node.  Ignore shell proxy variables, which
    # otherwise turn a valid local request into the proxy's 502 response.
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError("HTTP %s from %s: %s" % (exc.code, url, body)) from exc


def prefer_ipv4(node: str) -> str:
    """Avoid a stale/unreachable IPv6 mDNS record delaying every request."""
    parsed = urlsplit(node)
    host = parsed.hostname
    if not host or host.replace(".", "").isdigit():
        return node
    try:
        ipv4 = socket.gethostbyname(host)
    except OSError:
        return node
    netloc = ipv4 + ((":" + str(parsed.port)) if parsed.port else "")
    return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))


def _date_to_int(value: object) -> int:
    digits = "".join(char for char in str(value or "") if char.isdigit())
    return int(digits[:8]) if len(digits) >= 8 else 0


def _is_etf(code: str, detail: dict) -> bool:
    product_type = detail.get("ProductType", detail.get("product_type"))
    try:
        if product_type not in (None, ""):
            return int(product_type) == 203
    except (TypeError, ValueError):
        return False
    return code.split(".")[0].startswith(PREFIXES)


def get_etf_codes(node: str, pool_snapshot: str = "") -> tuple[list[str], dict[str, int]]:
    if pool_snapshot:
        snapshot = pd.read_csv(pool_snapshot, encoding="utf-8-sig")
        required = {"code", "open_date"}
        if not required.issubset(snapshot.columns):
            raise ValueError("ETF pool snapshot must contain: code, open_date")
        snapshot = snapshot.dropna(subset=["code", "open_date"]).copy()
        codes = snapshot["code"].astype(str).tolist()
        listing_dates = {
            code: _date_to_int(open_date)
            for code, open_date in zip(snapshot["code"], snapshot["open_date"])
        }
        codes = [code for code in codes if listing_dates.get(code, 0) >= MIN_VALID_LISTING_DATE]
        print("[数据] 使用QMT原始ETF池快照=%s，ETF=%d" % (pool_snapshot, len(codes)), flush=True)
        return codes, listing_dates

    payload = request_json(node + "/stocks?sector=%E6%B2%AA%E6%B7%B1%E5%9F%BA%E9%87%91&source=xtquant")
    all_codes = [str(code) for code in payload["stocks"]]
    details: dict[str, dict] = {}
    batch_size = 200
    for offset in range(0, len(all_codes), batch_size):
        response = request_json(node + "/instruments", {"symbols": all_codes[offset : offset + batch_size]})
        details.update(response.get("data", {}))
    # Keep the QMT sector order.  The converted strategy applies the same
    # ProductType/OpenDate checks before every historical rebalance.
    codes = []
    listing_dates: dict[str, int] = {}
    seen = set()
    for code in all_codes:
        detail = details.get(code, {})
        open_date = _date_to_int(detail.get("OpenDate", detail.get("OpenDateStr", 0)))
        if code in seen or not _is_etf(code, detail) or open_date < MIN_VALID_LISTING_DATE:
            continue
        seen.add(code)
        codes.append(code)
        listing_dates[code] = open_date
    print("[数据] 沪深基金=%d，按ProductType/OpenDate筛出的ETF=%d" %
          (payload["count"], len(codes)), flush=True)
    return codes, listing_dates


def get_bars(node: str, codes: list[str], listing_dates: dict[str, int], start: str, end: str,
             batch_size: int, count: int = -1) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    total = (len(codes) + batch_size - 1) // batch_size
    for index in range(total):
        batch = codes[index * batch_size : (index + 1) * batch_size]
        started = time.time()
        response = request_json(node + "/bars", {
            "symbols": batch, "start_time": start, "end_time": end,
            "period": "1d", "count": count, "source": "xtquant", "fill_data": True,
        })
        records = []
        for code, rows in response.get("data", {}).items():
            for row in rows or []:
                row["code"] = code
                records.append(row)
        if records:
            frame = pd.DataFrame(records)
            frames.append(frame)
        print("[数据] 批次 %d/%d：%d只，%d根K线，%.1fs" %
              (index + 1, total, len(batch), len(records), time.time() - started), flush=True)
    if not frames:
        return pd.DataFrame()
    data = pd.concat(frames, ignore_index=True)
    data["date"] = pd.to_datetime(data["date"].astype(str), format="%Y%m%d", errors="coerce")
    for col in ("open", "close", "amount"):
        data[col] = pd.to_numeric(data[col], errors="coerce")
    data = data.dropna(subset=["date", "open", "close"])
    # QMT may fill a suspension gap, but a pre-listing bar must never exist in
    # a historical pool.  Filter it explicitly using the native OpenDate.
    data["_listing_date"] = data["code"].map(listing_dates)
    data = data[data["date"] >= pd.to_datetime(data["_listing_date"].astype(str), format="%Y%m%d")]
    # The converted QMT strategy subsequently calls ``bars.groupby('code')``.
    # Pandas sorts group keys by default, so its rows (and ``method='first'``
    # tie-breaks) use lexical code order rather than the sector-query order.
    # The snapshot still fixes the *universe*, but not the rank tie-break.
    order = {code: index for index, code in enumerate(sorted(codes))}
    data["_code_order"] = data["code"].map(order)
    data = data.sort_values(["_code_order", "date"])
    return data.drop_duplicates(["date", "code"], keep="last").drop(columns=["_listing_date"])


def build_ranked_signals(data: pd.DataFrame, debug_date: pd.Timestamp | None = None) -> pd.DataFrame:
    """Vectorized equivalent of the converted strategy's per-day rank calculation."""
    frame = data[["code", "date", "close", "amount", "_code_order"]].copy()
    frame = frame.sort_values(["_code_order", "date"])
    grouped = frame.groupby("code", sort=False)
    frame["_bar_count"] = grouped.cumcount() + 1
    for window in (5, 10, 20, 30, 60):
        frame["ma%d" % window] = grouped["close"].transform(
            lambda values, w=window: values.rolling(w, min_periods=w).mean()
        )
    changes = []
    for period in (5, 10, 20):
        base = grouped["close"].shift(period - 1)
        changes.append((frame["close"] / base - 1.0) * 100.0)
    frame["momentum"] = pd.concat(changes, axis=1).mean(axis=1)
    frame["ma_score"] = 20 * (
        (frame["ma5"] > frame["ma10"]).astype(int) +
        (frame["ma10"] > frame["ma20"]).astype(int) +
        (frame["ma20"] > frame["ma30"]).astype(int) +
        (frame["ma30"] > frame["ma60"]).astype(int) +
        (frame["ma5"] > frame["ma60"]).astype(int)
    )
    trading_dates = np.sort(frame["date"].unique())
    next_dates = dict(zip(trading_dates[:-1], trading_dates[1:]))
    # A row dated T is the completed signal bar; its decisions trade at T+1.
    frame["trade_date"] = frame["date"].map(next_dates)
    if debug_date is not None:
        all_day = frame[frame["trade_date"] == debug_date]
        history_ok = all_day[all_day["_bar_count"] >= 60]
        amount_ok = history_ok[history_ok["amount"] >= 1_000_000]
        momentum_ok = amount_ok[amount_ok["momentum"].notna()]
        near_threshold = history_ok[(history_ok["amount"] >= 500_000) &
                                    (history_ok["amount"] < 1_500_000)]
        print("[诊断] %s：有前日K线=%d，满60根=%d，成交额达标=%d，动量有效=%d" % (
            debug_date.date(), len(all_day), len(history_ok), len(amount_ok), len(momentum_ok)
        ), flush=True)
        print("[诊断] 接近100万成交额阈值的ETF：%s" %
              ", ".join("%s=%.0f" % (row.code, row.amount) for row in near_threshold.itertuples()), flush=True)
    frame = frame[(frame["_bar_count"] >= 60) & (frame["amount"] >= 1_000_000) &
                  frame["momentum"].notna() & frame["trade_date"].notna()].copy()
    frame = frame.sort_values(["trade_date", "_code_order"])
    by_day = frame.groupby("trade_date", sort=False)
    frame["mom_rank"] = by_day["momentum"].rank(ascending=False, method="first")
    frame["trend_rank"] = by_day["ma_score"].rank(ascending=False, method="first")
    frame["score"] = frame["mom_rank"] * 0.6 + frame["trend_rank"] * 0.4
    if debug_date is not None:
        raw_pool = frame[frame["trade_date"] == debug_date]
        print("[诊断] %s：数据筛选后/均线过滤前=%d，ma_score分布=%s" % (
            debug_date.date(), len(raw_pool), raw_pool["ma_score"].value_counts().sort_index().to_dict()
        ), flush=True)
    frame = frame[frame["ma_score"] >= 40].copy()
    frame = frame.sort_values(["trade_date", "score"], kind="stable")
    frame["rank"] = frame.groupby("trade_date", sort=False).cumcount() + 1
    return frame[["trade_date", "code", "momentum", "ma_score", "score", "rank"]]


def run(data: pd.DataFrame, start: str, end: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    ranked = build_ranked_signals(data)
    ranked = ranked[(ranked["trade_date"] >= pd.Timestamp(start)) & (ranked["trade_date"] <= pd.Timestamp(end))]
    held: set[str] = set()
    daily, trades = [], []
    for index, (trade_date, pool) in enumerate(ranked.groupby("trade_date", sort=True), 1):
        pool = pool.copy()
        rank_map = dict(zip(pool["code"], pool["rank"]))
        keep = set(pool.loc[pool["rank"] <= 10, "code"])
        targets = list(pool.head(5)["code"])
        sells = sorted(held - keep)
        held.difference_update(sells)
        buys = [code for code in targets if code not in held][: max(0, 5 - len(held))]
        held.update(buys)
        for code in sells:
            trades.append({"date": trade_date.date().isoformat(), "side": "SELL", "code": code,
                           "reason": "跌出前10或均线分低于40"})
        for code in buys:
            row = pool[pool["code"] == code].iloc[0]
            trades.append({"date": trade_date.date().isoformat(), "side": "BUY", "code": code,
                           "rank": int(row["rank"]), "momentum": round(float(row["momentum"]), 4),
                           "ma_score": int(row["ma_score"]), "score": round(float(row["score"]), 4)})
        daily.append({"date": trade_date.date().isoformat(), "eligible": len(pool),
                      "targets": ",".join(targets), "held": ",".join(sorted(held)),
                      "buy_count": len(buys), "sell_count": len(sells)})
        if index % 20 == 0 or buys or sells:
            print("[回测] %s 候选=%d 买=%d 卖=%d 持仓=%s" %
                  (trade_date.date(), len(pool), len(buys), len(sells), ",".join(sorted(held))), flush=True)
    return pd.DataFrame(daily), pd.DataFrame(trades)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default=DEFAULT_NODE)
    parser.add_argument("--start", default="2021-01-01")
    parser.add_argument("--end", default="2026-01-01")
    parser.add_argument("--batch-size", type=int, default=80)
    parser.add_argument("--output-dir", default="code_converter/回测结果")
    parser.add_argument("--pool-snapshot", default="",
                        help="CSV exported by 导出旧版ETF池快照.txt; preserves QMT tie-break order")
    parser.add_argument("--debug-date", default="",
                        help="print the exact ranked pool for one execution date (YYYY-MM-DD)")
    parser.add_argument("--qmt-window", action="store_true",
                        help="diagnostic mode: request exactly QMT's 61-bar window ending on --debug-date")
    args = parser.parse_args()
    node = prefer_ipv4(args.node.rstrip("/"))
    health = request_json(node + "/health")
    print("[数据] 已连接 %s，DuckDB=%s" % (health["hostname"], health["duckdb_path"]), flush=True)
    codes, listing_dates = get_etf_codes(node, args.pool_snapshot)
    # 60 completed bars are required before the first 2021 signal.
    if args.qmt_window and not args.debug_date:
        parser.error("--qmt-window requires --debug-date")
    data_end = args.debug_date.replace("-", "") if args.qmt_window else args.end.replace("-", "")
    data_start = "" if args.qmt_window else "20200901"
    data_count = 61 if args.qmt_window else -1
    data = get_bars(node, codes, listing_dates, data_start, data_end, args.batch_size, data_count)
    if data.empty:
        print("[失败] 数据节点未返回ETF日线", file=sys.stderr)
        return 2
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    if args.debug_date:
        debug_date = pd.Timestamp(args.debug_date)
        expected = {code for code, open_date in listing_dates.items()
                    if open_date <= int(debug_date.strftime("%Y%m%d"))}
        seen = set(data.loc[data["date"] < debug_date, "code"])
        missing = sorted(expected - seen)
        print("[诊断] 历史ETF池=%d，xtquant有此前日线=%d，完全缺失=%d：%s" % (
            len(expected), len(expected & seen), len(missing), ",".join(missing)
        ), flush=True)
        ranked = build_ranked_signals(data, debug_date=debug_date)
        pool = ranked[ranked["trade_date"] == debug_date]
        print("[诊断] %s：均线过滤后候选=%d" % (debug_date.date(), len(pool)), flush=True)
        if pool.empty:
            return 3
        print(pool.head(15).to_string(index=False, formatters={
            "momentum": "{:.4f}".format, "score": "{:.4f}".format,
        }), flush=True)
        return 0
    daily, trades = run(data, args.start, args.end)
    daily.to_csv(output / "ETF热门主题轮动_EasyXT回测_每日持仓.csv", index=False, encoding="utf-8-sig")
    trades.to_csv(output / "ETF热门主题轮动_EasyXT回测_交易记录.csv", index=False, encoding="utf-8-sig")
    print("[完成] 回测区间=%s 至 %s；交易日=%d；买入=%d；卖出=%d" %
          (args.start, args.end, len(daily), int((trades["side"] == "BUY").sum()), int((trades["side"] == "SELL").sum())), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
