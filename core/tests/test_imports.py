# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
"""
测试所有模块导入是否正常
"""
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

def test_imports():
    """测试所有模块导入"""
    logger.info("=" * 70)
    logger.info("测试模块导入")
    logger.info("=" * 70)

    try:
        logger.info("\n[1/6] 导入 core...")
        import core
        logger.info("[OK] core导入成功")

        logger.info("\n[2/6] 导入 core.data_manager...")
        from core import data_manager
        logger.info("[OK] core.data_manager导入成功")

        logger.info("\n[3/6] 导入 BaseDataSource...")
        from core.data_manager import BaseDataSource
        logger.info("[OK] BaseDataSource导入成功")

        logger.info("\n[4/6] 导入配置管理...")
        from core.data_manager import DataManagerConfig, get_global_config
        logger.info("[OK] 配置管理导入成功")

        logger.info("\n[5/6] 导入工具函数...")
        from core.data_manager import (
            convert_date_format,
            normalize_symbol,
            validate_symbol,
        )
        logger.info("[OK] 工具函数导入成功")

        logger.info("\n[6/6] 测试基本功能...")
        config = get_global_config()
        result = normalize_symbol('000001')
        logger.info(f"[OK] 功能测试通过: {result}")

        logger.info("\n" + "=" * 70)
        logger.info("[SUCCESS] 所有模块导入测试通过！")
        logger.info("=" * 70)
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] 导入失败: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_imports()
    sys.exit(0 if success else 1)
