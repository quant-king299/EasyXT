# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)
#!/usr/bin/env python3
"""
511380.SH 网格策略回测 - 直接从QMT读取数据
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta
import pandas as pd
import numpy as np

# 添加项目路径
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
    """网格交易策略"""

    params = (
        ('grid_count', 15),
        ('price_range', 0.02),
        ('position_size', 1000),
        ('base_price', None),
    )

    def __init__(self):
        super().__init__()
        self.order = None
        self.grid_lines = []
        self.current_grid_index = -1
        self.trade_log = []

    def next(self):
        if len(self.data) == 1:
            self._init_grid()
            return

        current_price = self.data.close[0]

        for i in range(len(self.grid_lines) - 1):
            lower_grid = self.grid_lines[i]
            upper_grid = self.grid_lines[i + 1]

            if lower_grid <= current_price <= upper_grid:
                if self.current_grid_index < i:
                    self._execute_trade('buy', lower_grid, current_price)
                    self.current_grid_index = i
                elif self.current_grid_index > i:
                    self._execute_trade('sell', upper_grid, current_price)
                    self.current_grid_index = i
                break

    def _init_grid(self):
        if self.params.base_price is None:
            self.base_price = self.data.close[0]
        else:
            self.base_price = self.params.base_price

        price_range = self.base_price * self.params.price_range
        grid_spacing = price_range / self.params.grid_count

        for i in range(self.params.grid_count + 1):
            grid_price = self.base_price - (price_range / 2) + (i * grid_spacing)
            self.grid_lines.append(grid_price)

        logger.info(f"\n[网格初始化] 基准价: {self.base_price:.3f}, 网格数: {self.params.grid_count}")
        logger.info(f"[网格线] {len(self.grid_lines)}条: {[f'{p:.3f}' for p in self.grid_lines[:5]]}...")

    def _execute_trade(self, action, trigger_price, current_price):
        if not self.order:
            if action == 'buy':
                self.order = self.buy(size=self.params.position_size)
                self.trade_log.append({
                    'date': self.data.datetime.date(0),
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
                        'date': self.data.datetime.date(0),
                        'action': 'sell',
                        'price': current_price,
                        'size': self.params.position_size,
                        'trigger_price': trigger_price
                    })

    def notify_order(self, order):
        if order.status in [order.Completed]:
            self.order = None

    def get_trade_log(self):
        return pd.DataFrame(self.trade_log)


def run_backtest_from_qmt():
    """直接从QMT读取数据并运行回测"""
    logger.info("="*70)
    logger.info("511380.SH 网格策略回测（分钟级）")
    logger.info("="*70)

    stock_code = '511380.SH'
    period = '1m'

    # 回测参数
    initial_cash = 100000
    commission = 0.0001
    grid_count = 15
    price_range = 0.02
    position_size = 1000

    try:
        # 1. 从QMT获取数据
        logger.info(f"\n[步骤1] 从QMT获取分钟数据...")

        end_time = datetime.now().strftime('%Y%m%d')
        start_time = (datetime.now() - timedelta(days=90)).strftime('%Y%m%d')

        logger.info(f"  时间范围: {start_time} ~ {end_time}")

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

        logger.info(f"  [OK] 数据获取成功")

        # 2. 转换数据
        logger.info(f"\n[步骤2] 转换数据格式...")

        time_df = data['time']
        timestamps = time_df.columns.tolist()

        records = []
        for idx, ts in enumerate(timestamps):
            try:
                ts_str = str(ts)
                if len(ts_str) >= 14:
                    date_str = ts_str[:8]
                    time_str = ts_str[8:14]
                    datetime_str = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]} {time_str[:2]}:{time_str[2:4]}:{time_str[4:6]}"
                    dt = pd.to_datetime(datetime_str)
                else:
                    dt = pd.to_datetime(ts)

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

        logger.info(f"  [OK] 转换了 {len(df):,} 条记录")
        logger.info(f"  时间范围: {df.index[0]} ~ {df.index[-1]}")
        logger.info(f"  价格范围: {df['close'].min():.3f} ~ {df['close'].max():.3f}")

        # 3. 运行回测
        logger.info(f"\n[步骤3] 运行回测...")
        logger.info(f"  初始资金: {initial_cash:,.0f}")
        logger.info(f"  网格数量: {grid_count}")
        logger.info(f"  价格区间: {price_range*100:.1f}%")
        logger.info(f"  每格数量: {position_size}")

        cerebro = bt.Cerebro()
        cerebro.broker.setcash(initial_cash)
        cerebro.broker.setcommission(commission=commission)

        data_feed = bt.feeds.PandasData(dataname=df)
        cerebro.adddata(data_feed)

        cerebro.addstrategy(GridStrategy,
                          grid_count=grid_count,
                          price_range=price_range,
                          position_size=position_size)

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
            logger.info(f"\n[步骤5] 交易日志（前10笔）:")
            logger.info("-"*70)
            logger.info(trade_df.head(10).to_string(index=False))

        logger.info("\n" + "="*70)
        logger.info("回测完成！")
        logger.info("="*70)

        # 保存交易日志
        csv_file = project_root / f"511380_grid_trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        trade_df.to_csv(csv_file, index=False, encoding='utf-8-sig')
        logger.info(f"\n交易日志已保存到: {csv_file}")

    except Exception as e:
        logger.error(f"\n[ERROR] 回测失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    run_backtest_from_qmt()
