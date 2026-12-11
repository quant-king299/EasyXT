"""Build daily matching experiments; never claim client matching equivalence."""
import hashlib
from pathlib import Path
import convert_desktop_jq_selection as builder

OUTPUT = builder.ROOT / 'code_converter/大QMT代码/双均线_日线撮合对照'
EXTRA = '''
# 日线实验：一天执行一次原开盘逻辑，不伪造09:30时间、不指定开盘价。
_BASE_GET_PRICE = get_price
def get_price(*args, **kwargs):
    frame = _BASE_GET_PRICE(*args, **kwargs)
    print('[信号窗口]', kwargs.get('end_date'), '根数', len(frame),
          '首尾', frame.index.min(), frame.index.max(), '均值', frame['close'].mean())
    return frame

def handlebar(ContextInfo):
    global _C, _LAST_DAY
    _C = ContextInfo
    if not ContextInfo.do_back_test:
        raise RuntimeError('日线对照版禁止实盘')
    if str(getattr(ContextInfo, 'period', '')) != '1d':
        raise RuntimeError('日线对照版请在界面选择日线1d')
    now = _now()
    if not (_dt.datetime.strptime(BACKTEST_START, '%Y-%m-%d %H:%M:%S') <= now
            < _dt.datetime.strptime(BACKTEST_END, '%Y-%m-%d %H:%M:%S')):
        raise RuntimeError('日线K线不在配置区间内：' + str(now))
    if _LAST_DAY == now.date():
        return
    _LAST_DAY = now.date()
    print('[日线对照]', now, 'quickTrade', DAILY_QUICK_TRADE, 'barpos', ContextInfo.barpos)
    context = _Context()
    before_market_open(context)
    market_open(context)
    after_market_close(context)
    # 当日OHLC仅用于诊断，在信号和下单之后读取，绝不作为选股/委托价格输入。
    prices = ContextInfo.get_market_data_ex(fields=['open', 'close'],
        stock_code=['510310.SH'], period='1d', start_time=now.strftime('%Y%m%d'),
        end_time=now.strftime('%Y%m%d') + '235959', count=-1,
        dividend_type='none', fill_data=False, subscribe=False)
    print('[成交价参照-不参与信号]', prices)
    for kind in ('ORDER', 'DEAL', 'POSITION'):
        for row in _details(kind):
            names = ('m_strInstrumentID', 'm_strTradeID', 'm_strTradeDate',
                     'm_strTradeTime', 'm_strInsertDate', 'm_strInsertTime',
                     'm_dPrice', 'm_dTradeAmount', 'm_nVolume', 'm_nOrderStatus',
                     'm_strRemark')
            print('[账户快照]', now, kind,
                  {name: getattr(row, name) for name in names if hasattr(row, name)})
'''


def build(quick):
    relative = builder.SELECTED[0][0]
    source, raw = builder.read_source(builder.ARCHIVE / relative)
    template = (builder.ROOT / 'code_converter/converters/jq_native_validation_runtime.py.template').read_text()
    code = builder.render_runtime(template, source, 0)
    code = code.replace(repr(builder.HISTORY_PLANS[0]), repr([('510310.SH', '1d', 120)]), 1)
    needle = "'真实原版迁移', 0, 'JQ_NATIVE', _C)"
    assert code.count(needle) == 1
    code = code.replace(needle, "'日线撮合对照', DAILY_QUICK_TRADE, 'JQ_DAILY_COMPARE', _C)")
    code = code.replace('def handlebar(ContextInfo):', 'def _unused_minute_handlebar(ContextInfo):', 1)
    code = code.replace('#encoding:gbk', '#encoding:gbk\n# 原文件: ' + relative +
        '\n# SHA256: ' + hashlib.sha256(raw).hexdigest() +
        '\nDAILY_QUICK_TRADE = ' + str(quick), 1) + EXTRA
    contracts = builder.function_contracts(code)
    assert all(contracts[name] == body for name, body in builder.function_contracts(source).items())
    compile(code.encode('gbk'), '<daily comparison>', 'exec')
    return code


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for quick in (0, 2):
        (OUTPUT / ('双均线_日线_quickTrade%s.txt' % quick)).write_bytes(build(quick).encode('gbk'))
    (OUTPUT / '对照步骤.md').write_text('''# 双均线日线撮合实验

这是诊断版，不覆盖已跑通的分钟版，不保证与聚宽等价。只允许历史回测。

分别运行quickTrade0、quickTrade2，主图510310.SH，周期日线1d。
两版均保留原四个策略函数，改由每个日线bar执行一次；盘前/开盘/收盘函数在同一次日线调用中顺序执行，并非真实的三个时点。
仅下载日线，无分钟线依赖。默认2026-03-10至2026-04-10，结束日不含。

三次回测（分钟原版、日线0、日线2）使用相同资金100万元、费用、滑点、成交量限制与复权配置，每次独立清空回测账户。
仍用prType=5最新价，不强行指定当天开盘价，避免把实验结论预先写入委托。
日线对照打印四个信号窗口均值及实际首尾日期、委托/成交/持仓快照；原始OHLC只在下单后作为价格参照。
账户快照可能晚于本次回调刷新；必须同时导出客户端最终买卖记录，空快照不表示没有成交。

请提供两份日线日志及三组最终买卖记录。依次比较信号日、委托日、成交日、成交价、数量、费用与最终持仓。
分钟版已见信号：2026-03-17买入，2026-03-18卖出；实际成交需以客户端记录为准。
若日线信号相同但按收盘价或次日成交，不能判为开盘执行等价；若结果相同，仅证明此区间的样本，不证明所有策略等价。
费用适配仍仅记录原设置，本实验不顺带修改费用以免混入额外变量。
''', encoding='utf-8')
    print(OUTPUT)


if __name__ == '__main__':
    main()
