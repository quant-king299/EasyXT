# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
#!/usr/bin/env python3
"""
检查数据库中的数据质量问题
"""

import duckdb
import pandas as pd

def check_data_quality():
    """检查数据质量"""
    duckdb_path = r'D:/StockData/stock_data.ddb'

    logger.info("=" * 80)
    logger.info("数据质量检查")
    logger.info("=" * 80)

    con = duckdb.connect(duckdb_path, read_only=True)

    # 1. 检查数据量少的股票（可能有下载问题）
    logger.info("\n[1] 数据量异常的股票（少于10条或日期异常）:")
    problem_stocks = con.execute("""
        SELECT
            stock_code,
            COUNT(*) as count,
            MIN(date) as min_date,
            MAX(date) as max_date,
            symbol_type
        FROM stock_daily
        WHERE 1=1
        GROUP BY stock_code, symbol_type
        HAVING COUNT(*) < 10
           OR MIN(date) < '1990-01-01'
           OR MAX(date) < '2020-01-01'
        ORDER BY count DESC
        LIMIT 20
    """).fetchdf()

    if not problem_stocks.empty:
        logger.info(problem_stocks.to_string(index=False))
        logger.info(f"\n共 {len(problem_stocks)} 只股票存在数据问题")
    else:
        logger.info("  [OK] 未发现明显问题")

    # 2. 检查有效数据的股票
    logger.info("\n[2] 有效数据统计（数据量 >= 50条）:")
    valid_stats = con.execute("""
        SELECT
            COUNT(DISTINCT stock_code) as stock_count,
            COUNT(*) as total_records,
            MIN(date) as earliest_date,
            MAX(date) as latest_date
        FROM (
            SELECT stock_code, date
            FROM stock_daily
            WHERE 1=1
            GROUP BY stock_code
            HAVING COUNT(*) >= 50
        ) t
        JOIN stock_daily s ON t.stock_code = s.stock_code AND 1=1
    """).fetchdf()

    logger.info(valid_stats.to_string(index=False))

    # 3. 按类型统计
    logger.info("\n[3] 按标的类型统计:")
    type_stats = con.execute("""
        SELECT
            symbol_type,
            COUNT(DISTINCT stock_code) as stock_count,
            COUNT(*) as total_records,
            COUNT(*) / COUNT(DISTINCT stock_code) as avg_records
        FROM stock_daily
        WHERE 1=1
        GROUP BY symbol_type
        ORDER BY stock_count DESC
    """).fetchdf()

    logger.info(type_stats.to_string(index=False))

    # 4. 数据完整性检查
    logger.info("\n[4] 最近数据更新情况（2025年数据）:")
    recent_stats = con.execute("""
        SELECT
            COUNT(DISTINCT stock_code) as stocks_with_2025_data,
            COUNT(*) as total_2025_records
        FROM stock_daily
        WHERE 1=1
          AND date >= '2025-01-01'
    """).fetchdf()

    logger.info(recent_stats.to_string(index=False))

    # 5. 查看正常数据的股票示例
    logger.info("\n[5] 正常数据股票示例（数据量最多的10只）:")
    normal_stocks = con.execute("""
        SELECT
            stock_code,
            symbol_type,
            COUNT(*) as count,
            MIN(date) as min_date,
            MAX(date) as max_date
        FROM stock_daily
        WHERE 1=1
        GROUP BY stock_code, symbol_type
        HAVING COUNT(*) >= 100
        ORDER BY count DESC
        LIMIT 10
    """).fetchdf()

    logger.info(normal_stocks.to_string(index=False))

    con.close()

    logger.info("\n" + "=" * 80)
    logger.info("建议:")
    logger.info("=" * 80)

    if not problem_stocks.empty:
        logger.info(f"\n发现 {len(problem_stocks)} 只股票数据异常，建议重新下载")
        logger.info("\n异常股票列表:")
        for idx, row in problem_stocks.iterrows():
            logger.info(f"  - {row['stock_code']}: {row['count']}条, {row['min_date']} ~ {row['max_date']}")

    logger.info("\n使用以下命令重新下载数据:")
    logger.info("  python tools/redownload_stocks.py --stock 000001.SZ")
    logger.info("  或者在GUI的本地数据管理中重新下载")


if __name__ == "__main__":
    check_data_quality()
