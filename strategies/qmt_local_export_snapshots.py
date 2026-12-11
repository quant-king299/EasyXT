#encoding:utf-8
"""在大QMT日线回测中一次性导出本地验证快照；不下单。

先修改OUTPUT_ROOT、CODES、LOOKBACK，再选择所需回测日期。
生成独立子目录，不覆盖已有快照。仅写出终端接口实际返回的数据。
"""
import csv
import datetime
import json
import os
import uuid

OUTPUT_ROOT = r'C:\Users\wukun\Desktop\EasyXT\data\qmt_local_exports'
CODES = ['510300.SH', '159915.SZ']
LOOKBACK = 260
MODES = ['front']
FIELDS = ['open', 'high', 'low', 'close', 'volume', 'amount']
_STATE = {}


def init(C):
    folder = os.path.join(OUTPUT_ROOT, datetime.datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8])
    os.makedirs(folder)
    _STATE.clear()
    _STATE.update(folder=folder, seen=set(), days=set())
    with open(os.path.join(folder, 'raw.csv'), 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerow(['code', 'date'] + FIELDS)
    with open(os.path.join(folder, 'adjusted.csv'), 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerow(['code', 'date', 'asof_date', 'dividend_type'] + FIELDS)
    with open(os.path.join(folder, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump({'codes': CODES, 'lookback': LOOKBACK, 'modes': MODES,
                   'source': 'QMT ContextInfo historical-bar queries',
                   'note': 'asof_date记录查询事件时点；复权算法实际历史可见性仍需核对终端版本'}, f, ensure_ascii=False, indent=2)
    print('[快照导出] 输出目录：' + folder)


def _rows(C, mode, day):
    data = C.get_market_data_ex(fields=FIELDS, stock_code=CODES, period='1d',
                               end_time=day + '235959', count=LOOKBACK,
                               dividend_type=mode, fill_data=False)
    for code, frame in data.items():
        for stamp, row in frame.iterrows():
            date = str(stamp).replace('-', '').replace(' ', '')[:8]
            if len(date) != 8 or not date.isdigit():
                raise ValueError('无法识别行情日期：%s' % stamp)
            if date > day:
                raise ValueError('接口返回未来数据：%s %s' % (code, date))
            values = [float(row[field]) for field in FIELDS]
            if not all(value == value and abs(value) != float('inf') for value in values):
                raise ValueError('行情存在无效数值：%s %s' % (code, date))
            yield code, date, values


def handlebar(C):
    if not C.do_back_test:
        raise RuntimeError('此导出器仅用于日线历史回测，不允许实盘运行')
    day = timetag_to_datetime(C.get_bar_timetag(C.barpos), '%Y%m%d')
    if day in _STATE['days']:
        return
    folder = _STATE['folder']
    with open(os.path.join(folder, 'raw.csv'), 'a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        for code, date, values in _rows(C, 'none', day):
            if (code, date) not in _STATE['seen']:
                writer.writerow([code, date] + values)
                _STATE['seen'].add((code, date))
    with open(os.path.join(folder, 'adjusted.csv'), 'a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        for mode in MODES:
            for code, date, values in _rows(C, mode, day):
                writer.writerow([code, date, day, mode] + values)
    _STATE['days'].add(day)
    print('[快照导出] %s 完成，累计%d日' % (day, len(_STATE['days'])))
