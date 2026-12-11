# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
#!/usr/bin/env python3
"""
路径管理器测试脚本
验证统一路径管理功能是否正常
"""
import sys
import os
from pathlib import Path

# Windows控制台UTF-8编码
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')


def test_path_manager():
    """测试路径管理器功能"""
    logger.info("=" * 60)
    logger.info("[测试] 统一路径管理器")
    logger.info("=" * 60)

    # 添加当前目录到Python路径（用于测试）
    import os
    current_dir = os.path.dirname(os.path.abspath(__file__))
    if current_dir not in sys.path:
        sys.path.insert(0, current_dir)

    # 测试1: 导入路径管理器
    logger.info("\n[测试1] 导入路径管理器")
    try:
        from path_manager import (
            init_paths,
            get_project_root,
            get_path,
            get_easyxt_path,
            get_core_path,
            get_strategies_path,
            get_config_path,
            get_xueqiu_config_path,
        )
        logger.info("[OK] 导入成功")
    except ImportError as e:
        logger.info(f"[FAIL] 导入失败: {e}")
        return False

    # 测试2: 初始化路径
    logger.info("\n[测试2] 初始化路径")
    try:
        manager = init_paths()
        logger.info(f"[OK] 初始化成功")
        logger.info(f"      项目根目录: {manager.project_root}")
    except Exception as e:
        logger.info(f"[FAIL] 初始化失败: {e}")
        return False

    # 测试3: 验证sys.path
    logger.info("\n[测试3] 验证sys.path")
    expected_paths = [
        "miniqmt扩展",  # 项目根目录
        "easy_xt",      # EasyXT模块
        "core",         # 核心模块
        "strategies",   # 策略模块
    ]

    for expected in expected_paths:
        found = any(expected in p for p in sys.path)
        status = "[OK]" if found else "[FAIL]"
        logger.info(f"   {status} {expected}: {'已添加' if found else '未添加'}")

    # 测试4: 路径获取功能
    logger.info("\n[测试4] 路径获取功能")
    tests = [
        ("项目根目录", get_project_root()),
        ("easy_xt路径", get_easyxt_path()),
        ("core路径", get_core_path()),
        ("strategies路径", get_strategies_path()),
        ("配置文件路径", get_config_path()),
        ("雪球配置路径", get_xueqiu_config_path()),
        ("组合路径测试", get_path("strategies", "xueqiu_follow")),
    ]

    for name, path in tests:
        exists = path.exists() if isinstance(path, Path) else False
        status = "[OK]" if exists else "[WARN]"
        logger.info(f"   {status} {name}: {path}")
        if not exists and isinstance(path, Path):
            logger.info(f"      (路径不存在)")

    # 测试5: 模块导入测试
    logger.info("\n[测试5] 模块导入测试")
    test_imports = [
        "easy_xt.config",
        "core.data_manager",
    ]

    for module in test_imports:
        try:
            __import__(module)
            logger.info(f"   [OK] {module}: 导入成功")
        except ImportError as e:
            logger.info(f"   [FAIL] {module}: 导入失败 - {e}")

    # 测试6: 幂等性测试
    logger.info("\n[测试6] 幂等性测试（多次初始化）")
    initial_length = len(sys.path)
    init_paths()  # 第二次调用
    init_paths()  # 第三次调用
    final_length = len(sys.path)

    if initial_length == final_length:
        logger.info(f"   [OK] 幂等性正常: sys.path长度保持不变 ({initial_length})")
    else:
        logger.warning(f"   [WARN] sys.path长度变化 {initial_length} -> {final_length}")

    logger.info("\n" + "=" * 60)
    logger.info("[SUCCESS] 测试完成")
    logger.info("=" * 60)
    return True


if __name__ == "__main__":
    success = test_path_manager()
    sys.exit(0 if success else 1)
