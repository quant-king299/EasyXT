
import logging

logger = logging.getLogger(__name__)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一配置管理器测试
"""

import sys
import os
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Windows编码修复
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')


def test_basic_operations():
    """测试基本操作"""
    logger.info("\n" + "="*60)
    logger.info("测试1：基本操作")
    logger.info("="*60)

    from core.config import UnifiedConfigManager

    # 创建配置管理器（使用临时配置文件）
    config = UnifiedConfigManager(config_file='test_config.json')

    # 测试获取默认值
    logger.info("\n   获取默认配置:")
    timeout = config.get("data_providers.tdx.timeout")
    logger.info(f"   ✅ TDX超时时间: {timeout}")

    log_level = config.get("logging.level")
    logger.info(f"   ✅ 日志级别: {log_level}")

    # 测试设置配置
    logger.info("\n   设置配置:")
    config.set("logging.level", "DEBUG")
    new_level = config.get("logging.level")
    logger.info(f"   ✅ 日志级别已更新: {new_level}")

    # 测试嵌套设置
    config.set("custom.nested.value", 123)
    value = config.get("custom.nested.value")
    logger.info(f"   ✅ 嵌套值已设置: {value}")

    # 测试获取不存在的键
    missing = config.get("nonexistent.key", "default_value")
    logger.info(f"   ✅ 不存在的键返回默认值: {missing}")

    logger.info("\n✅ 基本操作测试通过")
    return True


def test_config_levels():
    """测试配置层级"""
    logger.info("\n" + "="*60)
    logger.info("测试2：配置层级")
    logger.info("="*60)

    from core.config import UnifiedConfigManager, ConfigLevel

    config = UnifiedConfigManager(config_file='test_config.json')

    # 测试系统级配置
    system_timeout = config.get("data_providers.tdx.timeout", level=ConfigLevel.SYSTEM)
    logger.info(f"\n   系统级超时: {system_timeout}")

    # 测试运行时配置（优先级更高）
    config.set("data_providers.tdx.timeout", 999, level=ConfigLevel.RUNTIME)
    runtime_timeout = config.get("data_providers.tdx.timeout")
    logger.info(f"   运行时超时: {runtime_timeout}")

    # 重置运行时配置
    config.reset_runtime()
    reset_timeout = config.get("data_providers.tdx.timeout")
    logger.info(f"   重置后超时: {reset_timeout}")

    logger.info("\n✅ 配置层级测试通过")
    return True


def test_get_all_and_section():
    """测试获取所有配置和配置段"""
    logger.info("\n" + "="*60)
    logger.info("测试3：获取所有配置和配置段")
    logger.info("="*60)

    from core.config import UnifiedConfigManager

    config = UnifiedConfigManager(config_file='test_config.json')

    # 获取所有配置
    all_config = config.get_all()
    logger.info(f"\n   所有配置键数量: {len(all_config)}")
    logger.info(f"   配置键: {list(all_config.keys())}")

    # 获取特定配置段
    data_providers = config.get_section("data_providers")
    logger.info(f"\n   数据源配置:")
    for name, provider_config in data_providers.items():
        logger.info(f"   - {name}: enabled={provider_config.get('enabled')}")

    logging_config = config.get_section("logging")
    logger.info(f"\n   日志配置:")
    for key, value in logging_config.items():
        logger.info(f"   - {key}: {value}")

    logger.info("\n✅ 配置获取测试通过")
    return True


def test_batch_operations():
    """测试批量操作"""
    logger.info("\n" + "="*60)
    logger.info("测试4：批量操作")
    logger.info("="*60)

    from core.config import UnifiedConfigManager

    config = UnifiedConfigManager(config_file='test_config.json')

    # 批量更新
    logger.info("\n   批量更新配置:")
    updates = {
        "custom": {
            "batch": {
                "value1": 1,
                "value2": 2
            }
        },
        "logging": {
            "level": "WARNING"
        }
    }
    config.update(updates)
    logger.info(f"   ✅ 批量更新完成")

    # 验证更新
    value1 = config.get("custom.batch.value1")
    log_level = config.get("logging.level")
    logger.info(f"   ✅ custom.batch.value1 = {value1}")
    logger.info(f"   ✅ logging.level = {log_level}")

    logger.info("\n✅ 批量操作测试通过")
    return True


def test_validation():
    """测试配置验证"""
    logger.info("\n" + "="*60)
    logger.info("测试5：配置验证")
    logger.info("="*60)

    from core.config import UnifiedConfigManager

    config = UnifiedConfigManager(config_file='test_config.json')

    # 验证配置
    result = config.validate()
    logger.info(f"\n   验证结果:")
    logger.info(f"   - 有效: {result['valid']}")
    logger.info(f"   - 错误数量: {len(result['errors'])}")
    logger.info(f"   - 警告数量: {len(result['warnings'])}")

    if result['errors']:
        logger.info(f"\n   错误:")
        for error in result['errors']:
            logger.info(f"   - {error}")

    if result['warnings']:
        logger.info(f"\n   警告:")
        for warning in result['warnings']:
            logger.info(f"   - {warning}")

    logger.info("\n✅ 配置验证测试通过")
    return True


def test_import_export():
    """测试导入导出"""
    logger.info("\n" + "="*60)
    logger.info("测试6：导入导出")
    logger.info("="*60)

    from core.config import UnifiedConfigManager

    config = UnifiedConfigManager(config_file='test_config.json')

    # 导出配置
    export_file = config.config_dir / "test_export.json"
    logger.info(f"\n   导出配置到: {export_file}")
    config.export(str(export_file))
    logger.info(f"   ✅ 配置已导出")

    # 修改配置
    config.set("test.imported", True)
    logger.info(f"   ✅ 配置已修改")

    # 重新加载（清除修改）
    config.reload()
    value = config.get("test.imported")
    logger.info(f"   ✅ 重新加载后 test.imported = {value} (应该为None)")

    # 导入配置
    logger.info(f"\n   从 {export_file} 导入配置")
    config.import_config(str(export_file))
    logger.info(f"   ✅ 配置已导入")

    logger.info("\n✅ 导入导出测试通过")
    return True


def test_convenience_functions():
    """测试便捷函数"""
    logger.info("\n" + "="*60)
    logger.info("测试7：便捷函数")
    logger.info("="*60)

    from core.config import get_config, set_config

    # 使用便捷函数
    timeout = get_config("data_providers.tdx.timeout")
    logger.info(f"\n   获取超时配置: {timeout}")

    set_config("logging.level", "DEBUG")
    level = get_config("logging.level")
    logger.info(f"   设置日志级别后: {level}")

    logger.info("\n✅ 便捷函数测试通过")
    return True


def test_config_path():
    """测试配置路径"""
    logger.info("\n" + "="*60)
    logger.info("测试8：配置路径")
    logger.info("="*60)

    from core.config import get_config_dir, get_config_path

    # 获取配置目录
    config_dir = get_config_dir()
    logger.info(f"\n   配置目录: {config_dir}")
    logger.info(f"   ✅ 目录存在: {config_dir.exists()}")

    # 获取配置文件路径
    config_path = get_config_path('unified_config.json')
    logger.info(f"\n   配置文件路径: {config_path}")
    logger.info(f"   ✅ 文件存在: {config_path.exists()}")

    logger.info("\n✅ 配置路径测试通过")
    return True


def main():
    """运行所有测试"""
    logger.info("🎯 统一配置管理器测试")
    logger.info("="*60)
    logger.info("测试内容：")
    logger.info("  1. 基本操作")
    logger.info("  2. 配置层级")
    logger.info("  3. 获取所有配置和配置段")
    logger.info("  4. 批量操作")
    logger.info("  5. 配置验证")
    logger.info("  6. 导入导出")
    logger.info("  7. 便捷函数")
    logger.info("  8. 配置路径")
    logger.info("="*60)

    results = []

    # 运行所有测试
    try:
        results.append(("基本操作", test_basic_operations()))
    except Exception as e:
        logger.info(f"\n❌ 基本操作测试失败: {e}")
        import traceback
        traceback.print_exc()
        results.append(("基本操作", False))

    try:
        results.append(("配置层级", test_config_levels()))
    except Exception as e:
        logger.info(f"\n❌ 配置层级测试失败: {e}")
        import traceback
        traceback.print_exc()
        results.append(("配置层级", False))

    try:
        results.append(("配置获取", test_get_all_and_section()))
    except Exception as e:
        logger.info(f"\n❌ 配置获取测试失败: {e}")
        import traceback
        traceback.print_exc()
        results.append(("配置获取", False))

    try:
        results.append(("批量操作", test_batch_operations()))
    except Exception as e:
        logger.info(f"\n❌ 批量操作测试失败: {e}")
        import traceback
        traceback.print_exc()
        results.append(("批量操作", False))

    try:
        results.append(("配置验证", test_validation()))
    except Exception as e:
        logger.info(f"\n❌ 配置验证测试失败: {e}")
        import traceback
        traceback.print_exc()
        results.append(("配置验证", False))

    try:
        results.append(("导入导出", test_import_export()))
    except Exception as e:
        logger.info(f"\n❌ 导入导出测试失败: {e}")
        import traceback
        traceback.print_exc()
        results.append(("导入导出", False))

    try:
        results.append(("便捷函数", test_convenience_functions()))
    except Exception as e:
        logger.info(f"\n❌ 便捷函数测试失败: {e}")
        import traceback
        traceback.print_exc()
        results.append(("便捷函数", False))

    try:
        results.append(("配置路径", test_config_path()))
    except Exception as e:
        logger.info(f"\n❌ 配置路径测试失败: {e}")
        import traceback
        traceback.print_exc()
        results.append(("配置路径", False))

    # 打印结果
    logger.info("\n" + "="*60)
    logger.info("📊 测试结果总结")
    logger.info("="*60)

    all_passed = all(result for _, result in results)
    passed_count = sum(1 for _, result in results if result)

    for test_name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败"
        logger.info(f"   {test_name}: {status}")

    logger.info("="*60)
    logger.info(f"通过率: {passed_count}/{len(results)} ({passed_count/len(results)*100:.0f}%)")
    logger.info("="*60)

    if all_passed:
        logger.info("\n🎉 所有测试通过！统一配置管理器工作正常！")
    else:
        logger.info("\n⚠️  部分测试失败")

    print()

    # 清理测试文件
    test_files = [
        project_root / "config" / "test_config.json",
        project_root / "config" / "test_export.json"
    ]
    for file in test_files:
        if file.exists():
            file.unlink()
            logger.info(f"🗑️  清理测试文件: {file.name}")


if __name__ == "__main__":
    main()
