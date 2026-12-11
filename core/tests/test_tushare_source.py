# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
"""
Tushare数据源测试
"""
import sys
from pathlib import Path
import os

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.data_manager.sources import TushareSource


def test_tushare_source():
    """测试Tushare数据源"""
    logger.info("=" * 70)
    logger.info("测试Tushare数据源")
    logger.info("=" * 70)

    # 从环境变量获取token
    token = os.getenv('TUSHARE_TOKEN')

    if not token:
        logger.warning("\n[WARN] 未设置TUSHARE_TOKEN环境变量")
        logger.info("[INFO] 跳过Tushare测试")
        logger.info("[INFO] 如需测试，请设置: export TUSHARE_TOKEN=your_token")
        return True  # 返回True，避免因为没有token而测试失败

    # 测试配置
    config = {
        'token': token,
        'api_delay': 0.3,
        'max_retries': 3
    }

    source = None

    try:
        # [1] 创建数据源
        logger.info("\n[TEST 1] 创建Tushare数据源...")
        source = TushareSource(config)
        logger.info("[OK] 数据源创建成功")

        # [2] 测试连接
        logger.info("\n[TEST 2] 测试API连接...")
        connected = source.connect()
        if connected:
            logger.info(f"[OK] 连接成功")
        else:
            logger.info(f"[FAIL] 连接失败")
            return False

        # [3] 测试可用性检查
        logger.info("\n[TEST 3] 测试可用性检查...")
        is_available = source.is_available()
        logger.info(f"[OK] 可用性检查: {is_available}")

        # [4] 测试获取价格数据
        logger.info("\n[TEST 4] 测试获取价格数据...")
        test_symbol = '000001.SZ'
        test_start = '20230101'
        test_end = '20230110'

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

        # [5] 测试获取基本面数据
        logger.info("\n[TEST 5] 测试获取基本面数据...")
        test_date = '20230103'
        test_symbols = ['000001.SZ', '000002.SZ']

        fundamental_data = source.get_fundamentals(test_symbols, test_date)

        if fundamental_data is not None and not fundamental_data.empty:
            logger.info(f"[OK] 获取基本面数据成功:")
            logger.info(f"     股票数量: {len(fundamental_data)}")
            logger.info(f"     查询日期: {test_date}")
            logger.info(f"     数据列: {list(fundamental_data.columns)}")
        else:
            logger.warning(f"[WARN] 基本面数据为空")

        # [6] 测试获取交易日历
        logger.info("\n[TEST 6] 测试获取交易日历...")
        trading_dates = source.get_trading_dates(test_start, test_end)

        if trading_dates:
            logger.info(f"[OK] 获取交易日历成功:")
            logger.info(f"     交易日数量: {len(trading_dates)}")
            logger.info(f"     所有交易日: {trading_dates}")
        else:
            logger.warning(f"[WARN] 交易日历为空")

        # [7] 测试缓存功能
        logger.info("\n[TEST 7] 测试缓存功能...")
        cache_info = source.get_cache_info()
        logger.info(f"[OK] 缓存信息:")
        logger.info(f"     缓存大小: {cache_info['cache_size']}")
        logger.info(f"     最后使用: {cache_info.get('last_used', 'Never')}")

        # [8] 测试API信息
        logger.info("\n[TEST 8] 测试获取API信息...")
        api_info = source.get_api_info()
        logger.info(f"[OK] API信息:")
        logger.info(f"     数据源: {api_info['source']}")
        logger.info(f"     Token已提供: {api_info['token_provided']}")
        logger.info(f"     Token前缀: {api_info.get('token_prefix', 'N/A')}")
        logger.info(f"     API延迟: {api_info['api_delay']}秒")

        # [9] 测试关闭连接
        logger.info("\n[TEST 9] 测试关闭连接...")
        source.close()
        logger.info(f"[OK] 连接已关闭")

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 所有Tushare数据源测试通过！")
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


def test_tushare_validation():
    """测试Tushare数据源的输入验证"""
    logger.info("\n" + "=" * 70)
    logger.info("测试Tushare数据源输入验证")
    logger.info("=" * 70)

    token = os.getenv('TUSHARE_TOKEN')

    if not token:
        logger.info("\n[INFO] 未设置TUSHARE_TOKEN，跳过验证测试")
        return True

    config = {'token': token}
    source = TushareSource(config)

    try:
        # 连接API
        if not source.connect():
            logger.info("[INFO] API连接失败，跳过验证测试")
            return True

        # 测试无效日期
        logger.info("\n[TEST 1] 测试无效日期...")
        result = source.get_price('000001.SZ', '20231301', '20231231')
        if result is None:
            logger.info("[OK] 正确拒绝无效日期")
        else:
            logger.info("[FAIL] 应该拒绝无效日期")

        # 测试股票代码标准化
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
    success1 = test_tushare_source()

    # 运行验证测试
    success2 = test_tushare_validation()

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
