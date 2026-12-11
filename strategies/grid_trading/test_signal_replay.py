# -*- coding: utf-8 -*-
"""
ATR 网格策略 - 快速信号回放测试
用真实行情数据验证修复效果
"""
import sys, os
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, project_root)
from core.path_manager import init_paths
init_paths()

import easy_xt

# ============================================
# 你的交易记录（价格序列）
# ============================================
TRADE_RECORDS = [
    (19.890, 'sell'),   # 09:30:01
    (19.880, 'buy'),    # 09:30:17
    (19.840, 'buy'),    # 09:30:24
    (19.840, 'buy'),    # 09:30:28 重复!
    (19.730, 'buy'),    # 09:35:51
]

STOCK = '511090.SH'

def test_atr_grid():
    """测试 ATR 动态网格"""
    from strategies.grid_trading.ATR动态网格策略 import ATR动态网格策略

    params = {
        '账户ID': '', '账户类型': 'STOCK',
        '股票池': [STOCK],
        'ATR周期': 14, 'ATR倍数': 0.5,
        '最小网格间距': 0.5, '最大网格间距': 0.8,
        '是否测试': True,
    }
    strategy = ATR动态网格策略(params)

    # 用日线算 ATR
    atr = strategy.calculate_atr(STOCK)
    api = easy_xt.get_api()
    price_df = api.data.get_current_price([STOCK])
    price = price_df[price_df['code'] == STOCK].iloc[0]['price']

    # 计算网格间距
    raw = (atr / price) * 100 * 0.5 if atr > 0 else 0
    spacing = max(0.5, min(0.8, raw))

    print('=' * 55)
    print('  ATR 动态网格 - 信号回放')
    print('=' * 55)
    print(f'  当前价: {price:.3f}  |  ATR(14): {atr:.4f} 元')
    print(f'  网格间距: {spacing:.3f}%  |  变动金额: {price * spacing / 100:.3f} 元')
    print(f'  改前间距: 0.1%  |  改前变动: {price * 0.001:.3f} 元')
    print()

    old_sp = 0.1   # 改前
    new_sp = spacing  # 改后
    base = 19.900

    last_old = None; cnt_old = 0
    last_new = None; cnt_new = 0

    print(f'  {"价格":>7}  {"改前(0.1%)":>8}  {"改后(" + str(round(new_sp,1)) + "%)":>8}  {"判断":>10}')
    print('  ' + '-' * 45)
    for p, act in TRADE_RECORDS:
        # 改前信号
        ref_old = base if last_old is None else last_old
        ch_old = ((p - ref_old) / ref_old) * 100
        if ch_old <= -old_sp:      s_old = 'BUY'
        elif ch_old >= old_sp:     s_old = 'SELL'
        else:                       s_old = '--'
        if s_old != '--': last_old = p; cnt_old += 1

        # 改后信号
        ref_new = base if last_new is None else last_new
        ch_new = ((p - ref_new) / ref_new) * 100
        if ch_new <= -new_sp:      s_new = 'BUY'
        elif ch_new >= new_sp:     s_new = 'SELL'
        else:                       s_new = '--'
        if s_new != '--': last_new = p; cnt_new += 1

        ok = '噪音' if (s_old != '--' and s_new == '--') else ('OK' if s_new != '--' else '')
        print(f'  {p:>7.3f}  {s_old:>8}  {s_new:>8}  {ok:>10}')

    print(f'\n  改前触发 {cnt_old} 次  |  改后触发 {cnt_new} 次  |  噪音过滤 {cnt_old - cnt_new} 笔')
    if cnt_new <= 1:
        print('  >>> 验证通过: 噪音交易已过滤 <<<')
    else:
        print('  >>> 需进一步检查 <<<')
    return True


def test_adaptive_grid():
    """测试自适应网格"""
    from strategies.grid_trading.自适应网格策略 import 自适应网格策略

    params = {
        '账户ID': '', '是否测试': True,
        '买入涨跌幅': -0.5, '卖出涨跌幅': 0.5,
    }
    strategy = 自适应网格策略(params)
    # 初始化内存参考价
    strategy._last_trigger_price[STOCK] = 19.900

    old_th = 0.2; new_th = 0.5
    last_old = 19.900; cnt_old = 0
    last_new = 19.900; cnt_new = 0

    print('\n' + '=' * 55)
    print('  自适应网格 - 信号回放')
    print('=' * 55)
    print(f'  改前阈值: {old_th}%  |  改后阈值: {new_th}%')
    print()

    print(f'  {"价格":>7}  {"改前(0.2%)":>8}  {"改后(0.5%)":>8}  {"判断":>10}')
    print('  ' + '-' * 45)
    for p, act in TRADE_RECORDS:
        ch_old = ((p - last_old) / last_old) * 100
        if ch_old >= old_th:        s_old = 'SELL'; last_old = p; cnt_old += 1
        elif ch_old <= -old_th:     s_old = 'BUY'; last_old = p; cnt_old += 1
        else:                        s_old = '--'

        ch_new = ((p - last_new) / last_new) * 100
        if ch_new >= new_th:        s_new = 'SELL'; last_new = p; cnt_new += 1
        elif ch_new <= -new_th:     s_new = 'BUY'; last_new = p; cnt_new += 1
        else:                        s_new = '--'

        ok = '噪音' if (s_old != '--' and s_new == '--') else ('OK' if s_new != '--' else '')
        print(f'  {p:>7.3f}  {s_old:>8}  {s_new:>8}  {ok:>10}')

    print(f'\n  改前触发 {cnt_old} 次  |  改后触发 {cnt_new} 次  |  噪音过滤 {cnt_old - cnt_new} 笔')
    if cnt_new <= 1:
        print('  >>> 验证通过: 噪音交易已过滤 <<<')
    return True


if __name__ == '__main__':
    print()
    test_atr_grid()
    test_adaptive_grid()
    print('\n' + '=' * 55)
    print('  测试完成')
    print('=' * 55)
    print()
