# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
"""
Compare QMT API data vs Local .dat file format
"""

import sys
import os
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from core.path_manager import init_paths
init_paths()

import xtdata
import pandas as pd
from datetime import datetime


def test_qmt_api_format():
    """测试 QMT API 返回的数据格式"""
    logger.info("\n" + "="*80)
    logger.info("QMT API Data Format Analysis")
    logger.info("="*80)

    stock_code = '000001.SZ'
    period = '1m'

    logger.info(f"\nFetching data: {stock_code} {period}")
    logger.info("-" * 80)

    # 使用 QMT API 获取数据
    data = xtdata.get_market_data_ex(
        stock_list=[stock_code],
        period='1m',
        count=10
    )

    if isinstance(data, dict) and stock_code in data:
        df = data[stock_code]

        logger.info(f"\n[OK] Data fetched successfully")
        logger.info(f"Shape: {df.shape}")
        logger.info(f"\nDataFrame dtypes:")
        logger.info(df.dtypes)
        logger.info(f"\nFirst 5 records:")
        logger.info(df.head())
        logger.info(f"\nColumn names: {df.columns.tolist()}")

        # 检查时间列
        if 'time' in df.columns:
            logger.info(f"\nTime column analysis:")
            logger.info(f"  First time value: {df['time'].iloc[0]} (type: {type(df['time'].iloc[0])})")
            logger.info(f"  Converted to datetime: {pd.to_datetime(df['time'].iloc[0], unit='ms')}")

        # 检查价格列
        price_cols = ['open', 'high', 'low', 'close']
        for col in price_cols:
            if col in df.columns:
                logger.info(f"\n{col} column:")
                logger.info(f"  First value: {df[col].iloc[0]} (type: {type(df[col].iloc[0])})")

        # 保存为二进制用于对比
        logger.info(f"\nSaving first record as binary for comparison:")
        first_record = df.iloc[0]
        logger.info(f"  time: {first_record['time']} ({first_record['time'].to_numpy().byteswap().tobytes().hex()})")
        logger.info(f"  open: {first_record['open']} ({pd.Series([first_record['open']]).astype('float64').byteswap().tobytes().hex()})")
        logger.info(f"  high: {first_record['high']} ({pd.Series([first_record['high']]).astype('float64').byteswap().tobytes().hex()})")
        logger.info(f"  low: {first_record['low']} ({pd.Series([first_record['low']]).astype('float64').byteswap().tobytes().hex()})")
        logger.info(f"  close: {first_record['close']} ({pd.Series([first_record['close']]).astype('float64').byteswap().tobytes().hex()})")

        # 检查成交量和成交额
        if 'volume' in df.columns:
            logger.info(f"\nvolume column:")
            logger.info(f"  First value: {df['volume'].iloc[0]} (type: {type(df['volume'].iloc[0])})")

        if 'amount' in df.columns:
            logger.info(f"\namount column:")
            logger.info(f"  First value: {df['amount'].iloc[0]} (type: {type(df['amount'].iloc[0])})")

    else:
        logger.error(f"[ERROR] Failed to fetch data")


def analyze_local_dat_file():
    """分析本地 .dat 文件的十六进制内容"""
    logger.info("\n" + "="*80)
    logger.info("Local .dat File Hex Analysis")
    logger.info("="*80)

    file_path = Path(r"D:/国金QMT交易端模拟/userdata_mini/datadir/SZ/60/000001.DAT")

    if not file_path.exists():
        logger.error(f"[ERROR] File not found: {file_path}")
        return

    logger.info(f"\nReading file: {file_path}")
    logger.info(f"File size: {file_path.stat().st_size} bytes")
    logger.info("-" * 80)

    with open(file_path, 'rb') as f:
        # 读取文件头（前 100 字节）
        header = f.read(100)

    logger.info(f"\nFirst 100 bytes (hex):")
    logger.info(header.hex())

    logger.info(f"\nFirst 100 bytes (formatted):")
    for i in range(0, min(100, len(header)), 16):
        hex_part = ' '.join(f'{b:02x}' for b in header[i:i+16])
        ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in header[i:i+16])
        logger.info(f"{i:04x}: {hex_part:<48} {ascii_part}")

    # 尝试读取数据部分（跳过可能的文件头）
    with open(file_path, 'rb') as f:
        f.seek(8)  # 跳过 8 字节头部
        data_start = f.read(64)

    logger.info(f"\nData at offset 8 (64 bytes):")
    logger.info(data_start.hex())

    logger.info(f"\nFormatted (starting at offset 8):")
    for i in range(0, min(64, len(data_start)), 16):
        hex_part = ' '.join(f'{b:02x}' for b in data_start[i:i+16])
        ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in data_start[i:i+16])
        logger.info(f"{i:04x}: {hex_part:<48} {ascii_part}")


if __name__ == '__main__':
    # 首先测试 API 格式
    test_qmt_api_format()

    # 然后分析本地文件
    analyze_local_dat_file()

    logger.info("\n" + "="*80)
    logger.info("Analysis Complete")
    logger.info("="*80)
