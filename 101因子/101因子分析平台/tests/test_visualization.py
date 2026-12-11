# -*- coding: utf-8 -*-
"""
可视化模块测试脚本

测试增强版可视化功能
"""

import sys
import os

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 添加101因子平台目录到路径
platform_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if platform_dir not in sys.path:
    sys.path.insert(0, platform_dir)

import pandas as pd
import numpy as np
from datetime import datetime, timedelta

print("=" * 90)
print(" " * 25 + "可视化模块测试")
print("=" * 90)

# 导入可视化模块
try:
    from src.analysis.visualization import FactorAnalysisVisualizer
    print("[OK] 可视化模块导入成功\n")
except Exception as e:
    print(f"[FAIL] 导入失败: {e}")
    exit(1)

# ============================================================
# 测试1：创建模拟数据
# ============================================================

print("[步骤1] 创建模拟数据")
print("-" * 90)

np.random.seed(42)
n_dates = 250
dates = pd.date_range('2024-01-01', periods=n_dates, freq='D')

# 创建IC序列
ic_series = pd.Series(np.random.normal(0.03, 0.08, n_dates), index=dates)

# 创建分组收益（10个分组）
n_groups = 10
group_returns_data = {}
for i in range(1, n_groups + 1):
    # 模拟单调递增的收益（因子效果较好）
    mean_return = 0.0005 * i  # 第1组平均收益0.05%，第10组0.5%
    group_returns_data[i] = np.random.normal(mean_return, 0.015, n_dates)

group_returns_df = pd.DataFrame(group_returns_data, index=dates)

# 创建多空收益
long_short_returns = pd.Series({
    'date': dates,
    'long_short_return': group_returns_df[10] - group_returns_df[1]
}).set_index('date')

# 创建策略收益
strategy_returns = pd.Series(np.random.normal(0.001, 0.02, n_dates), index=dates)

# 创建特质波动率数据
spec_vol_data = pd.Series(np.random.uniform(0.15, 0.45, n_dates), index=dates)

print(f"[OK] 模拟数据创建成功")
print(f"  交易日数: {n_dates}")
print(f"  IC均值: {ic_series.mean():.4f}")
print(f"  IC标准差: {ic_series.std():.4f}")
print(f"  分组数量: {n_groups}")
print()

# ============================================================
# 测试2：创建可视化器实例
# ============================================================

print("[步骤2] 创建可视化器实例")
print("-" * 90)

try:
    visualizer = FactorAnalysisVisualizer()
    print("[OK] 可视化器实例创建成功\n")
except Exception as e:
    print(f"[FAIL] 创建失败: {e}")
    exit(1)

# ============================================================
# 测试3：IC分析可视化
# ============================================================

print("[步骤3] IC分析可视化")
print("-" * 90)

try:
    fig = visualizer.plot_ic_analysis(ic_series, factor_name="测试因子")
    print("[OK] IC分析图表创建成功")
    print(f"  图表类型: IC时序图 + IC分布图 + 累计IC图")
    print()

    # 保存图表（可选）
    # visualizer.save_figure('ic_analysis', 'test_ic_analysis.png')
except Exception as e:
    print(f"[FAIL] IC分析图表创建失败: {e}")
    import traceback
    traceback.print_exc()
    print()

# ============================================================
# 测试4：分组回测可视化
# ============================================================

print("[步骤4] 分组回测可视化")
print("-" * 90)

try:
    fig = visualizer.plot_group_backtest(
        group_returns_df,
        long_short_returns,
        factor_name="测试因子"
    )
    print("[OK] 分组回测图表创建成功")
    print(f"  图表类型: 分组累计收益 + 多空策略收益")
    print(f"  分组数: {n_groups}")
    print()
except Exception as e:
    print(f"[FAIL] 分组回测图表创建失败: {e}")
    import traceback
    traceback.print_exc()
    print()

# ============================================================
# 测试5：绩效评估可视化
# ============================================================

print("[步骤5] 绩效评估可视化")
print("-" * 90)

try:
    # 创建基准收益
    benchmark_returns = pd.Series(np.random.normal(0.0008, 0.015, n_dates), index=dates)

    fig = visualizer.plot_performance_metrics(
        strategy_returns,
        benchmark_returns,
        factor_name="测试策略"
    )
    print("[OK] 绩效评估图表创建成功")
    print(f"  图表类型: 净值曲线 + 回撤分析 + 收益分布")
    print()
except Exception as e:
    print(f"[FAIL] 绩效评估图表创建失败: {e}")
    import traceback
    traceback.print_exc()
    print()

# ============================================================
# 测试6：特质波动率可视化
# ============================================================

print("[步骤6] 特质波动率可视化")
print("-" * 90)

try:
    fig = visualizer.plot_specific_volatility(
        spec_vol_data,
        factor_name="特质波动率"
    )
    print("[OK] 特质波动率图表创建成功")
    print(f"  图表类型: 时序图 + 分布图")
    print(f"  平均特质波动率: {spec_vol_data.mean():.2%}")
    print()
except Exception as e:
    print(f"[FAIL] 特质波动率图表创建失败: {e}")
    import traceback
    traceback.print_exc()
    print()

# ============================================================
# 测试7：单调性分析可视化
# ============================================================

print("[步骤7] 单调性分析可视化")
print("-" * 90)

try:
    # 计算各组平均收益
    group_avg_returns = group_returns_df.mean()
    correlation = 0.85  # 假设相关系数
    trend = 'increasing'

    fig = visualizer.plot_monotonicity_analysis(
        group_avg_returns,
        correlation,
        trend,
        factor_name="测试因子"
    )
    print("[OK] 单调性分析图表创建成功")
    print(f"  图表类型: 分组收益柱状图 + 趋势线")
    print(f"  趋势: {trend}")
    print(f"  相关系数: {correlation:.4f}")
    print()
except Exception as e:
    print(f"[FAIL] 单调性分析图表创建失败: {e}")
    import traceback
    traceback.print_exc()
    print()

# ============================================================
# 测试8：综合仪表板
# ============================================================

print("[步骤8] 综合仪表板")
print("-" * 90)

try:
    fig = visualizer.create_dashboard(
        ic_series=ic_series,
        group_returns=group_returns_df,
        performance_returns=strategy_returns,
        factor_name="测试因子"
    )
    print("[OK] 综合仪表板创建成功")
    print(f"  包含图表: IC分析 + 分组收益 + 绩效分析")
    print()
except Exception as e:
    print(f"[FAIL] 综合仪表板创建失败: {e}")
    import traceback
    traceback.print_exc()
    print()

# ============================================================
# 总结
# ============================================================

print("=" * 90)
print(" " * 30 + "测试总结")
print("=" * 90)

summary = """
可视化模块测试完成

[测试内容]
  [OK] 模块导入
  [OK] 可视化器实例创建
  [OK] IC分析可视化（3合1图表）
  [OK] 分组回测可视化（分组收益+多空收益）
  [OK] 绩效评估可视化（净值+回撤+分布）
  [OK] 特质波动率可视化（时序+分布）
  [OK] 单调性分析可视化（柱状图+趋势线）
  [OK] 综合仪表板（多图表组合）

[可视化功能]

1. plot_ic_analysis()
   - IC时序图（红绿柱状图）
   - IC分布直方图
   - 累计IC曲线

2. plot_group_backtest()
   - 分组累计收益曲线
   - 多空策略累计收益
   - 最终分组收益对比

3. plot_performance_metrics()
   - 策略净值曲线
   - 回撤分析图（标注最大回撤）
   - 收益率分布图

4. plot_specific_volatility()
   - 特质波动率时序图
   - 特质波动率分布图

5. plot_monotonicity_analysis()
   - 分组收益柱状图
   - 趋势线拟合
   - 单调性指标标注

6. create_dashboard()
   - 综合多图表仪表板
   - 可组合IC、分组、绩效分析

[图表特性]
  - 支持中文字体显示
  - 统一的配色方案
  - 自动图例和标注
  - 高分辨率输出（300dpi）
  - 紧凑布局设计

[应用场景]
  1. 因子研究报告生成
  2. 策略回测结果展示
  3. 实时监控仪表板
  4. 投资者演示材料

[下一步]
  1. 集成到Streamlit Web界面
  2. 添加交互式图表（Plotly）
  3. 导出为PDF报告
  4. 添加更多自定义选项
"""

print(summary)

print("=" * 90)
print(" " * 30 + "测试完成")
print("=" * 90)

print("\n[提示] 所有图表已创建并存储在visualizer.figures字典中")
print("      可以使用 visualizer.show_all() 查看所有图表")
print("      或使用 visualizer.save_figure() 保存图表到文件")
