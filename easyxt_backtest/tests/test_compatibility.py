# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
"""
测试easyxt_backtest的向后兼容性
"""
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# 添加easyxt_backtest到路径
sys.path.insert(0, str(Path(__file__).parent.parent))


def test_backward_compatibility():
    """测试向后兼容性"""
    logger.info("=" * 70)
    logger.info("测试 easyxt_backtest 向后兼容性")
    logger.info("=" * 70)

    try:
        # 导入旧的DataManager
        logger.info("\n[TEST 1] 导入旧的DataManager...")
        # 直接从data_manager模块导入
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "data_manager",
            str(Path(__file__).parent.parent / "data_manager.py")
        )
        dm_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dm_module)

        DataManager = dm_module.DataManager
        convert_date_format = dm_module.convert_date_format

        logger.info("[OK] 导入成功")

        # 创建DataManager实例
        logger.info("\n[TEST 2] 创建DataManager实例...")
        dm = DataManager()
        logger.info("[OK] DataManager创建成功")

        # 测试get_price方法
        logger.info("\n[TEST 3] 测试get_price方法...")
        price_data = dm.get_price('000001.SZ', '20230101', '20230110')

        if price_data is not None and not price_data.empty:
            logger.info(f"[OK] get_price调用成功:")
            logger.info(f"     数据行数: {len(price_data)}")
            logger.info(f"     列名: {list(price_data.columns)}")
            logger.info(f"     索引: {price_data.index.names}")
        else:
            logger.warning(f"[WARN] get_price返回空数据")

        # 测试get_fundamentals方法
        logger.info("\n[TEST 4] 测试get_fundamentals方法...")
        fundamental_data = dm.get_fundamentals(['000001.SZ'], '20230103')

        if fundamental_data is not None and not fundamental_data.empty:
            logger.info(f"[OK] get_fundamentals调用成功:")
            logger.info(f"     数据行数: {len(fundamental_data)}")
        else:
            logger.warning(f"[WARN] get_fundamentals返回空数据")

        # 测试get_trading_dates方法
        logger.info("\n[TEST 5] 测试get_trading_dates方法...")
        trading_dates = dm.get_trading_dates('20230101', '20230110')

        if trading_dates:
            logger.info(f"[OK] get_trading_dates调用成功:")
            logger.info(f"     交易日数量: {len(trading_dates)}")
            logger.info(f"     前5个: {trading_dates[:5]}")
        else:
            logger.warning(f"[WARN] get_trading_dates返回空列表")

        # 测试get_nearest_price方法
        logger.info("\n[TEST 6] 测试get_nearest_price方法...")
        price = dm.get_nearest_price('000001.SZ', '20230103')

        if price is not None:
            logger.info(f"[OK] get_nearest_price调用成功:")
            logger.info(f"     价格: {price}")
        else:
            logger.warning(f"[WARN] get_nearest_price返回None")

        # 测试convert_date_format函数
        logger.info("\n[TEST 7] 测试convert_date_format函数...")
        converted = convert_date_format('20230101', '%Y%m%d', '%Y-%m-%d')
        logger.info(f"[OK] convert_date_format调用成功:")
        logger.info(f"     20230101 -> {converted}")

        # 测试close方法
        logger.info("\n[TEST 8] 测试close方法...")
        dm.close()
        logger.info("[OK] close调用成功")

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 所有向后兼容性测试通过！")
        logger.info("=" * 70)
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_existing_code():
    """测试现有代码是否仍然可以工作"""
    logger.info("\n" + "=" * 70)
    logger.info("测试现有代码兼容性")
    logger.info("=" * 70)

    try:
        # 使用旧的导入方式
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "data_manager",
            str(Path(__file__).parent.parent / "data_manager.py")
        )
        dm_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dm_module)

        DataManager = dm_module.DataManager

        # 创建实例
        dm = DataManager()

        # 使用旧的方式调用方法
        logger.info("\n[TEST] 使用旧的API风格...")

        # 单个股票代码
        price1 = dm.get_price('000001.SZ', '20230101', '20230105')
        logger.info(f"[OK] 单个股票: {len(price1) if not price1.empty else 0}条记录")

        # 多个股票代码
        codes = ['000001.SZ', '000002.SZ']
        price2 = dm.get_price(codes, '20230101', '20230105')
        logger.info(f"[OK] 多个股票: {len(price2) if not price2.empty else 0}条记录")

        # 获取基本面数据
        fundamental = dm.get_fundamentals(codes, '20230103')
        logger.info(f"[OK] 基本面: {len(fundamental) if not fundamental.empty else 0}条记录")

        dm.close()

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 现有代码兼容性测试通过！")
        logger.info("=" * 70)
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] 现有代码测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    # 运行向后兼容性测试
    success1 = test_backward_compatibility()

    # 运行现有代码测试
    success2 = test_existing_code()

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
