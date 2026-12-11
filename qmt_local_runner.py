# -*- coding: utf-8 -*-
"""
qmt_local_runner.py — 大QMT内置策略本地验证运行器
====================================================
用途: 聚宽转换来的大QMT策略, 不进客户端直接在本地跑回测验证
数据: 直接读取大QMT安装目录 datadir 下的DAT文件(无需额外下载)

用法:
    python qmt_local_runner.py 策略.py --code 000300.SH --period 1d --start 20240101 --cash 1000000

说明:
    - 覆盖转换策略常用API: get_market_data_ex/get_market_data/get_market_data2/
      passorder/get_trade_detail_data/run_time/log.*/paint/is_last_bar/is_new_bar
    - passorder 按当前bar收盘价模拟成交(指定价按modelprice), 含佣金/印花税
    - 日线年化采用252交易日约定；不保证与客户端撮合和绩效定义一致
    - 本地结果只做逻辑验证, 实盘前仍需进客户端模拟端复核
"""
import argparse
import datetime as dt
import glob
import os
import struct
import sys
import tokenize
import traceback
import json
import ast
import tempfile
import math
import hashlib
from pathlib import Path
from bisect import bisect_right

CN_TZ = dt.timezone(dt.timedelta(hours=8))


def validate_ohlcv(frame):
    fields = ['open', 'high', 'low', 'close', 'volume', 'amount']
    if not frame[fields].apply(lambda column: column.map(math.isfinite)).all().all():
        raise ValueError('行情包含非有限数值')
    if (frame[['open', 'high', 'low', 'close']] <= 0).any().any():
        raise ValueError('价格必须为正数')
    if (frame[['volume', 'amount']] < 0).any().any():
        raise ValueError('量额不能为负数')
    if ((frame.high < frame[['open', 'close']].max(axis=1)) |
            (frame.low > frame[['open', 'close']].min(axis=1))).any():
        raise ValueError('OHLC不自洽')

# ---------------------------------------------------------------- 数据层

_PERIOD_SEC = {'tick': 0, '1m': 60, '5m': 300, '15m': 900, '30m': 1800,
               '60m': 3600, '1h': 3600, '1d': 86400, '1w': 604800}
# 按交易日/周聚合的周期（bar_asof/撮合按“同一交易日”匹配）
_DAY_PERIODS = {'1d', '1w'}
# 运行器已支持本地回测的周期（分钟格式已实测验证，见 HANDOFF §3.7/§3.8）
_SUPPORTED_PERIODS = ['1m', '5m', '15m', '30m', '60m', '1h', '1d', '1w']


def _dat_path(qmt_root, code, period='1d'):
    """code: '000300.SH' -> datadir/SH/86400/000300.DAT。
    支持任意已列在 _PERIOD_SEC 的周期（日线/分钟）。"""
    if '.' in code:
        stock, _, mkt = code.partition('.')
    else:
        stock, mkt = code, ''
    mkt = mkt.upper()
    sec = _PERIOD_SEC[period]
    path = os.path.join(qmt_root, 'datadir', mkt, str(sec), '%s.DAT' % stock)
    return path if os.path.isfile(path) else None


def read_day_dat(path, start='19700101', end='99999999'):
    """读取当前样本已识别的日线价格；量额布局尚未确认，不伪造零值。
    （按日 dict 去重——只适合日线；分钟请用 read_any_dat。）"""
    with open(path, 'rb') as source:
        raw = source.read()
    if len(raw) < 8 or (len(raw) - 8) % 32:
        raise ValueError('未知或不完整的 DAT 文件布局: %s' % path)
    n = max(0, (len(raw) - 8) // 32)
    s, e = int(start), int(end)
    bars = {}
    for i in range(n):
        off = 8 + i * 32
        t, o, h, l, c, v, a, _pad = struct.unpack_from('<8I', raw, off)
        if not (700000000 <= t <= 1900000000):
            continue
        if h < o or h < c or l > o or l > c or l == 0 or o == 0:
            continue  # 非日K记录(除权/杂项), 跳过
        d = int(dt.datetime.fromtimestamp(t, CN_TZ).strftime('%Y%m%d'))
        if d < s or d > e:
            continue
        bars[d] = (o / 1000.0, h / 1000.0, l / 1000.0, c / 1000.0, float('nan'), float('nan'))
    out = sorted(bars.items())
    return [b for _, b in out], [k for k, _ in out]


def read_any_dat(path, start='19700101', end='99999999'):
    """通用 DAT 读取（日线/分钟通用）。保留全部有效bar（不做按日去重）。

    DAT 布局（日/分钟已验证同构）：8字节头 + 32字节记录
      <8I = u32 Unix秒 + u32开×1000 + u32高×1000 + u32低×1000 + u32收×1000
            + u32量 + u32额 + u32杂
    文件内真K线与杂项(除权等)按两条一组交错；杂项OHLC不自洽被下方过滤剔除。

    返回 (bars, times)：bars 为 (open,high,low,close,volume,amount) 元组列表，
    times 为毫秒 epoch timetag（与 XtItClient 时间戳口径一致，便于minute撮合）。
    """
    with open(path, 'rb') as source:
        raw = source.read()
    if len(raw) < 8 or (len(raw) - 8) % 32:
        raise ValueError('未知或不完整的 DAT 文件布局: %s' % path)
    n = max(0, (len(raw) - 8) // 32)
    bs, be = int(start), int(end)
    rows = []
    for i in range(n):
        off = 8 + i * 32
        t, o, h, l, c, v, a, _pad = struct.unpack_from('<8I', raw, off)
        if not (700000000 <= t <= 1900000000):
            continue
        if h < o or h < c or l > o or l > c or l == 0 or o == 0:
            continue  # 杂项记录, 跳过
        d = int(dt.datetime.fromtimestamp(t, CN_TZ).strftime('%Y%m%d'))
        if d < bs or d > be:
            continue
        rows.append((t, o / 1000.0, h / 1000.0, l / 1000.0, c / 1000.0,
                     float(v), float(a)))
    rows.sort(key=lambda r: r[0])
    bars = [r[1:] for r in rows]
    # 分钟bar保持真实时刻; 日线bar锚定当日16:00毫秒(对齐客户端 timetag%86400000==57600000 判定)
    if 86400 in path.replace('\\', '/').split('/') or '86400' in path:
        times = [((dt.datetime.fromtimestamp(t, CN_TZ).replace(hour=16, minute=0, second=0, microsecond=0)
                   .timestamp() * 1000)) for (t, *_r) in rows]
    else:
        times = [t * 1000 for (t, *_r) in rows]
    return bars, times


# ---------------------------------------------------------------- 模拟交易

COMM_RATE = 0.00025    # 佣金 万2.5
COMM_MIN = 5.0         # 最低佣金
TAX_SELL = 0.0005      # 印花税(卖出)


class Order(object):
    def __init__(s, **kw):
        s.__dict__.update(kw)


class LocalLedger(object):
    """本地资金/持仓/委托/成交台账"""

    def __init__(s, cash):
        s.cash = float(cash)
        s.init_cash = float(cash)
        s.positions = {}     # code -> {'vol':int, 'cost':float}
        s.orders = []        # 委托
        s.deals = []         # 成交
        s.trades = []        # 交易曲线记录
        s.realized_profit = 0.0

    def market_value(s, prices):
        return sum(p['vol'] * prices.get(c, p['cost']) for c, p in s.positions.items())

    def submit(s, code, is_buy, volume, price, when):
        if volume <= 0 or price <= 0:
            raise ValueError('数量和价格必须为正数')
        amount = volume * price
        fee = max(amount * COMM_RATE, COMM_MIN)
        is_etf = code.startswith(('15', '51', '52', '56', '58'))
        tax = amount * TAX_SELL if not is_buy and not is_etf else 0.0
        if is_buy:
            fee += 0.0
            if amount + fee > s.cash + 1e-6:
                return None, '资金不足 need=%.2f avail=%.2f' % (amount + fee, s.cash)
            s.cash -= amount + fee
            s.realized_profit -= fee
            pos = s.positions.setdefault(code, {'vol': 0, 'cost': 0.0, 'bought': {}})
            total = pos['vol'] * pos['cost'] + amount
            pos['vol'] += volume
            pos['bought'][when] = pos['bought'].get(when, 0) + volume
            pos['cost'] = total / pos['vol'] if pos['vol'] else 0.0
        else:
            pos = s.positions.get(code)
            if not pos or pos['vol'] < volume:
                return None, '持仓不足 have=%s want=%d' % (
                    pos['vol'] if pos else 0, volume)
            available = pos['vol'] - pos.get('bought', {}).get(when, 0)
            if volume > available:
                return None, 'T+1可卖数量不足 available=%d' % available
            s.cash += amount - fee - tax
            s.realized_profit += volume * (price - pos['cost']) - fee - tax
            pos['vol'] -= volume
            if pos['vol'] == 0:
                del s.positions[code]
        deal_id = 'D%06d' % (len(s.deals) + 1)
        s.deals.append(Order(m_strDealID=deal_id, m_strStockID=code,
                             m_strInstrumentID=code.split('.')[0], m_strExchangeID=code.split('.')[-1],
                             m_nDirection=0 if is_buy else 1,
                             m_nOffsetFlag=23 if is_buy else 24,
                             m_dDealPrice=price, m_nDealVolume=volume,
                             m_dCommission=fee, m_strDealTime=str(when)))
        s.trades.append(dict(date=when, code=code, op='buy' if is_buy else 'sell',
                             vol=volume, price=price, fee=fee, tax=tax))
        return deal_id, None


# ---------------------------------------------------------------- ContextInfo 垫片

class LocalContextInfo(object):
    def __init__(s, runner):
        s._r = runner
        # 大QMT实测属性: stockcode无市场后缀, market单独
        code = runner.code
        s.stockcode, _, s.market = code.partition('.')
        s.market = s.market.upper()
        s.stock_code = code
        s.period = runner.period
        s.start, s.end = runner.start, runner.end
        s.trade_mode = 'backtest'
        s.quote_mode = 'history'
        s.do_back_test = True
        s.capital = runner.cash
        s.asset = runner.cash
        s.benchmark = '000300.SH'
        s.dividend_type = 'none'
        s.barpos = -1
        s.lastrunbarpos = -1
        s.timelist = runner.timelist
        s.request_id = 'local'
        s.data_info_level = 0
        s.result = {}
        s.push_result = {}

    # ---- bar工具 ----
    def is_last_bar(s):
        return s.barpos >= len(s.timelist) - 1

    def is_new_bar(s):
        return s.barpos > s.lastrunbarpos

    def get_bar_timetag(s, pos=None):
        try:
            i = s.barpos if pos is None else pos
            return s.timelist[i] if 0 <= i < len(s.timelist) else None
        except Exception:
            return None

    @staticmethod
    def timetag_to_datetime(timetag, fmt='%Y%m%d'):
        f = fmt or ('%Y%m%d' if timetag % 86400000 == 57600000 else '%Y%m%d%H%M%S')
        return dt.datetime.fromtimestamp(timetag / 1000, CN_TZ).strftime(f)

    # ---- 行情 ----
    def _bars_of(s, code):
        return s._r.load_bars(code, s.period)

    def get_market_data_ex(s, fields=[], stock_list=[], period='', start_time='',
                           end_time='', count=-1, dividend_type='', fill_data=True,
                           subscribe=True, **kwargs):
        import pandas as pd
        stock_list = kwargs.pop('stock_code', stock_list)
        if kwargs:
            raise TypeError('未支持的行情参数: %s' % sorted(kwargs))
        if isinstance(stock_list, str):
            stock_list = [stock_list]
        if period in ('', 'follow'):
            period = s.period
        if dividend_type == 'follow':
            dividend_type = s.dividend_type
        if not stock_list:
            stock_list = [s.stock_code]
        res = {}
        for code in stock_list:
            if dividend_type not in ('', 'none'):
                bars, times = s._r.adjusted_bars(code, dividend_type, start_time, end_time)
            else:
                bars, times = s._r.load_bars(code, period, start_time, end_time)
            if not bars:
                continue
            # 回测语义: 只返回当前bar及之前的数据(防未来函数)，按毫秒timetag比较
            if s.barpos >= 0 and s.timelist:
                cur_ms = s.timelist[s.barpos]
                pairs = [(b, t) for b, t in zip(bars, times) if t <= cur_ms]
                bars = [p[0] for p in pairs]
                times = [p[1] for p in pairs]
            else:
                bars, times = [], []
            df = pd.DataFrame(bars, columns=['open', 'high', 'low', 'close', 'volume', 'amount'])
            df.index = pd.to_datetime(times, unit='ms').tz_localize('UTC').tz_convert('Asia/Shanghai')
            df.index.name = 'stime'
            if fields:
                df = df[fields]
            if any(name in df and df[name].isna().any() for name in ('volume', 'amount')):
                raise NotImplementedError('DAT量额布局未验证，请使用CSV行情数据以验证成交量/成交额策略')
            if count is not None and count > 0:
                df = df.tail(count)
            res[code] = df
        if fill_data and len(res) > 1:
            index = pd.DatetimeIndex(sorted(set().union(*(frame.index for frame in res.values()))))
            for code, frame in res.items():
                missing = ~index.isin(frame.index)
                aligned = frame.reindex(index).ffill()
                for field in ('volume', 'amount'):
                    if field in aligned:
                        aligned.loc[missing, field] = 0.0
                res[code] = aligned
        return res

    def get_market_data2(s, *a, **kw):
        return s.get_market_data_ex(*a, **kw)

    def get_market_data(s, fields=[], stock_list=[], start_time='', end_time='',
                        skip_paused=True, period='', dividend_type='', count=-1, **kwargs):
        stock_list = kwargs.pop('stock_code', stock_list) or [s.stock_code]
        if kwargs:
            raise TypeError('未支持参数: %s' % sorted(kwargs))
        if isinstance(stock_list, str):
            stock_list = [stock_list]
        last_only = count == -1 and not start_time and not end_time
        ex = s.get_market_data_ex(fields, stock_list, period, start_time, end_time,
                                  1 if last_only else count, dividend_type, skip_paused)
        import pandas as pd
        if len(stock_list) == 1:
            frame = ex.get(stock_list[0], pd.DataFrame(columns=fields))
            if count == -1 and len(frame) == 1:
                return float(frame.iloc[0, 0]) if len(frame.columns) == 1 else frame.iloc[0]
            return frame
        if last_only:
            return pd.DataFrame({code: frame.iloc[-1] for code, frame in ex.items() if not frame.empty}).T
        raise NotImplementedError('多证券多时间点旧接口需要Panel；请用get_market_data_ex')

    def set_universe(s, stock_list):
        s.universe = list(stock_list)

    def get_history_data(s, length, period, field, dividend_type=0, skip_paused=True):
        modes = {0: 'none', 1: 'front', 2: 'back', 3: 'front_ratio', 4: 'back_ratio'}
        if dividend_type not in modes:
            raise ValueError('未知历史复权类型')
        if not hasattr(s, 'universe'):
            raise RuntimeError('请先set_universe')
        data = s.get_market_data_ex([field], s.universe, period, count=length,
                                    dividend_type=modes[dividend_type], fill_data=skip_paused)
        return {code: frame[field].tolist() for code, frame in data.items()}

    def get_full_tick(s, stock_code=[]):
        if isinstance(stock_code, str):
            stock_code = [stock_code]
        res = {}
        for code in stock_code:
            b = s._r.bar_asof(code)
            if b:
                res[code] = {'lastPrice': b[3], 'open': b[0], 'high': b[1],
                             'low': b[2], 'volume': b[4], 'amount': b[5]}
        return res

    def get_trading_dates(s, stock_code, start_date, end_date, count=-1, period='1d'):
        code = s.stock_code if stock_code in ('SH', 'SZ', '') else stock_code
        bars, times = s._bars_of(code)
        lo = str(start_date).replace('-', '')[:8] if start_date else '00000000'
        hi = str(end_date).replace('-', '')[:8] if end_date else '99999999'
        ds = [t for t in times if lo <= str(t) <= hi]
        return ds[-count:] if count and count > 0 else ds

    # ---- 画图 ----
    def paint(s, name, value, index=-1, drawstyle=0, color='', limit=''):
        tag = s.get_bar_timetag()
        s.result.setdefault(name, {})[str(tag)] = value
        s.push_result.setdefault(name, {})[str(tag)] = value

    def draw_text(s, *a, **k):
        pass

    def draw_vertline(s, *a, **k):
        pass

    def draw_icon(s, *a, **k):
        pass

    def draw_number(s, *a, **k):
        pass

    # ---- 交易 ----
    def passorder(s, opType, orderType, accountid, orderCode, prType,
                  modelprice, volume, strategyName='', quickTrade=0, userOrderId=''):
        s._r.do_passorder(opType, orderType, accountid, orderCode, prType,
                          modelprice, volume, strategyName, userOrderId)

    def set_account(s, accountid):
        s._r.account = accountid

    def set_auto_trade_callback(s, enable):
        if enable:
            raise NotImplementedError('本地尚未复原交易主推回调时序')

    def get_trade_detail_data(s, accountid, accounttype, datatype, strategyname=''):
        if str(accountid) != str(s._r.account):
            raise ValueError('本地仅模拟一个账户，账号不匹配')
        records = s._r.ledger_query(datatype)
        if strategyname and datatype.lower() in ('order', 'deal'):
            records = [record for record in records if getattr(record, 'm_strStrategyName', '') == strategyname]
        return records

    # ---- 定时器(回测下为空实现) ----
    def run_time(s, *a, **k):
        raise NotImplementedError('日线运行器不能复原日内定时器；请迁移为明确的 handlebar 调度')

    def subscribe_quote(s, *a, **k):
        raise NotImplementedError('本地日线运行器不模拟tick订阅')

    def subscribe_whole_quote(s, *a, **k):
        raise NotImplementedError('本地日线运行器不模拟全推tick订阅')

    def unsubscribe_quote(s, *a, **k):
        raise NotImplementedError('本地日线运行器没有原生tick订阅')

    # ---- 杂项 ----
    def get_stock_list_in_sector(s, sector_name):
        return list(s._r.metadata_asof('sectors', 'name', sector_name)['codes'])

    def get_instrument_detail(s, stock_code='', iscomplete=False):
        return dict(s._r.metadata_asof('instruments', 'code', stock_code)['detail'])

    def get_financial_data(s, fieldList, stockList, startDate, endDate, report_type='announce_time'):
        import pandas as pd
        if not isinstance(fieldList, (list, tuple)) or not isinstance(stockList, (list, tuple)):
            raise NotImplementedError('财务仅支持字段列表/证券列表形式')
        if report_type != 'announce_time':
            raise NotImplementedError('本地验证强制公告时点，报告期查询需显式迁移')
        if s._r.financial is None:
            raise NotImplementedError('缺少带公告日期的财务CSV')
        start, end = str(startDate).replace('-', '')[:8], str(endDate).replace('-', '')[:8]
        if start != end:
            raise NotImplementedError('当前财务支持单日截面；多日Panel需另行适配')
        when = min(int(end), s._r.snapshot_date())
        financial = s._r.financial
        missing = set(fieldList) - set(financial.columns)
        if missing:
            raise ValueError('财务缺少字段: %s' % sorted(missing))
        rows = []
        for code in stockList:
            frame = financial[(financial.code == code) & (financial.announce_date <= when)]
            if frame.empty:
                rows.append([float('nan')] * len(fieldList))
            else:
                row = frame.sort_values(['report_date', 'announce_date']).iloc[-1]
                rows.append([row[field] for field in fieldList])
        # 内置QMT单日财务截面使用字段简称，而不是表名.字段名。
        columns = [field.split('.')[-1] for field in fieldList]
        if len(set(columns)) != len(columns):
            raise ValueError('财务字段简称冲突，请分表查询')
        result = pd.DataFrame(rows, index=list(stockList), columns=columns)
        return result.iloc[0] if len(stockList) == 1 else result

    # ---- P0 本地化补全：真机 dir(C)=115 缺失项，委托 s._r，防未来函数，明确报错不静默 ----

    def set_commission(s, commission):
        """记佣金水平；本地不低于终端逐笔扣费精度，故不重算撮合（保留并提示）。"""
        s._r.commission_setting = commission
        print('[本地运行器] set_commission 已记录 %r；本撮合不逐笔扣佣' % (commission,))
        return 0

    def set_slippage(s, slippage):
        s._r.slippage_setting = slippage
        print('[本地运行器] set_slippage 已记录 %r；本撮合按 close/next_open 成交不额外滑点' % (slippage,))
        return 0

    def schedule_run(s, func, *args, **kwargs):
        """注册调度但本地不自动逐日触发（会重复下单），提示在handlebar手动调用。"""
        schedule = getattr(s._r, 'schedules', None)
        if not isinstance(schedule, dict):
            schedule = s._r.schedules = {}
        name = getattr(func, '__name__', 'func')
        schedule[name] = (func, args, kwargs)
        print('[本地运行器] schedule_run 已登记 %s；本地不会自动逐日调用，请在handlebar自行触发' % name)
        return 0

    def cancel_schedule_run(s, func):
        schedule = getattr(s._r, 'schedules', None)
        if isinstance(schedule, dict):
            schedule.pop(getattr(func, '__name__', 'func'), None)
        return 0

    def get_close_price(s, code, amount=0, price=0, isBuy=True):
        """当前bar收盘价（复权语义由调用方经get_market_data_ex决定）。"""
        b = s._r.bar_asof(code)
        if not b:
            raise NotImplementedError('缺少 %s 的本地行情' % code)
        return b[3]

    def is_stock(s, code):
        d = s._r.metadata_asof('instruments', 'code', code)['detail']
        kind = d.get('type', '')
        return str(kind).upper() in ('STOCK', 'A股', '股票')

    def is_fund(s, code):
        d = s._r.metadata_asof('instruments', 'code', code)['detail']
        kind = str(d.get('type', '')).upper()
        return 'FUND' in kind or '基金' in kind or code[:3] in ('510', '512', '513', '515', '516', '518', '159', '511')

    def is_future(s, code):
        d = s._r.metadata_asof('instruments', 'code', code)['detail']
        kind = str(d.get('type', '')).upper()
        return 'FUTURE' in kind or '期货' in kind or 'FUT' in kind

    def is_suspended_stock(s, code):
        """停牌判断需公告/停牌快照，本地无则明确报错，不静默假定。"""
        d = s._r.metadata_asof('instruments', 'code', code)['detail']
        if 'suspend' not in d and 'suspended' not in d:
            raise NotImplementedError('本地缺少停牌快照 %s；无法判断停牌' % code)
        return bool(d.get('suspend') or d.get('suspended'))

    def get_universe(s):
        return list(getattr(s, 'universe', [s.stock_code]))

    def get_market_data_ex_ori(s, fields=[], stock_list=[], period='', start_time='',
                               end_time='', count=-1, **kwargs):
        """原价（不复权）行情，等价 get_market_data_ex 且 dividend_type 恒为原价。"""
        kwargs['dividend_type'] = ''
        return s.get_market_data_ex(fields=fields, stock_list=stock_list, period=period,
                                    start_time=start_time, end_time=end_time, count=count, **kwargs)

    def get_net_value(s, *a, **k):
        """当前总权益近似（策略滚动权益）；无交易前为初始资金。"""
        if getattr(s._r, 'equity', None):
            return s._r.equity[-1][1]
        return s._r.cash

    def get_back_test_index(s, *a, **k):
        """基准指数截至当前bar的收盘（等同复权后主图/指数处理，防未来函数）。"""
        code = (k.get('index_code') or (a[0] if a else '') or '000300.SH')
        b = s._r.bar_asof(code)
        if not b:
            raise NotImplementedError('缺少基准指数行情 %s' % code)
        return b[3]

    def get_sector(s, stock_code):
        """返回证券所属板块的一级板块名（来自板块快照反查）。"""
        when = int(str(s._r.snapshot_date()).replace('-', ''))
        for row in s._r.metadata.get('sectors', []):
            codes = row.get('codes') or []
            if stock_code in codes and int(str(row['asof_date']).replace('-', '')) <= when:
                return row.get('name')
        raise NotImplementedError('未在历史快照找到 %s 的板块' % stock_code)


# ---------------------------------------------------------------- 模块级全局(策略可直接调用)

def _make_globals(runner, C):
    g = {}

    def _passorder(opType, orderType, accountid, orderCode, prType, modelprice,
                   volume, *args):
        if len(args) == 1 and args[0] is C:
            strategyName, quickTrade, userOrderId = '', 0, ''
        elif len(args) == 4 and args[-1] is C:
            strategyName, quickTrade, userOrderId = args[:3]
        else:
            raise TypeError('passorder 需要末尾 ContextInfo；支持8参数或11参数形式')
        return C.passorder(opType, orderType, accountid, orderCode, prType,
                           modelprice, volume, strategyName, quickTrade, userOrderId)

    import logging
    lg = logging.getLogger('qmt_local')
    if not lg.handlers:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', '%H:%M:%S'))
        lg.addHandler(h)
    lg.setLevel(logging.INFO)

    class _Log(object):
        info = staticmethod(lambda *a, **k: lg.info(*a, **k))
        warning = staticmethod(lambda *a, **k: lg.warning(*a, **k))
        error = staticmethod(lambda *a, **k: lg.error(*a, **k))
        debug = staticmethod(lambda *a, **k: lg.debug(*a, **k))
        set_level = staticmethod(lambda *a, **k: None)

    g.update({'passorder': _passorder, 'log': _Log,
              'get_trade_detail_data': C.get_trade_detail_data,
              'get_market_data_ex': C.get_market_data_ex,
              'get_market_data': C.get_market_data,
              'get_market_data2': C.get_market_data2,
              'get_full_tick': C.get_full_tick,
              'subscribe_whole_quote': C.subscribe_whole_quote,
              'run_time': C.run_time,
              'timetag_to_datetime': C.timetag_to_datetime,
              'ContextInfo': LocalContextInfo})
    return g


# ---------------------------------------------------------------- 运行器

class Runner(object):
    def __init__(s, qmt_root, code, period, start, end, cash, fill_mode='next_open', bars_csv=None,
                 adjusted_csv=None, metadata_json=None, financial_csv=None):
        if period not in _SUPPORTED_PERIODS:
            raise NotImplementedError('不支持周期: %s (支持 %s)' % (period, _SUPPORTED_PERIODS))
        if fill_mode not in ('next_open', 'same_close'):
            raise ValueError('fill_mode 必须是next_open或same_close')
        if cash <= 0:
            raise ValueError('初始资金必须为正数')
        s.fill_mode = fill_mode
        s.pending = []
        s.qmt_root = qmt_root
        s.code = code
        s.period = period
        s.start, s.end = start, end
        s.cash = cash
        s.account = 'LOCAL_SIM'
        s.data = {}
        s.adjusted_views = {}
        s.metadata = json.loads(Path(metadata_json).read_text(encoding='utf-8')) if metadata_json else {}
        s.financial = None
        if financial_csv:
            import pandas as pd
            s.financial = pd.read_csv(financial_csv, dtype={'code': str})
            required = {'code', 'announce_date', 'report_date'}
            if not required.issubset(s.financial.columns):
                raise ValueError('财务CSV需code/announce_date/report_date')
            for name in ('announce_date', 'report_date'):
                s.financial[name] = pd.to_datetime(s.financial[name].astype(str)).dt.strftime('%Y%m%d').astype(int)
            if s.financial.duplicated(['code', 'announce_date', 'report_date']).any():
                raise ValueError('财务CSV重复键')
        if bars_csv:
            import pandas as pd
            frame = pd.read_csv(bars_csv, dtype={'code': str})
            needed = {'code', 'date', 'open', 'high', 'low', 'close', 'volume', 'amount'}
            if not needed.issubset(frame.columns):
                raise ValueError('CSV缺少字段: %s' % sorted(needed - set(frame.columns)))
            frame['date'] = pd.to_datetime(frame['date'].astype(str)).dt.strftime('%Y%m%d').astype(int)
            if frame.duplicated(['code', 'date']).any():
                raise ValueError('CSV存在重复代码日期')
            for name in ('open', 'high', 'low', 'close', 'volume', 'amount'):
                frame[name] = pd.to_numeric(frame[name], errors='raise')
            if frame[list(needed)].isna().any().any():
                raise ValueError('CSV存在缺失值')
            validate_ohlcv(frame)
            for symbol, group in frame.groupby('code'):
                group = group.sort_values('date')
                s.data[(symbol, '1d')] = (list(group[['open', 'high', 'low', 'close', 'volume', 'amount']].itertuples(index=False, name=None)), group.date.tolist())
        if adjusted_csv:
            import pandas as pd
            frame = pd.read_csv(adjusted_csv, dtype={'code': str})
            needed = {'code', 'date', 'asof_date', 'dividend_type',
                      'open', 'high', 'low', 'close', 'volume', 'amount'}
            if not needed.issubset(frame.columns):
                raise ValueError('复权CSV缺少字段: %s' % sorted(needed - set(frame.columns)))
            for field in ('date', 'asof_date'):
                frame[field] = pd.to_datetime(frame[field].astype(str)).dt.strftime('%Y%m%d').astype(int)
            if frame.duplicated(['code', 'date', 'asof_date', 'dividend_type']).any():
                raise ValueError('复权CSV包含重复键')
            if (frame.date > frame.asof_date).any():
                raise ValueError('复权快照包含时点之后的行情')
            for name in ('open', 'high', 'low', 'close', 'volume', 'amount'):
                frame[name] = pd.to_numeric(frame[name], errors='raise')
            if frame[list(needed)].isna().any().any():
                raise ValueError('复权CSV存在缺失值')
            validate_ohlcv(frame)
            for (symbol, mode, asof), group in frame.groupby(['code', 'dividend_type', 'asof_date']):
                group = group.sort_values('date')
                s.adjusted_views[(symbol, mode, int(asof))] = (
                    list(group[['open', 'high', 'low', 'close', 'volume', 'amount']].itertuples(index=False, name=None)),
                    group.date.tolist())
        s.timelist = []
        s.ledger = LocalLedger(cash)
        s.equity = []          # (date, 总资产)

    def snapshot_date(s):
        if hasattr(s, 'C') and s.C.barpos >= 0:
            return s.current_date()
        # 初始化尚未到第一根bar，不允许提前看到首日公告。
        day = dt.datetime.strptime(s.start, '%Y%m%d') - dt.timedelta(days=1)
        return int(day.strftime('%Y%m%d'))

    def metadata_asof(s, collection, key, value):
        when = s.snapshot_date()
        rows = [row for row in s.metadata.get(collection, [])
                if row.get(key) == value and int(str(row['asof_date']).replace('-', '')) <= when]
        if not rows:
            raise NotImplementedError('缺少历史快照: %s %s 截至%s' % (collection, value, when))
        return max(rows, key=lambda row: int(str(row['asof_date']).replace('-', '')))

    def adjusted_bars(s, code, mode, start='', end=''):
        if mode not in ('front', 'back', 'front_ratio', 'back_ratio'):
            raise ValueError('未知复权类型: %s' % mode)
        when = s.current_date()
        # floor lookup: 取最大 asof_date<=when 的快照(截至回测日的最近已知复权视图, 防未来函数)
        cands = sorted(a for (c, m, a) in s.adjusted_views if c == code and m == mode)
        if not cands or cands[0] > when:
            raise NotImplementedError('缺少历史时点复权快照 %s %s 截至%s；不能以原始价替代' % (code, mode, when))
        use_asof = cands[bisect_right(cands, when) - 1]
        bars, times = s.adjusted_views[(code, mode, use_asof)]
        lo = int(str(start).replace('-', '')[:8]) if start else 0
        hi = min(when, int(str(end).replace('-', '')[:8])) if end else when
        pairs = [(bar, date) for bar, date in zip(bars, times) if lo <= date <= hi]
        return [p[0] for p in pairs], [p[1] for p in pairs]

    def load_bars(s, code, period, start='', end=''):
        key = (code, period)
        if key not in s.data:
            path = _dat_path(s.qmt_root, code, period or s.period)
            if not path:
                raise FileNotFoundError('缺少本地行情文件: %s %s；请提供缓存或CSV' % (code, period))
            s.data[key] = read_any_dat(path)
        bars, times = s.data[key]   # times 一律为毫秒 epoch timetag(日线锚定16:00, 分钟为bar真实时刻)
        # 兼容转换器透传的 '0'/''/非日期下限: 只有像真实%Y%m%d%H%M%S 才做截取
        lo = hi = None
        if start and str(start).strip() not in ('0', '') and len(str(start)) >= 8:
            try:
                lo = int(dt.datetime.strptime(str(start)[:8], '%Y%m%d').replace(tzinfo=CN_TZ).timestamp() * 1000)
            except ValueError:
                lo = None
        if end and str(end).strip() not in ('0', '') and len(str(end)) >= 8:
            try:
                hi = int(dt.datetime.strptime(str(end)[:8], '%Y%m%d').replace(tzinfo=CN_TZ).timestamp() * 1000
                         + 86400000) - 1
            except ValueError:
                hi = None
        if lo is not None or hi is not None:
            pairs = [(b, t) for b, t in zip(bars, times)
                     if (lo is None or t >= lo) and (hi is None or t <= hi)]
            return [p[0] for p in pairs], [p[1] for p in pairs]
        return bars, times

    def current_date(s):
        if not hasattr(s, 'C') or s.C.barpos < 0:
            raise RuntimeError('初始化阶段没有当前历史K线')
        return int(dt.datetime.fromtimestamp(s.timelist[s.C.barpos] / 1000, CN_TZ).strftime('%Y%m%d'))

    def _day_of_ms(s, ms):
        return int(dt.datetime.fromtimestamp(ms / 1000, CN_TZ).strftime('%Y%m%d'))

    def bar_asof(s, code, exact=False):
        bars, times = s.load_bars(code, s.period)
        when = s.current_date()
        if s.period in _DAY_PERIODS:
            # 日线: 按"同一交易日"匹配; exact=True 要求该日存在bar
            days = [s._day_of_ms(t) for t in times]
            pos = bisect_right(days, when) - 1
            if pos < 0 or (exact and days[pos] != when):
                return None
            return bars[pos]
        # 分钟: exact=True 匹配当前bar时间戳; False 取当前时刻<=的最后bar
        cur = s.timelist[s.C.barpos]
        pos = bisect_right(times, cur) - 1
        if pos < 0:
            return None
        if exact and times[pos] != cur:
            return None
        return bars[pos]

    def do_passorder(s, opType, orderType, accountid, orderCode, prType,
                     modelprice, volume, strategy_name='', remark=''):
        if int(opType) not in (23, 24) or int(orderType) != 1101:
            raise NotImplementedError('目前仅支持股票/ETF 23买、24卖、1101数量委托')
        if int(prType) not in (5, 11, 14):
            raise NotImplementedError('未知报价类型: %s' % prType)
        if float(volume) != int(volume) or volume <= 0:
            raise ValueError('委托数量必须为正整数')
        if int(opType) == 23 and int(volume) % 100:
            raise ValueError('当前普通股票/ETF买入数量必须为100的整数倍')
        if int(prType) == 11 and float(modelprice) <= 0:
            raise ValueError('限价委托价格必须为正数')
        order = Order(m_strOrderSysID='O%06d' % (len(s.ledger.orders) + 1),
                      m_strInstrumentID=orderCode.split('.')[0],
                      m_strExchangeID=orderCode.split('.')[-1],
                      m_strStockID=orderCode, m_nOffsetFlag=int(opType),
                      m_nOrderVolume=int(volume), m_nVolumeTraded=0,
                      m_nOrderStatus=50, m_strRemark=remark,
                      m_strStrategyName=strategy_name, m_strAccountID=str(accountid),
                      m_dLimitPrice=float(modelprice), price_type=int(prType),
                      submitted=s.current_date(), reason='pending')
        s.ledger.orders.append(order)
        if s.fill_mode == 'next_open':
            s.pending.append(order)
        else:
            s._execute_order(order)

    def _execute_order(s, order):
        orderCode, volume = order.m_strStockID, order.m_nOrderVolume
        bar = s.bar_asof(orderCode, exact=True)
        if bar is None:
            order.m_nOrderStatus, order.reason = 57, '当日无可成交行情'
            return
        when = s.current_date()
        is_buy = order.m_nOffsetFlag == 23
        price = bar[0] if s.fill_mode == 'next_open' else bar[3]
        if order.price_type == 11:
            limit = order.m_dLimitPrice
            if (is_buy and bar[2] > limit) or (not is_buy and bar[1] < limit):
                order.m_nOrderStatus, order.reason = 54, '限价当日未触及，按日有效撤销'
                return
            price = min(price, limit) if is_buy else max(price, limit)
        if bar[4] <= 0:
            order.m_nOrderStatus, order.reason = 57, '当日无成交量'
            return
        deal_id, err = s.ledger.submit(orderCode, is_buy, int(volume), price, when)
        if err:
            order.m_nOrderStatus, order.reason = 57, err
            print('[本地运行器] 委托被拒 %s %s x%d @%.2f : %s'
                  % ('买入' if is_buy else '卖出', orderCode, volume, price, err))
        else:
            order.m_nOrderStatus, order.reason = 56, 'filled'
            order.m_nVolumeTraded = int(volume)
            s.ledger.deals[-1].m_strOrderSysID = order.m_strOrderSysID
            s.ledger.deals[-1].m_strRemark = order.m_strRemark
            s.ledger.deals[-1].m_strStrategyName = order.m_strStrategyName
            print('[本地运行器] 成交 %s %s x%d @%.2f (%s)'
                  % ('买入' if is_buy else '卖出', orderCode, volume, price, deal_id))

    def match_pending(s):
        queued, s.pending = s.pending, []
        for order in queued:
            if order.submitted < s.current_date():
                s._execute_order(order)
            else:
                s.pending.append(order)

    def ledger_query(s, datatype):
        dt_ = datatype.lower()
        L = s.ledger
        if dt_ == 'account':
            mv = L.market_value({c: (s.bar_asof(c) or (0,)*6)[3]
                                 for c in L.positions})
            nav = L.cash + mv
            return [Order(m_strAccountID=s.account, m_dBalance=nav,
                          m_dAvailable=L.cash, m_dNav=nav,
                          m_dPositionProfit=mv - sum(p['vol'] * p['cost'] for p in L.positions.values()),
                          m_dCloseProfit=L.realized_profit,
                          m_dInstrumentValue=mv, m_dInitBalance=L.init_cash,
                          m_strStatus='正常')]
        if dt_ == 'order':
            return list(L.orders)
        if dt_ == 'deal':
            return list(L.deals)
        if dt_ == 'position':
            out = []
            px = {c: (s.bar_asof(c) or (0,) * 6)[3] for c in L.positions}
            for code, p in L.positions.items():
                instrument, _, exchange = code.partition('.')
                out.append(Order(m_strStockID=code, m_strInstrumentID=instrument,
                                 m_strExchangeID=exchange, m_nVolume=p['vol'],
                                 m_nCanUseVolume=p['vol'] - p.get('bought', {}).get(s.current_date(), 0),
                                 m_dOpenPrice=p['cost'],
                                 m_dInstrumentValue=p['vol'] * px.get(code, p['cost']),
                                 m_dPositionProfit=p['vol'] * (px.get(code, p['cost']) - p['cost'])))
            return out
        raise NotImplementedError('未支持的交易查询类型: %s' % datatype)

    def run(s, strategy_path):
        # 加载策略(自动识别编码)
        with open(strategy_path, 'rb') as f:
            enc = tokenize.detect_encoding(f.readline)[0]
        with open(strategy_path, encoding=enc, errors='strict') as source:
            src = source.read()

        bars, times = s.load_bars(s.code, s.period, s.start, s.end)
        if not bars:
            raise ValueError('没有主图历史数据: %s %s %s~%s' % (s.code, s.period, s.start, s.end))
        # 毫秒timetag(load_bars/read_any_dat 已归一化成 ms)，与客户端口径一致
        s.timelist = times

        C = LocalContextInfo(s)
        s.C = C
        ns = _make_globals(s, C)
        code_obj = compile(src, strategy_path, 'exec')
        exec(code_obj, ns)

        init = ns.get('init')
        handlebar = ns.get('handlebar')
        if not handlebar:
            raise ValueError('策略缺少 handlebar(C)')

        print('=' * 62)
        print('  本地回测  %s  %s  %s ~ %s  初始资金 %.0f'
              % (s.code, s.period, s.start, s.end, s.cash))
        print('  K线数: %d   策略: %s' % (len(bars), os.path.basename(strategy_path)))
        print('=' * 62)

        if init:
            try:
                init(C)
            except Exception:
                print('[init异常]')
                traceback.print_exc()
                raise

        for i in range(len(bars)):
            C.barpos = i
            s.match_pending()
            try:
                handlebar(C)
            except Exception:
                print('[handlebar异常 @ %s]' % times[i])
                traceback.print_exc()
                raise
            # 逐bar估值
            mv = 0.0
            for c, p in s.ledger.positions.items():
                cb = s.bar_asof(c)
                if cb:
                    px = cb[3]
                    mv += p['vol'] * px
            s.equity.append((times[i], s.ledger.cash + mv))
            C.lastrunbarpos = i

        s.report(C, ns)
        return s.result_dict()

    def result_dict(s):
        return {'fill_mode': s.fill_mode, 'status': 'completed',
                'initial_cash': s.cash, 'equity': s.equity,
                'orders': [vars(order) for order in s.ledger.orders],
                'trades': s.ledger.trades, 'cash': s.ledger.cash,
                'positions': s.ledger.positions,
                'limitations': ['复权查询需提供对应历史时点快照，撮合使用原始价', 'T+1保守模型，未区分T+0品种',
                                '不含涨跌停/排队/部分成交/异步回报，不等价于终端撮合']}

    def report(s, C, ns):
        L = s.ledger
        stop = ns.get('stop')
        if stop:
            try:
                stop(C)
            except Exception:
                raise
        if not s.equity:
            print('[本地运行器] 无权益序列(未产生交易且未估值)')
            return
        navs = [e[1] for e in s.equity]
        n = len(navs)
        total_ret = navs[-1] / s.cash - 1
        # 年化公式与客户端一致: pow(净值, 252/持有K线数) - 1
        annual = pow(navs[-1] / s.cash, 252.0 / n) - 1 if n else 0
        peak, mdd = s.cash, 0.0
        for v in navs:
            peak = max(peak, v)
            if peak > 0:
                mdd = min(mdd, v / peak - 1)
        wins = [t for t in L.trades]
        print('')
        print('=' * 62)
        print('  回测报告')
        print('-' * 62)
        print('  区间        : %s ~ %s (%d根K线)' % (
            dt.datetime.fromtimestamp(s.equity[0][0] / 1000, CN_TZ).strftime('%Y-%m-%d'),
            dt.datetime.fromtimestamp(s.equity[-1][0] / 1000, CN_TZ).strftime('%Y-%m-%d'), n))
        print('  期末资产    : %.2f  (初始 %.2f)' % (navs[-1], s.cash))
        print('  区间收益    : %+.2f%%' % (total_ret * 100))
        print('  年化收益    : %+.2f%%   [pow(净值, 252/%d) - 1]' % (annual * 100, n))
        print('  最大回撤    : %.2f%%' % (mdd * 100))
        print('  成交笔数    : %d  (买 %d / 卖 %d)'
              % (len(wins), sum(1 for t in wins if t['op'] == 'buy'),
                 sum(1 for t in wins if t['op'] == 'sell')))
        print('  剩余持仓    : %s' % (L.positions or '无'))
        print('  画图输出    : %s' % (list(C.result.keys()) or '无'))
        print('=' * 62)


# ---------------------------------------------------------------- 入口

def analyze_strategy(source):
    """静态提示不是可运行性证明；动态调用和第三方模块仍需实际验证。"""
    tree = ast.parse(source)
    calls = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id in ('C', 'ContextInfo'):
                calls.add(node.func.attr)
    unsupported_methods = {'run_time', 'subscribe_quote', 'subscribe_whole_quote', 'unsubscribe_quote'}
    unsupported = sorted(name for name in calls if name in unsupported_methods or
                         not callable(getattr(LocalContextInfo, name, None)))
    return {'context_calls': sorted(calls), 'unimplemented_context_calls': unsupported,
            'note': '静态扫描仅识别C/ContextInfo直接方法调用；不保证动态调用和参数兼容'}

def main():
    ap = argparse.ArgumentParser(description='大QMT内置策略本地验证运行器')
    ap.add_argument('strategy', help='策略文件路径 (.py)')
    ap.add_argument('--code', default='000300.SH', help='主图品种, 如 000300.SH')
    ap.add_argument('--period', default='1d', choices=_SUPPORTED_PERIODS,
                    help='周期: 1m/5m/15m/30m/60m/1d 等（分钟DAT格式已实测验证）')
    ap.add_argument('--start', default='20240101')
    ap.add_argument('--end', default='20991231')
    ap.add_argument('--cash', type=float, default=1000000)
    ap.add_argument('--qmt-root', default=r'D:\国金QMT交易端模拟')
    ap.add_argument('--fill-mode', choices=['next_open', 'same_close'], default='next_open')
    ap.add_argument('--report', help='保存JSON审计报告')
    ap.add_argument('--bars-csv', help='标准行情CSV：code,date,open,high,low,close,volume,amount')
    ap.add_argument('--adjusted-csv', help='带asof_date、dividend_type的历史时点复权行情CSV')
    ap.add_argument('--metadata-json', help='带asof_date的历史板块及证券详情快照')
    ap.add_argument('--financial-csv', help='带公告日期的财务截面数据')
    ap.add_argument('--source-type', choices=['qmt', 'joinquant'], default='qmt')
    ap.add_argument('--account', default='LOCAL_SIM', help='聚宽转换输出的模拟账号')
    ap.add_argument('--check-only', action='store_true', help='仅语法和静态API预检，不运行策略')
    a = ap.parse_args()

    if not os.path.isfile(a.strategy):
        print('策略文件不存在:', a.strategy)
        sys.exit(1)
    inputs = [a.strategy, a.bars_csv, a.adjusted_csv, a.metadata_json, a.financial_csv]
    if a.report and Path(a.report).resolve() in {Path(path).resolve() for path in inputs if path}:
        ap.error('报告不能覆盖策略或输入数据')
    with tokenize.open(a.strategy) as source_file:
        source = source_file.read()
    conversion_report = None
    if a.source_type == 'joinquant':
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'code_converter'))
        from converters.jq_to_daqmt import JQToDaQmtConverter
        converter = JQToDaQmtConverter(verbose=False, account_id=a.account)
        source = converter.convert(source)
        conversion_report = converter.conversion_report
    compile(source, str(a.strategy), 'exec')
    analysis = analyze_strategy(source)
    if a.check_only:
        result = {'status': 'preflight_only', 'analysis': analysis, 'conversion': conversion_report}
    else:
        with tempfile.TemporaryDirectory(prefix='easyxt_qmt_validate_') as folder:
            strategy = Path(folder) / 'strategy.py'
            # Preserve a consistent encoding cookie regardless of original input.
            source = __import__('re').sub(r'(?m)^(\s*#.*?coding[:=]\s*)[-\w.]+', r'\1utf-8', source, count=1)
            strategy.write_text(source, encoding='utf-8')
            try:
                result = Runner(a.qmt_root, a.code, a.period, a.start, a.end, a.cash, a.fill_mode,
                                a.bars_csv, a.adjusted_csv, a.metadata_json, a.financial_csv).run(strategy)
            except Exception as exc:
                if a.report:
                    Path(a.report).write_text(json.dumps(
                        {'status': 'failed', 'error_type': type(exc).__name__, 'error': str(exc),
                         'traceback': traceback.format_exc(), 'analysis': analysis,
                         'conversion': conversion_report}, ensure_ascii=False, indent=2), encoding='utf-8')
                raise
        result['analysis'], result['conversion'] = analysis, conversion_report
    if a.report:
        result['config'] = {'strategy': str(Path(a.strategy).resolve()),
                            'source_sha256': hashlib.sha256(Path(a.strategy).read_bytes()).hexdigest(),
                            'source_type': a.source_type, 'code': a.code, 'period': a.period,
                            'start': a.start, 'end': a.end, 'fill_mode': a.fill_mode}
        Path(a.report).write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    if a.check_only:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
