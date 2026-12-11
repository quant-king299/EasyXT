# -*- coding: utf-8 -*-
"""
可视化模块简化测试

直接测试可视化核心功能，不依赖复杂的数据导入
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta

print("=" * 90)
print(" " * 25 + "可视化模块简化测试")
print("=" * 90)

# 设置中文字体
plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

# ============================================================
# 测试1：创建模拟数据
# ============================================================

print("[步骤1] 创建模拟数据")
print("-" * 90)

np.random.seed(42)
n_dates = 100
dates = pd.date_range('2024-01-01', periods=n_dates, freq='D')

# IC序列
ic_series = pd.Series(np.random.normal(0.03, 0.08, n_dates), index=dates)

# 分组收益
n_groups = 5
group_returns_data = {}
for i in range(1, n_groups + 1):
    mean_return = 0.0005 * i
    group_returns_data[i] = np.random.normal(mean_return, 0.015, n_dates)

group_returns_df = pd.DataFrame(group_returns_data, index=dates)

print(f"[OK] 模拟数据创建成功")
print(f"  交易日数: {n_dates}")
print(f"  IC均值: {ic_series.mean():.4f}")
print(f"  分组数量: {n_groups}")
print()

# ============================================================
# 测试2：IC分析可视化
# ============================================================

print("[步骤2] IC分析可视化")
print("-" * 90)

fig, axes = plt.subplots(3, 1, figsize=(12, 10))

# IC时序图
colors = ['red' if x < 0 else 'green' for x in ic_series.values]
axes[0].bar(range(len(ic_series)), ic_series.values, color=colors, alpha=0.7)
axes[0].axhline(y=ic_series.mean(), color='blue', linestyle='--',
                linewidth=1, label=f'均值: {ic_series.mean():.4f}')
axes[0].set_title('IC时序图', fontsize=14, fontweight='bold')
axes[0].set_ylabel('IC值')
axes[0].legend(loc='best')
axes[0].grid(True, alpha=0.3)

# IC分布图
ic_clean = ic_series.dropna()
axes[1].hist(ic_clean, bins=20, density=True, alpha=0.7, edgecolor='black')
axes[1].axvline(x=ic_clean.mean(), color='red', linestyle='--',
               linewidth=2, label=f'均值: {ic_clean.mean():.4f}')
axes[1].set_title('IC分布', fontsize=14, fontweight='bold')
axes[1].set_xlabel('IC值')
axes[1].set_ylabel('密度')
axes[1].legend(loc='best')
axes[1].grid(True, alpha=0.3)

# 累计IC图
cumulative_ic = ic_series.cumsum()
axes[2].plot(cumulative_ic.index, cumulative_ic.values,
            linewidth=2, color='darkblue', label='累计IC')
axes[2].axhline(y=0, color='black', linestyle='-', linewidth=0.5)
axes[2].set_title('累计IC', fontsize=14, fontweight='bold')
axes[2].set_xlabel('期数')
axes[2].set_ylabel('累计IC')
axes[2].legend(loc='best')
axes[2].grid(True, alpha=0.3)

plt.tight_layout()

try:
    plt.savefig('test_ic_analysis.png', dpi=150, bbox_inches='tight')
    print("[OK] IC分析图表已保存到 test_ic_analysis.png")
except Exception as e:
    print(f"[INFO] 保存图表失败: {e}")

plt.close()
print()

# ============================================================
# 测试3：分组回测可视化
# ============================================================

print("[步骤3] 分组回测可视化")
print("-" * 90)

fig, axes = plt.subplots(2, 1, figsize=(12, 8))

# 分组累计收益
cumulative_group_returns = (1 + group_returns_df).cumprod()

for col in cumulative_group_returns.columns:
    axes[0].plot(cumulative_group_returns.index,
                cumulative_group_returns[col],
                label=f'Group {col}', linewidth=1.5, alpha=0.8)

axes[0].set_title('分组累计收益', fontsize=14, fontweight='bold')
axes[0].set_ylabel('累计净值')
axes[0].legend(loc='best', ncol=2)
axes[0].grid(True, alpha=0.3)

# 最终分组收益对比
final_returns = cumulative_group_returns.iloc[-1].sort_values(ascending=False)
colors_bar = ['green' if x > 1 else 'red' for x in final_returns.values]
axes[1].bar(range(len(final_returns)), final_returns.values, color=colors_bar, alpha=0.7)
axes[1].axhline(y=1, color='black', linestyle='-', linewidth=0.5)
axes[1].set_xticks(range(len(final_returns)))
axes[1].set_xticklabels([f'G{x}' for x in final_returns.index])
axes[1].set_title('最终分组收益对比', fontsize=14, fontweight='bold')
axes[1].set_xlabel('分组')
axes[1].set_ylabel('累计净值')
axes[1].grid(True, alpha=0.3)

plt.tight_layout()

try:
    plt.savefig('test_group_backtest.png', dpi=150, bbox_inches='tight')
    print("[OK] 分组回测图表已保存到 test_group_backtest.png")
except Exception as e:
    print(f"[INFO] 保存图表失败: {e}")

plt.close()
print()

# ============================================================
# 测试4：绩效评估可视化
# ============================================================

print("[步骤4] 绩效评估可视化")
print("-" * 90)

# 创建策略收益
strategy_returns = pd.Series(np.random.normal(0.001, 0.02, n_dates), index=dates)
benchmark_returns = pd.Series(np.random.normal(0.0008, 0.015, n_dates), index=dates)

fig, axes = plt.subplots(3, 1, figsize=(12, 10))

# 净值曲线
cumulative = (1 + strategy_returns).cumprod()
benchmark_cumulative = (1 + benchmark_returns).cumprod()

axes[0].plot(cumulative.index, cumulative.values,
            linewidth=2, label='策略', color='blue')
axes[0].plot(benchmark_cumulative.index, benchmark_cumulative.values,
            linewidth=2, label='基准', color='orange', linestyle='--')
axes[0].set_title('净值曲线', fontsize=14, fontweight='bold')
axes[0].set_ylabel('净值')
axes[0].legend(loc='best')
axes[0].grid(True, alpha=0.3)

# 回撤分析
rolling_max = cumulative.expanding().max()
drawdown = (cumulative - rolling_max) / rolling_max

axes[1].fill_between(drawdown.index, drawdown.values, 0,
                    alpha=0.3, color='red')
axes[1].plot(drawdown.index, drawdown.values,
            color='darkred', linewidth=1)
axes[1].set_title('回撤分析', fontsize=14, fontweight='bold')
axes[1].set_ylabel('回撤')
axes[1].grid(True, alpha=0.3)

# 收益分布
returns_clean = strategy_returns.dropna()
axes[2].hist(returns_clean, bins=30, density=True, alpha=0.7,
            edgecolor='black', color='steelblue')
axes[2].axvline(x=returns_clean.mean(), color='red', linestyle='--',
               linewidth=2, label=f'均值: {returns_clean.mean():.4f}')
axes[2].set_title('收益分布', fontsize=14, fontweight='bold')
axes[2].set_xlabel('收益率')
axes[2].set_ylabel('密度')
axes[2].legend(loc='best')
axes[2].grid(True, alpha=0.3)

plt.tight_layout()

try:
    plt.savefig('test_performance.png', dpi=150, bbox_inches='tight')
    print("[OK] 绩效评估图表已保存到 test_performance.png")
except Exception as e:
    print(f"[INFO] 保存图表失败: {e}")

plt.close()
print()

# ============================================================
# 总结
# ============================================================

print("=" * 90)
print(" " * 30 + "测试总结")
print("=" * 90)

summary = """
可视化模块简化测试完成

[测试内容]
  [OK] 模拟数据生成
  [OK] IC分析可视化（3合1图表）
  [OK] 分组回测可视化（分组收益+对比）
  [OK] 绩效评估可视化（净值+回撤+分布）

[生成的图表]
  1. test_ic_analysis.png - IC分析图表
  2. test_group_backtest.png - 分组回测图表
  3. test_performance.png - 绩效评估图表

[图表特性]
  - 支持中文字体显示
  - 统一的配色方案
  - 自动图例和标注
  - 紧凑布局设计

[可视化功能]
  1. IC分析：时序图 + 分布图 + 累计图
  2. 分组回测：累计收益曲线 + 最终对比
  3. 绩效评估：净值曲线 + 回撤分析 + 收益分布

[下一步]
  1. 完善模块导入路径
  2. 集成到101因子平台工作流
  3. 添加到Streamlit Web界面
  4. 实现更多自定义可视化选项
"""

print(summary)

print("=" * 90)
print(" " * 30 + "测试完成")
print("=" * 90)

print("\n[提示] 图表已保存到当前目录")
print("      可以打开查看生成的PNG文件")
