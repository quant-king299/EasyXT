#!/usr/bin/env python3
"""Compare the existing 大QMT log with an EasyXT ETF rotation run.

The QMT terminal may prefix the first target line with a timestamp, therefore
target rows are matched anywhere in the line rather than only at its start.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd


DATE_RE = re.compile(r"\[ETF主题\] ===== (\d{8}) 调仓开始 =====")
TARGET_RE = re.compile(r"\b([1-5])\.\s*(\d{6}\.(?:SZ|SH))\b")
SUMMARY_RE = re.compile(r"候选=(\d+).*?卖出=(\d+).*?买入=(\d+)")


def parse_qmt_log(path: Path) -> pd.DataFrame:
    rows: list[dict] = []
    current: dict | None = None
    in_targets = False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        date_match = DATE_RE.search(line)
        if date_match:
            if current:
                rows.append(current)
            current = {"date": pd.to_datetime(date_match.group(1)).date().isoformat(),
                       "targets": [], "buy_count": None, "sell_count": None}
            in_targets = False
            continue
        if current is None:
            continue
        if "[ETF主题][目标前5]" in line:
            in_targets = True
            continue
        summary = SUMMARY_RE.search(line)
        if summary:
            current["eligible"] = int(summary.group(1))
            current["sell_count"] = int(summary.group(2))
            current["buy_count"] = int(summary.group(3))
            in_targets = False
            continue
        if in_targets:
            target = TARGET_RE.search(line)
            if target:
                current["targets"].append(target.group(2))
    if current:
        rows.append(current)
    result = pd.DataFrame(rows)
    result["targets"] = result["targets"].map(lambda codes: ",".join(codes))
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--qmt-log", required=True)
    parser.add_argument("--easy-daily", required=True)
    args = parser.parse_args()
    qmt = parse_qmt_log(Path(args.qmt_log))
    easy = pd.read_csv(args.easy_daily, dtype={"date": str})
    merged = qmt.merge(easy, on="date", how="inner", suffixes=("_qmt", "_easy"))
    merged["target_match"] = merged["targets_qmt"].map(lambda value: set(filter(None, value.split(",")))) == merged["targets_easy"].map(lambda value: set(filter(None, value.split(","))))
    merged["trade_match"] = ((merged["buy_count_qmt"] == merged["buy_count_easy"]) &
                             (merged["sell_count_qmt"] == merged["sell_count_easy"]))
    print("[对比] QMT有效调仓日=%d，EasyXT交易日=%d，可对比=%d" % (len(qmt), len(easy), len(merged)))
    print("[对比] 目标池一致=%d/%d；买卖数量一致=%d/%d；两者同时一致=%d/%d" % (
        merged["target_match"].sum(), len(merged), merged["trade_match"].sum(), len(merged),
        (merged["target_match"] & merged["trade_match"]).sum(), len(merged)))
    mismatch = merged[~merged["target_match"] | ~merged["trade_match"]]
    if not mismatch.empty:
        print("[首个差异]")
        print(mismatch[["date", "targets_qmt", "targets_easy", "buy_count_qmt", "buy_count_easy",
                        "sell_count_qmt", "sell_count_easy"]].head(10).to_string(index=False))
    missing = qmt[qmt["targets"].map(lambda value: not value)]
    print("[解析检查] 没有解析到目标行的QMT调仓日=%d" % len(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
