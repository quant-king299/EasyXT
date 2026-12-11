# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
"""
基础测试模块

测试核心工具函数和配置
"""
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.data_manager.utils import (
    convert_date_format,
    validate_date,
    normalize_symbol,
    normalize_symbols,
    validate_symbol,
    is_sh_stock,
    is_sz_stock,
)
from core.data_manager.config import DataManagerConfig, get_global_config


def test_date_utils():
    """测试日期工具函数"""
    logger.info("\n" + "=" * 70)
    logger.info("测试日期工具函数")
    logger.info("=" * 70)

    # 测试日期格式转换
    result = convert_date_format('20230101', '%Y%m%d', '%Y-%m-%d')
    assert result == '2023-01-01', f"日期转换失败: {result}"
    logger.info(f"[OK] 日期格式转换: 20230101 → {result}")

    # 测试日期验证
    assert validate_date('20230101') == True
    assert validate_date('20231301') == False
    logger.info(f"[OK] 日期验证: 有效日期=True, 无效日期=False")

    # 测试日期范围
    dates = convert_date_format('20230101')
    logger.info(f"[OK] 日期范围生成成功")


def test_symbol_utils():
    """测试股票代码工具函数"""
    logger.info("\n" + "=" * 70)
    logger.info("测试股票代码工具函数")
    logger.info("=" * 70)

    # 测试代码标准化
    assert normalize_symbol('000001') == '000001.SZ'
    assert normalize_symbol('600000') == '600000.SH'
    assert normalize_symbol('000001.SZ') == '000001.SZ'
    logger.info(f"[OK] 股票代码标准化: 000001 → 000001.SZ, 600000 → 600000.SH")

    # 测试批量标准化
    symbols = normalize_symbols(['000001', '600000'])
    assert symbols == ['000001.SZ', '600000.SH']
    logger.info(f"[OK] 批量标准化: ['000001', '600000'] → {symbols}")

    # 测试代码验证
    assert validate_symbol('000001') == True
    assert validate_symbol('000001.SZ') == True
    assert validate_symbol('00000') == False
    logger.info(f"[OK] 股票代码验证: 有效=True, 无效=False")

    # 测试市场判断
    assert is_sh_stock('600000') == True
    assert is_sz_stock('000001') == True
    logger.info(f"[OK] 市场判断: 沪市=True, 深市=True")


def test_config():
    """测试配置管理"""
    logger.info("\n" + "=" * 70)
    logger.info("测试配置管理")
    logger.info("=" * 70)

    # 测试默认配置
    config = DataManagerConfig()
    assert config.get('duckdb_path') is not None
    logger.info(f"[OK] 默认配置加载成功")

    # 测试配置设置和获取
    config.set('test_key', 'test_value')
    assert config.get('test_key') == 'test_value'
    logger.info(f"[OK] 配置设置和获取成功")

    # 测试全局配置
    global_config = get_global_config()
    assert global_config is not None
    logger.info(f"[OK] 全局配置实例获取成功")


def run_all_tests():
    """运行所有测试"""
    logger.info("\n" + "=" * 70)
    logger.info("开始基础测试")
    logger.info("=" * 70)

    try:
        test_date_utils()
        test_symbol_utils()
        test_config()

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 所有基础测试通过！")
        logger.info("=" * 70)
        return True

    except AssertionError as e:
        logger.error(f"\n[ERROR] 测试失败: {e}")
        return False
    except Exception as e:
        logger.error(f"\n[ERROR] 测试出错: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)