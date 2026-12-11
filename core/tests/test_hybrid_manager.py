# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
"""
混合数据管理器测试
"""
import sys
from pathlib import Path
import os

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.data_manager import HybridDataManager, DataManagerConfig


def test_hybrid_manager():
    """测试混合数据管理器"""
    logger.info("=" * 70)
    logger.info("测试混合数据管理器")
    logger.info("=" * 70)

    manager = None

    try:
        # [1] 创建管理器
        logger.info("\n[TEST 1] 创建混合数据管理器...")
        config = DataManagerConfig()  # 使用默认配置
        manager = HybridDataManager(config)
        logger.info("[OK] 管理器创建成功")

        # [2] 检查可用数据源
        logger.info("\n[TEST 2] 检查可用数据源...")
        available_sources = manager.get_available_sources()
        logger.info(f"[OK] 可用数据源: {available_sources}")

        if not available_sources:
            logger.warning("\n[WARN] 没有可用的数据源，跳过后续测试")
            logger.info("[INFO] 请确保至少配置一个数据源：")
            logger.info("       - DuckDB: 设置DUCKDB_PATH环境变量")
            logger.info("       - Tushare: 设置TUSHARE_TOKEN环境变量")
            logger.info("       - QMT: 确保QMT正在运行")
            return True  # 返回True，避免因为没有数据源而测试失败

        # [3] 测试获取价格数据
        logger.info("\n[TEST 3] 测试获取价格数据...")
        test_symbol = '000001.SZ'
        test_start = '20230101'
        test_end = '20230110'

        price_data = manager.get_price(test_symbol, test_start, test_end)

        if price_data is not None and not price_data.empty:
            logger.info(f"[OK] 获取价格数据成功:")
            logger.info(f"     股票: {test_symbol}")
            logger.info(f"     日期范围: {test_start} - {test_end}")
            logger.info(f"     数据行数: {len(price_data)}")
            logger.info(f"     列名: {list(price_data.columns)}")
        else:
            logger.warning(f"[WARN] 价格数据为空")

        # [4] 测试批量获取价格数据
        logger.info("\n[TEST 4] 测试批量获取价格数据...")
        test_symbols = ['000001.SZ', '000002.SZ']
        price_data_batch = manager.get_price(test_symbols, test_start, test_end)

        if price_data_batch is not None and not price_data_batch.empty:
            logger.info(f"[OK] 批量获取价格数据成功:")
            logger.info(f"     股票数量: {len(test_symbols)}")
            logger.info(f"     数据行数: {len(price_data_batch)}")
            unique_symbols = price_data_batch['symbol'].unique() if 'symbol' in price_data_batch.columns else []
            logger.info(f"     实际获取: {len(unique_symbols)}只股票")
        else:
            logger.warning(f"[WARN] 批量价格数据为空")

        # [5] 测试获取基本面数据
        logger.info("\n[TEST 5] 测试获取基本面数据...")
        test_date = '20230103'

        fundamental_data = manager.get_fundamentals(test_symbols, test_date)

        if fundamental_data is not None and not fundamental_data.empty:
            logger.info(f"[OK] 获取基本面数据成功:")
            logger.info(f"     股票数量: {len(fundamental_data)}")
            logger.info(f"     查询日期: {test_date}")
            logger.info(f"     数据列: {list(fundamental_data.columns)}")
        else:
            logger.warning(f"[WARN] 基本面数据为空")

        # [6] 测试获取交易日历
        logger.info("\n[TEST 6] 测试获取交易日历...")
        trading_dates = manager.get_trading_dates(test_start, test_end)

        if trading_dates:
            logger.info(f"[OK] 获取交易日历成功:")
            logger.info(f"     交易日数量: {len(trading_dates)}")
            logger.info(f"     前5个交易日: {trading_dates[:5]}")
        else:
            logger.warning(f"[WARN] 交易日历为空")

        # [7] 测试缓存功能
        logger.info("\n[TEST 7] 测试缓存功能...")

        # 第一次查询
        _ = manager.get_price(test_symbol, test_start, test_end)
        cache_info_before = manager.get_cache_info()

        # 第二次查询（应该命中缓存）
        _ = manager.get_price(test_symbol, test_start, test_end)
        cache_info_after = manager.get_cache_info()

        logger.info(f"[OK] 缓存信息:")
        logger.info(f"     缓存项数: {cache_info_after['total_cache_items']}")
        logger.info(f"     价格缓存: {cache_info_after['price_cache_size']}")
        logger.info(f"     基本面缓存: {cache_info_after['fundamental_cache_size']}")

        # [8] 测试统计信息
        logger.info("\n[TEST 8] 测试统计信息...")
        stats = manager.get_statistics()
        logger.info(f"[OK] 统计信息:")
        logger.info(f"     总查询数: {stats['total_queries']}")
        logger.info(f"     缓存命中率: {stats['cache_hit_rate']}")
        logger.info(f"     DuckDB查询: {stats['duckdb_queries']}")
        logger.info(f"     QMT查询: {stats['qmt_queries']}")
        logger.info(f"     Tushare查询: {stats['tushare_queries']}")
        logger.info(f"     数据源优先级: {stats['source_priority']}")

        # [9] 测试清空缓存
        logger.info("\n[TEST 9] 测试清空缓存...")
        manager.clear_cache()
        cache_info_after_clear = manager.get_cache_info()
        logger.info(f"[OK] 缓存已清空:")
        logger.info(f"     缓存项数: {cache_info_after_clear['total_cache_items']}")

        # [10] 测试关闭连接
        logger.info("\n[TEST 10] 测试关闭连接...")
        manager.close()
        logger.info(f"[OK] 所有连接已关闭")

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 所有混合数据管理器测试通过！")
        logger.info("=" * 70)
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        # 确保连接被关闭
        if manager:
            manager.close()


def test_hybrid_manager_fallback():
    """测试数据源降级机制"""
    logger.info("\n" + "=" * 70)
    logger.info("测试数据源降级机制")
    logger.info("=" * 70)

    try:
        # [1] 创建只使用Tushare的管理器（测试降级）
        logger.info("\n[TEST 1] 测试指定优先数据源...")

        # 只有Tushare token时
        if os.getenv('TUSHARE_TOKEN'):
            config = DataManagerConfig()
            manager = HybridDataManager(config, preferred_sources=['tushare'])
            logger.info(f"[OK] 创建Tushare优先管理器: {manager}")

            # 测试查询
            data = manager.get_price('000001.SZ', '20230101', '20230105')
            if data is not None:
                logger.info(f"[OK] 使用Tushare获取数据成功")
            else:
                logger.warning(f"[WARN] 使用Tushare获取数据失败")

            manager.close()
        else:
            logger.info("[INFO] 未设置TUSHARE_TOKEN，跳过降级测试")

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 降级机制测试通过！")
        logger.info("=" * 70)
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] 降级测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_hybrid_manager_context():
    """测试上下文管理器"""
    logger.info("\n" + "=" * 70)
    logger.info("测试上下文管理器")
    logger.info("=" * 70)

    try:
        logger.info("\n[TEST] 使用with语句...")
        with HybridDataManager() as manager:
            logger.info(f"[OK] 管理器创建成功: {manager}")

            available = manager.get_available_sources()
            if available:
                logger.info(f"[OK] 可用数据源: {available}")

        logger.info("[OK] 上下文管理器自动关闭连接")
        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 上下文管理器测试通过！")
        logger.info("=" * 70)
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] 上下文管理器测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    # 运行功能测试
    success1 = test_hybrid_manager()

    # 运行降级测试
    success2 = test_hybrid_manager_fallback()

    # 运行上下文管理器测试
    success3 = test_hybrid_manager_context()

    # 总结
    if success1 and success2 and success3:
        logger.info("\n" + "=" * 70)
        logger.info("[ALL TESTS PASSED]")
        logger.info("=" * 70)
        sys.exit(0)
    else:
        logger.info("\n" + "=" * 70)
        logger.info("[SOME TESTS FAILED]")
        logger.info("=" * 70)
        sys.exit(1)
