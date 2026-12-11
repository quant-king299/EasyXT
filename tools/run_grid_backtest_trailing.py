# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
#!/usr/bin/env python3
"""
511380.SH 网格策略回测 - 带动态调整功能
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta
import pandas as pd
import numpy as np

project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

try:
    import backtrader as bt
    import backtrader.analyzers as btanalyzers
    BACKTRADER_AVAILABLE = True
except ImportError:
    logger.error("[ERROR] Backtrader未安装")
    BACKTRADER_AVAILABLE = False

from xtquant import xtdata


class GridStrategy(bt.Strategy):
    """网格交易策略 - 支持动态调整"""

    params = (
        ('grid_count', 15),
        ('price_range', 0.02),
        ('position_size', 1000),
        ('base_price', None),
        ('enable_trailing', True),  # 启用动态调整
        ('trailing_period', 5),      # 每5天调整一次
    )

    def __init__(self):
        super().__init__()
        self.order = None
        self.grid_lines = []
        self.current_grid_index = -1
        self.trade_log = []

        # 动态调整相关
        self.last_adjust_date = None
        self.price_high = None
        self.price_low = None

    def next(self):
        if len(self.data) == 1:
            self._init_grid()
            return

        current_price = self.data.close[0]
        current_date = self.data.datetime.date(0)

        # 动态调整基准价
        if self.params.enable_trailing:
            if self.last_adjust_date is None:
                self.last_adjust_date = current_date
                self.price_high = current_price
                self.price_low = current_price
            else:
                days_since_adjust = (current_date - self.last_adjust_date).days
                if days_since_adjust >= self.params.trailing_period:
                    self._adjust_base_price(current_price)
                    self.last_adjust_date = current_date

            # 更新高低点
            self.price_high = max(self.price_high, current_price)
            self.price_low = min(self.price_low, current_price)

        # 检查网格触发
        self._check_grid_triggers(current_price, current_date)

    def _init_grid(self):
        if self.params.base_price is None:
            self.base_price = self.data.close[0]
        else:
            self.base_price = self.params.base_price

        price_range = self.base_price * self.params.price_range
        grid_spacing = price_range / self.params.grid_count

        self.grid_lines = []
        for i in range(self.params.grid_count + 1):
            grid_price = self.base_price - (price_range / 2) + (i * grid_spacing)
            self.grid_lines.append(grid_price)

        logger.info(f"\n[网格初始化] 基准价: {self.base_price:.3f}, 网格数: {self.params.grid_count}, 区间: {self.params.price_range*100:.1f}%")
        logger.info(f"网格范围: {self.grid_lines[0]:.3f} ~ {self.grid_lines[-1]:.3f}")

    def _check_grid_triggers(self, current_price, current_date):
        for i in range(len(self.grid_lines) - 1):
            lower_grid = self.grid_lines[i]
            upper_grid = self.grid_lines[i + 1]

            if lower_grid <= current_price <= upper_grid:
                if self.current_grid_index < i:
                    self._execute_trade('buy', lower_grid, current_price, current_date)
                    self.current_grid_index = i
                elif self.current_grid_index > i:
                    self._execute_trade('sell', upper_grid, current_price, current_date)
                    self.current_grid_index = i
                break

    def _execute_trade(self, action, trigger_price, current_price, current_date):
        if not self.order:
            if action == 'buy':
                self.order = self.buy(size=self.params.position_size)
                self.trade_log.append({
                    'date': current_date,
                    'action': 'buy',
                    'price': current_price,
                    'size': self.params.position_size,
                    'trigger_price': trigger_price
                })
            elif action == 'sell':
                current_pos = self.getposition(self.data).size
                if current_pos >= self.params.position_size:
                    self.order = self.sell(size=self.params.position_size)
                    self.trade_log.append({
                        'date': current_date,
                        'action': 'sell',
                        'price': current_price,
                        'size': self.params.position_size,
                        'trigger_price': trigger_price
                    })

    def _adjust_base_price(self, current_price):
        """动态调整基准价格"""
        # 使用最近的高低点重新计算基准价
        new_base = (self.price_high + self.price_low) / 2

        # 只有当变化超过10%时才调整
        if abs(new_base - self.base_price) / self.base_price > 0.10:
            logger.info(f"[动态调整] 基准价 {self.base_price:.3f} -> {new_base:.3f}")
            self.base_price = new_base

            # 重新初始化网格
            price_range = self.base_price * self.params.price_range
            grid_spacing = price_range / self.params.grid_count

            self.grid_lines = []
            for i in range(self.params.grid_count + 1):
                grid_price = self.base_price - (price_range / 2) + (i * grid_spacing)
                self.grid_lines.append(grid_price)

            # 重置当前网格索引
            self.current_grid_index = -1

            # 重置高低点
            self.price_high = current_price
            self.price_low = current_price

    def notify_order(self, order):
        if order.status in [order.Completed]:
            self.order = None

    def get_trade_log(self):
        return pd.DataFrame(self.trade_log)


def run_backtest_with_trailing():
    """运行带动态调整的回测"""
    logger.info("="*70)
    logger.info("511380.SH 网格策略回测（带动态调整）")
    logger.info("="*70)

    stock_code = '511380.SH'
    period = '1m'

    # 回测参数
    initial_cash = 100000
    commission = 0.0001
    grid_count = 15
    price_range = 0.05  # 扩大到5%
    position_size = 1000

    try:
        # 1. 从QMT获取数据
        logger.info(f"\n[步骤1] 从QMT获取分钟数据...")

        end_time = datetime.now().strftime('%Y%m%d')
        start_time = (datetime.now() - timedelta(days=90)).strftime('%Y%m%d')

        xtdata.download_history_data(
            stock_code=stock_code,
            period=period,
            start_time=start_time,
            end_time=end_time
        )

        data = xtdata.get_market_data(
            stock_list=[stock_code],
            period=period,
            count=0
        )

        if not data or 'time' not in data:
            logger.error(f"\n[ERROR] 无法获取数据")
            return

        # 2. 转换数据
        logger.info(f"\n[步骤2] 转换数据格式...")

        time_df = data['time']
        timestamps = time_df.columns.tolist()

        records = []
        seen_timestamps = set()

        for idx, ts in enumerate(timestamps):
            try:
                dt = pd.to_datetime(ts)

                # 去重
                if dt in seen_timestamps:
                    continue
                seen_timestamps.add(dt)

                records.append({
                    'datetime': dt,
                    'open': float(data['open'].iloc[0, idx]),
                    'high': float(data['high'].iloc[0, idx]),
                    'low': float(data['low'].iloc[0, idx]),
                    'close': float(data['close'].iloc[0, idx]),
                    'volume': float(data['volume'].iloc[0, idx]),
                    'amount': float(data['amount'].iloc[0, idx])
                })
            except (ValueError, TypeError):                continue

        df = pd.DataFrame(records)
        df.set_index('datetime', inplace=True)
        df.sort_index(inplace=True)

        # 删除重复索引
        df = df[~df.index.duplicated(keep='first')]

        logger.info(f"  [OK] 原始数据: {len(time_df):,} 条")
        logger.info(f"  [OK] 去重后: {len(df):,} 条")
        logger.info(f"  时间范围: {df.index[0]} ~ {df.index[-1]}")
        logger.info(f"  价格范围: {df['close'].min():.3f} ~ {df['close'].max():.3f}")
        logger.info(f"  波动幅度: {(df['close'].max() - df['close'].min()):.3f} ({(df['close'].max() - df['close'].min())/df['close'].mean()*100:.1f}%)")

        # 按日期统计
        logger.info(f"\n  数据分布:")
        df_sorted = df.sort_index()
        unique_dates = pd.Series(df_sorted.index.date).unique()
        logger.info(f"  交易日期数: {len(unique_dates)} 天")

        if len(unique_dates) <= 10:
            for i, date in enumerate(sorted(unique_dates)):
                day_data = df_sorted.loc[df_sorted.index.date == date]
                logger.info(f"    {date}: {len(day_data)} 条")
        else:
            # 显示最近5天
            recent_dates = sorted(unique_dates, reverse=True)[:5]
            for date in recent_dates:
                day_data = df_sorted.loc[df_sorted.index.date == date]
                logger.info(f"    {date}: {len(day_data)} 条")

        # 3. 运行回测
        logger.info(f"\n[步骤3] 运行回测...")
        logger.info(f"  初始资金: {initial_cash:,.0f}")
        logger.info(f"  网格数量: {grid_count}")
        logger.info(f"  价格区间: {price_range*100:.1f}%")
        logger.info(f"  每格数量: {position_size}")
        logger.info(f"  动态调整: 启用")

        cerebro = bt.Cerebro()
        cerebro.broker.setcash(initial_cash)
        cerebro.broker.setcommission(commission=commission)

        data_feed = bt.feeds.PandasData(dataname=df)
        cerebro.adddata(data_feed)

        cerebro.addstrategy(GridStrategy,
                          grid_count=grid_count,
                          price_range=price_range,
                          position_size=position_size,
                          enable_trailing=True)

        cerebro.addanalyzer(btanalyzers.SharpeRatio, _name='sharpe', riskfreerate=0.0)
        cerebro.addanalyzer(btanalyzers.DrawDown, _name='drawdown')
        cerebro.addanalyzer(btanalyzers.TradeAnalyzer, _name='trades')

        results = cerebro.run()
        strategy = results[0]

        # 4. 分析结果
        logger.info(f"\n[步骤4] 回测结果:")
        logger.info("-"*70)

        sharpe = results[0].analyzers.sharpe.get_analysis()
        drawdown = results[0].analyzers.drawdown.get_analysis()
        trades = results[0].analyzers.trades.get_analysis()

        total_return = (cerebro.broker.getvalue() - initial_cash) / initial_cash * 100

        logger.info(f"  初始资金: {initial_cash:,.2f}")
        logger.info(f"  最终资金: {cerebro.broker.getvalue():,.2f}")
        logger.info(f"  总收益率: {total_return:.2f}%")
        logger.info(f"  夏普比率: {sharpe.get('sharperatio', 'N/A')}")
        logger.info(f"  最大回撤: {drawdown.get('max', {}).get('drawdown', 'N/A'):.2f}%")
        logger.info(f"  总交易次数: {trades.get('total', {}).get('total', 0)}")
        logger.info(f"  盈利次数: {trades.get('won', {}).get('total', 0)}")
        logger.info(f"  亏损次数: {trades.get('lost', {}).get('total', 0)}")

        # 5. 交易日志
        trade_df = strategy.get_trade_log()
        if not trade_df.empty:
            logger.info(f"\n[步骤5] 交易日志（全部{len(trade_df)}笔）:")
            logger.info("-"*70)
            logger.info(trade_df.to_string(index=False))

        logger.info("\n" + "="*70)
        logger.info("回测完成！")
        logger.info("="*70)

    except Exception as e:
        logger.error(f"\n[ERROR] 回测失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    run_backtest_with_trailing()
