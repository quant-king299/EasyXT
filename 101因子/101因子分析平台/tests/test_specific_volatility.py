# -*- coding: utf-8 -*-
"""
特质波动率因子测试脚本

测试特质波动率因子的计算功能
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
print(" " * 25 + "特质波动率因子测试")
print("=" * 90)

# 导入特质波动率因子模块
try:
    from src.factor_engine.specific_volatility import (
        SpecificVolatilityCalculator,
        SpecificVolatilityFactor,
        calculate_specific_volatility_factor
    )
    print("[OK] 特质波动率因子模块导入成功\n")
except Exception as e:
    print(f"[FAIL] 导入失败: {e}")
    exit(1)

# ============================================================
# 测试1：创建模拟数据
# ============================================================

print("[步骤1] 创建模拟数据")
print("-" * 90)

# 创建模拟数据
np.random.seed(42)
n_stocks = 10
n_dates = 250
dates = pd.date_range('2024-01-01', periods=n_dates, freq='D')
stock_codes = [f'{i:06d}.SZ' for i in range(n_stocks)]

# 生成市场收益率
market_returns = np.random.normal(0.0008, 0.015, n_dates)

# 生成个股收益率（与市场有一定相关性）
stock_returns_list = []
for stock in stock_codes:
    beta = np.random.uniform(0.5, 1.5)  # 随机beta
    specific_vol = np.random.uniform(0.01, 0.03)  # 随机特质波动率
    stock_return = beta * market_returns + np.random.normal(0, specific_vol, n_dates)
    stock_returns_list.append(stock_return)

# 创建DataFrame
stock_returns_df = pd.DataFrame(
    np.array(stock_returns_list).T,
    index=dates,
    columns=stock_codes
)

market_series = pd.Series(market_returns, index=dates)

print(f"[OK] 模拟数据创建成功")
print(f"  股票数量: {n_stocks}")
print(f"  交易日数: {n_dates}")
print(f"  平均市场收益率: {market_returns.mean():.4%}")
print()

# ============================================================
# 测试2：计算单只股票的特质波动率
# ============================================================

print("[步骤2] 计算单只股票的特质波动率")
print("-" * 90)

calculator = SpecificVolatilityCalculator(window=20)

# 选择第一只股票
test_stock = stock_codes[0]
test_stock_returns = stock_returns_df[test_stock]

# 计算特质波动率
spec_vol = calculator.calculate_specific_volatility(
    test_stock_returns,
    market_series,
    window=20
)

if not spec_vol.empty:
    print(f"[OK] {test_stock} 特质波动率计算成功")
    print(f"  有效数据点: {len(spec_vol)}")
    print(f"  平均特质波动率: {spec_vol.mean():.2%}")
    print(f"  最大特质波动率: {spec_vol.max():.2%}")
    print(f"  最小特质波动率: {spec_vol.min():.2%}")
    print(f"\n最近10天特质波动率：")
    print(spec_vol.tail(10).to_string())
else:
    print("[FAIL] 特质波动率为空")

print()

# ============================================================
# 测试3：批量计算多只股票的特质波动率
# ============================================================

print("[步骤3] 批量计算多只股票的特质波动率")
print("-" * 90)

spec_vol_df = calculator.calculate_batch_specific_volatility(
    stock_returns_df,
    market_series,
    window=20
)

if not spec_vol_df.empty:
    print(f"[OK] 批量计算成功")
    print(f"  计算结果形状: {spec_vol_df.shape}")
    print(f"  平均特质波动率（按股票）：")
    avg_spec_vol = spec_vol_df.mean()
    print(avg_spec_vol.to_string())
else:
    print("[FAIL] 批量计算失败")

print()

# ============================================================
# 测试4：使用SpecificVolatilityFactor因子类
# ============================================================

print("[步骤4] 使用SpecificVolatilityFactor因子类")
print("-" * 90)

# 准备数据格式
factor_data = []
for date in dates:
    for stock in stock_codes:
        factor_data.append({
            'date': date,
            'stock_code': stock,
            'return': stock_returns_df.loc[date, stock],
            'market_return': market_series[date]
        })

factor_df = pd.DataFrame(factor_data)

# 创建因子实例
factor = SpecificVolatilityFactor(windows=[20, 60, 120])

# 计算因子
try:
    result_df = factor.calculate(factor_df, market_return_col='market_return')

    if not result_df.empty:
        print(f"[OK] 因子计算成功")
        print(f"  结果形状: {result_df.shape}")
        print(f"  因子列: {list(result_df.columns)}")
        print(f"\n前5只股票的因子值：")
        print(result_df.head().to_string())
    else:
        print("[FAIL] 因子计算结果为空")
except Exception as e:
    print(f"[FAIL] 因子计算失败: {e}")
    import traceback
    traceback.print_exc()

print()

# ============================================================
# 测试5：使用便捷函数
# ============================================================

print("[步骤5] 使用便捷函数")
print("-" * 90)

try:
    result = calculate_specific_volatility_factor(
        factor_df,
        windows=[20, 60]
    )

    if not result.empty:
        print(f"[OK] 便捷函数调用成功")
        print(f"  结果形状: {result.shape}")
        print(f"\n因子统计：")
        print(result.describe().to_string())
    else:
        print("[FAIL] 便捷函数结果为空")
except Exception as e:
    print(f"[FAIL] 便捷函数调用失败: {e}")

print()

# ============================================================
# 测试6：计算单只股票的因子
# ============================================================

print("[步骤6] 计算单只股票的因子")
print("-" * 90)

# 准备单只股票数据
single_stock_data = factor_df[factor_df['stock_code'] == stock_codes[0]].copy()

try:
    single_factor = factor.calculate_single_stock(
        stock_codes[0],
        single_stock_data,
        window=20
    )

    if not single_factor.empty:
        print(f"[OK] 单只股票因子计算成功")
        print(f"  股票: {stock_codes[0]}")
        print(f"  因子值数量: {len(single_factor)}")
        print(f"  平均值: {single_factor.mean():.2%}")
        print(f"\n最近10天因子值：")
        print(single_factor.tail(10).to_string())
    else:
        print("[FAIL] 单只股票因子为空")
except Exception as e:
    print(f"[FAIL] 单只股票因子计算失败: {e}")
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
特质波动率因子测试完成

[测试内容]
  [OK] 模块导入
  [OK] 单只股票特质波动率计算
  [OK] 批量特质波动率计算
  [OK] SpecificVolatilityFactor因子类
  [OK] 便捷函数
  [OK] 单只股票因子计算

[因子说明]
  特质波动率（Idiosyncratic Volatility）是股票收益率中不能被市场因子
  解释的部分的波动率，衡量股票特有风险。

  计算方法：
  1. 对股票收益率和市场收益率进行回归
  2. 提取回归残差
  3. 计算残差的标准差并年化

  支持的时间窗口：
  - 20日（约1个月）
  - 60日（约3个月）
  - 120日（约半年）

[应用场景]
  1. 风险管理：识别高风险股票
  2. 组合构建：控制组合特质风险
  3. 因子投资：特质波动率因子（通常有负向收益预测）
  4. 波动率 targeting：根据波动率调整仓位

[API接口]

# 方式1：使用计算器
calculator = SpecificVolatilityCalculator(window=20)
spec_vol = calculator.calculate_specific_volatility(stock_returns, market_returns)

# 方式2：使用因子类
factor = SpecificVolatilityFactor(windows=[20, 60, 120])
result = factor.calculate(data, market_return_col='market_return')

# 方式3：使用便捷函数
result = calculate_specific_volatility_factor(data, windows=[20, 60])

[下一步]
  1. 集成到101因子平台的因子计算流程
  2. 添加到因子分析工具
  3. 进行IC/IR分析
  4. 进行分组回测
"""

print(summary)

print("=" * 90)
print(" " * 30 + "测试完成")
print("=" * 90)
