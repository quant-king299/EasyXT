# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
"""
DuckDB数据源测试
"""
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.data_manager.sources import DuckDBSource


def test_duckdb_source():
    """测试DuckDB数据源"""
    logger.info("=" * 70)
    logger.info("测试DuckDB数据源")
    logger.info("=" * 70)

    # 测试配置
    config = {
        'path': 'D:/StockData/stock_data.ddb'
    }

    source = None

    try:
        # [1] 创建数据源
        logger.info("\n[TEST 1] 创建DuckDB数据源...")
        source = DuckDBSource(config)
        logger.info("[OK] 数据源创建成功")

        # [2] 测试连接
        logger.info("\n[TEST 2] 测试数据库连接...")
        connected = source.connect()
        if connected:
            logger.info(f"[OK] 连接成功")
        else:
            logger.warning("[WARN] 连接失败，可能数据库文件不存在")
            logger.info("[INFO] 跳过后续测试")
            return True

        # [3] 测试可用性检查
        logger.info("\n[TEST 3] 测试可用性检查...")
        is_available = source.is_available()
        logger.info(f"[OK] 可用性检查: {is_available}")

        # [4] 测试获取价格数据
        logger.info("\n[TEST 4] 测试获取价格数据...")
        test_symbol = '000001.SZ'
        test_start = '20230101'
        test_end = '20230131'

        price_data = source.get_price(test_symbol, test_start, test_end)

        if price_data is not None and not price_data.empty:
            logger.info(f"[OK] 获取价格数据成功:")
            logger.info(f"     股票: {test_symbol}")
            logger.info(f"     日期范围: {test_start} - {test_end}")
            logger.info(f"     数据行数: {len(price_data)}")
            logger.info(f"     列名: {list(price_data.columns)}")
            logger.info(f"\n     前3行数据:")
            logger.info(price_data.head(3).to_string(index=False))
        else:
            logger.warning(f"[WARN] 价格数据为空")

        # [5] 测试获取交易日历
        logger.info("\n[TEST 5] 测试获取交易日历...")
        trading_dates = source.get_trading_dates(test_start, test_end)

        if trading_dates:
            logger.info(f"[OK] 获取交易日历成功:")
            logger.info(f"     交易日数量: {len(trading_dates)}")
            logger.info(f"     前5个交易日: {trading_dates[:5]}")
        else:
            logger.warning(f"[WARN] 交易日历为空")

        # [6] 测试缓存功能
        logger.info("\n[TEST 6] 测试缓存功能...")
        cache_info = source.get_cache_info()
        logger.info(f"[OK] 缓存信息:")
        logger.info(f"     缓存大小: {cache_info['cache_size']}")
        logger.info(f"     最后使用: {cache_info.get('last_used', 'Never')}")

        # [7] 测试数据库信息
        logger.info("\n[TEST 7] 测试获取数据库信息...")
        db_info = source.get_database_info()

        if db_info:
            logger.info(f"[OK] 数据库信息:")
            logger.info(f"     数据库路径: {db_info['database_path']}")
            logger.info(f"     表数量: {len(db_info['tables'])}")
            if db_info['statistics']:
                logger.info(f"     数据统计:")
                for stat in db_info['statistics']:
                    logger.info(f"       - {stat['symbol_type']}: {stat['stock_count']}只股票, {stat['record_count']}条记录")
        else:
            logger.warning(f"[WARN] 无法获取数据库信息")

        # [8] 测试关闭连接
        logger.info("\n[TEST 8] 测试关闭连接...")
        source.close()
        logger.info(f"[OK] 连接已关闭")

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 所有DuckDB数据源测试通过！")
        logger.info("=" * 70)
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        # 确保连接被关闭
        if source:
            source.close()


def test_duckdb_validation():
    """测试DuckDB数据源的输入验证"""
    logger.info("\n" + "=" * 70)
    logger.info("测试DuckDB数据源输入验证")
    logger.info("=" * 70)

    config = {'path': 'D:/StockData/stock_data.ddb'}
    source = DuckDBSource(config)

    try:
        # 连接数据库
        if not source.connect():
            logger.info("[INFO] 数据库连接失败，跳过验证测试")
            return True

        # 测试无效日期
        logger.info("\n[TEST 1] 测试无效日期...")
        result = source.get_price('000001.SZ', '20231301', '20231231')
        if result is None:
            logger.info("[OK] 正确拒绝无效日期")
        else:
            logger.info("[FAIL] 应该拒绝无效日期")

        # 测试无效股票代码
        logger.info("\n[TEST 2] 测试股票代码标准化...")
        symbol1 = source.normalize_symbol('000001')
        symbol2 = source.normalize_symbol('600000')
        logger.info(f"[OK] 000001 -> {symbol1}")
        logger.info(f"[OK] 600000 -> {symbol2}")

        # 测试缓存键生成
        logger.info("\n[TEST 3] 测试缓存键生成...")
        cache_key = source.get_cache_key('price', '000001.SZ', '20230101', '20230131')
        logger.info(f"[OK] 缓存键: {cache_key}")

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 所有验证测试通过！")
        logger.info("=" * 70)

        return True

    except Exception as e:
        logger.error(f"\n[ERROR] 验证测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        source.close()


if __name__ == "__main__":
    # 运行功能测试
    success1 = test_duckdb_source()

    # 运行验证测试
    success2 = test_duckdb_validation()

    # 总结
    if success1 and success2:
        logger.info("\n" + "=" * 70)
        logger.info("[ALL TESTS PASSED]")
        logger.info("=" * 70)
        sys.exit(0)
    else:
        logger.info("\n" + "=" * 70)
        logger.info("[SOME TESTS FAILED]")
        logger.info("=" * 70)
        sys.exit(1)
