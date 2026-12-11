import datetime as dt
import pytest
from qmt_local_runner import Runner, LocalContextInfo, _make_globals, CN_TZ


def runner():
    r = Runner('', '510300.SH', '1d', '20240102', '20240105', 100000, 'same_close')
    r.data[('510300.SH', '1d')] = (
        [(10, 11, 9, 10, 10000, 100000), (12, 13, 11, 12, 10000, 120000)],
        [20240102, 20240105])
    r.data[('159915.SZ', '1d')] = (
        [(20, 21, 19, 20, 10000, 200000), (30, 31, 29, 30, 10000, 300000)],
        [20240102, 20240104])
    r.timelist = [int(dt.datetime.strptime(str(d), '%Y%m%d').replace(tzinfo=CN_TZ).timestamp()*1000)
                  for d in (20240102, 20240105)]
    r.C = LocalContextInfo(r)
    r.C.barpos = 0
    return r


def test_buy_direction_and_11_argument_call():
    r = runner()
    g = _make_globals(r, r.C)
    g['passorder'](23, 1101, 'LOCAL_SIM', '510300.SH', 5, -1, 100, 'test', 0, 'buy', r.C)
    assert r.ledger.positions['510300.SH']['vol'] == 100
    assert r.ledger.trades[-1]['op'] == 'buy'


def test_history_and_tick_do_not_see_last_record():
    r = runner()
    data = r.C.get_market_data_ex(fields=['close'], stock_code=['510300.SH'])
    assert list(data['510300.SH']['close']) == [10]
    assert r.C.get_full_tick(['510300.SH'])['510300.SH']['lastPrice'] == 10


def test_market_value_is_asof_not_end_of_backtest():
    r = runner()
    r.do_passorder(23, 1101, 'LOCAL_SIM', '510300.SH', 5, -1, 100)
    account = r.ledger_query('account')[0]
    assert account.m_dInstrumentValue == 1000


def test_multisymbol_no_stale_bar_trade():
    r = runner()
    r.C.barpos = 1
    assert r.bar_asof('159915.SZ')[3] == 30
    r.do_passorder(23, 1101, 'LOCAL_SIM', '159915.SZ', 5, -1, 100)
    assert r.ledger.orders[-1].m_nOrderStatus == 57


def test_no_cache_poison_from_first_query_range():
    r = runner()
    assert len(r.load_bars('510300.SH', '1d', '20240105', '20240105')[0]) == 1
    assert len(r.load_bars('510300.SH', '1d')[0]) == 2


def test_unsupported_semantics_are_not_silently_accepted():
    r = runner()
    with pytest.raises(NotImplementedError):
        r.C.run_time('task', '1d', '20240102')
    with pytest.raises(NotImplementedError):
        r.do_passorder(0, 1101, 'LOCAL_SIM', '510300.SH', 5, -1, 100)
    with pytest.raises(NotImplementedError):
        r.C.get_market_data_ex(['close'], ['510300.SH'], dividend_type='front')


def test_etf_no_stamp_tax():
    r = runner()
    r.do_passorder(23, 1101, 'LOCAL_SIM', '510300.SH', 5, -1, 100)
    r.C.barpos = 1
    r.do_passorder(24, 1101, 'LOCAL_SIM', '510300.SH', 5, -1, 100)
    assert r.ledger.trades[-1]['tax'] == 0


def test_initialization_cannot_see_end_of_backtest():
    r = runner()
    r.C.barpos = -1
    assert r.C.get_market_data_ex(['close'], ['510300.SH'])['510300.SH'].empty
    assert r.C.get_bar_timetag() is None


def test_pending_orders_execute_only_next_bar():
    r = runner()
    r.fill_mode = 'next_open'
    r.do_passorder(23, 1101, 'LOCAL_SIM', '510300.SH', 5, -1, 100)
    assert not r.ledger.positions
    r.match_pending()
    assert not r.ledger.positions
    r.C.barpos = 1
    r.match_pending()
    assert r.ledger.trades[-1]['price'] == 12
    assert r.ledger.orders[-1].m_nOrderStatus == 56


def test_t_plus_one_rejection_and_order_audit():
    r = runner()
    r.do_passorder(23, 1101, 'LOCAL_SIM', '510300.SH', 5, -1, 100)
    r.do_passorder(24, 1101, 'LOCAL_SIM', '510300.SH', 5, -1, 100)
    assert r.ledger.orders[-1].m_nOrderStatus == 57
    assert 'T+1' in r.ledger.orders[-1].reason
    assert r.ledger_query('position')[0].m_nCanUseVolume == 0


def test_limit_order_uses_better_price_or_expires():
    r = runner()
    r.do_passorder(23, 1101, 'LOCAL_SIM', '510300.SH', 11, 12, 100)
    assert r.ledger.trades[-1]['price'] == 10
    r.do_passorder(23, 1101, 'LOCAL_SIM', '510300.SH', 11, 8, 100)
    assert r.ledger.orders[-1].m_nOrderStatus == 54


def test_joinquant_converted_strategy_runs_end_to_end(tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'code_converter'))
    from converters.jq_to_daqmt import JQToDaQmtConverter
    source = '''
def initialize(context):
    log.info('initialized')

def handle_data(context, data):
    order('510300.XSHG', 100)
'''
    generated = JQToDaQmtConverter(verbose=False).convert(source)
    strategy = tmp_path / 'converted.py'
    strategy.write_text(generated, encoding='gbk')
    r = runner()
    bars, dates = r.data[('510300.SH', '1d')]
    for when in dates:
        pairs = [(bar, date) for bar, date in zip(bars, dates) if date <= when]
        r.adjusted_views[('510300.SH', 'front', when)] = (
            [tuple(value * .5 if index < 4 else value for index, value in enumerate(p[0]))
             for p in pairs], [p[1] for p in pairs])
    r.fill_mode = 'next_open'
    result = r.run(strategy)
    assert result['status'] == 'completed'
    assert len(r.ledger.orders) == 2
    assert len(r.ledger.trades) == 1
    assert r.ledger.trades[0]['price'] == 12


def test_adjustment_snapshot_must_match_current_day():
    r = runner()
    r.adjusted_views[('510300.SH', 'front', 20240105)] = r.data[('510300.SH', '1d')]
    with pytest.raises(NotImplementedError, match='历史时点'):
        r.C.get_market_data_ex(['close'], ['510300.SH'], dividend_type='front')


def test_exported_snapshots_load_and_execute(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / 'strategies/qmt_local_export_snapshots.py'
    spec = importlib.util.spec_from_file_location('export_snapshot_test', path)
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    exporter.OUTPUT_ROOT = str(tmp_path)
    exporter.CODES = ['510300.SH']
    exporter.timetag_to_datetime = lambda tag, fmt: '20240102'
    r = runner()
    r.adjusted_views[('510300.SH', 'front', 20240102)] = (
        [r.data[('510300.SH', '1d')][0][0]], [20240102])
    exporter.init(r.C)
    exporter.handlebar(r.C)
    exporter.handlebar(r.C)
    folder = Path(exporter._STATE['folder'])
    loaded = Runner('', '510300.SH', '1d', '20240102', '20240102', 100000,
                    bars_csv=folder / 'raw.csv', adjusted_csv=folder / 'adjusted.csv')
    loaded.timelist = r.timelist[:1]
    loaded.C = LocalContextInfo(loaded)
    loaded.C.barpos = 0
    assert loaded.adjusted_bars('510300.SH', 'front')[1] == [20240102]
    assert loaded.load_bars('510300.SH', '1d')[0][0][3] == 10


def test_metadata_does_not_read_future_snapshot():
    r = runner()
    r.metadata = {'sectors': [
        {'name': 'ETF', 'asof_date': '2024-01-01', 'codes': ['510300.SH']},
        {'name': 'ETF', 'asof_date': '2024-01-05', 'codes': ['159915.SZ']}]}
    assert r.C.get_stock_list_in_sector('ETF') == ['510300.SH']
    r.C.barpos = 1
    assert r.C.get_stock_list_in_sector('ETF') == ['159915.SZ']


def test_financial_uses_announcement_date_not_report_date():
    import pandas as pd
    r = runner()
    r.financial = pd.DataFrame([
        {'code': '510300.SH', 'report_date': 20230930, 'announce_date': 20231030, 'INCOME.profit': 1},
        {'code': '510300.SH', 'report_date': 20231231, 'announce_date': 20240401, 'INCOME.profit': 2}])
    result = r.C.get_financial_data(['INCOME.profit'], ['510300.SH'], '20240102', '20240102')
    assert result['profit'] == 1
    with pytest.raises(NotImplementedError):
        r.C.get_financial_data(['INCOME.profit'], ['510300.SH'], '20240102', '20240102', 'report_time')


def test_one_command_joinquant_conversion_and_run(tmp_path, monkeypatch):
    import json
    import sys
    import pandas as pd
    import qmt_local_runner
    source = tmp_path / 'jq.py'
    source.write_text("def initialize(context):\n    pass\n\ndef handle_data(context, data):\n    order('510300.XSHG', 100)\n", encoding='utf-8')
    r = runner()
    bars, dates = r.data[('510300.SH', '1d')]
    frame = pd.DataFrame(bars, columns=['open', 'high', 'low', 'close', 'volume', 'amount'])
    frame['code'], frame['date'] = '510300.SH', dates
    raw, adjusted, report = tmp_path / 'raw.csv', tmp_path / 'adjusted.csv', tmp_path / 'report.json'
    frame.to_csv(raw, index=False)
    snapshots = []
    for when in dates:
        part = frame[frame.date <= when].copy()
        part['asof_date'], part['dividend_type'] = when, 'front'
        snapshots.append(part)
    pd.concat(snapshots).to_csv(adjusted, index=False)
    monkeypatch.setattr(sys, 'argv', ['runner', str(source), '--source-type', 'joinquant',
                        '--bars-csv', str(raw), '--adjusted-csv', str(adjusted),
                        '--code', '510300.SH', '--start', '20240102', '--end', '20240105',
                        '--report', str(report)])
    qmt_local_runner.main()
    result = json.loads(report.read_text())
    assert result['status'] == 'completed'
    assert len(result['trades']) == 1
    assert result['conversion'] is not None


def test_preflight_reports_missing_api_without_running():
    from qmt_local_runner import analyze_strategy
    report = analyze_strategy('def handlebar(C):\n    C.nonexistent()\n    C.run_time("x")\n')
    assert report['unimplemented_context_calls'] == ['nonexistent', 'run_time']


def test_legacy_market_data_shapes_and_universe():
    r = runner()
    assert r.C.get_market_data(['close'], stock_code=['510300.SH']) == 10
    values = r.C.get_market_data(['close', 'open'], ['510300.SH'])
    assert list(values.index) == ['close', 'open']
    r.C.set_universe(['510300.SH'])
    assert r.C.get_history_data(2, '1d', 'close') == {'510300.SH': [10]}


def test_market_calendar_uses_main_data_and_is_date_filtered():
    r = runner()
    assert r.C.get_trading_dates('SH', '20240101', '20240104') == [20240102]


def test_bad_ohlcv_is_rejected():
    import pandas as pd
    from qmt_local_runner import validate_ohlcv
    frame = pd.DataFrame([{'open': 10., 'high': 9., 'low': 8., 'close': 10., 'volume': 1., 'amount': 10.}])
    with pytest.raises(ValueError, match='OHLC'):
        validate_ohlcv(frame)
    frame.loc[0, 'high'] = float('inf')
    with pytest.raises(ValueError, match='非有限'):
        validate_ohlcv(frame)


def test_joinquant_raw_price_aliases_without_tushare(monkeypatch):
    import ast
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'code_converter'))
    from converters.jq_to_daqmt import JQToDaQmtConverter
    source = (Path(__file__).resolve().parents[1] /
              'code_converter/转换输入/新样本_双均线_聚宽.py').read_text(encoding='utf-8')
    output = JQToDaQmtConverter(verbose=False).convert(source)
    for node in ast.walk(ast.parse(output)):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            assert 'tushare' not in ast.dump(node).lower()
    assert 'TOKEN =' not in output
    scope = {}
    exec(compile(output, '<raw_price>', 'exec'), scope)
    r = runner()
    scope['gvar']._ctx = r.C
    data = scope['_get_price']('510300.SH', count=2, frequency='daily',
                               end_date='20240102', fq=None, fields=['close'])
    assert list(data['close']) == [10]


@pytest.mark.parametrize('label', ['双均线', '布林突破', 'ETF动量择时'])
def test_restricted_live_init_never_uses_files_or_network(label, monkeypatch):
    import builtins
    import os
    import socket
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'code_converter'))
    from converters.jq_to_daqmt import JQToDaQmtConverter
    source = (Path(__file__).resolve().parents[1] /
              ('code_converter/转换输入/新样本_%s_聚宽.py' % label)).read_text(encoding='utf-8')
    output = JQToDaQmtConverter(verbose=False, account_id='LOCAL_SIM').convert(source)
    compiled = compile(output, '<restricted_live>', 'exec')
    r = runner()
    r.C.do_back_test = False
    timers = []
    r.C.run_time = lambda *args: timers.append(args)
    scope = _make_globals(r, r.C)
    def forbidden(*args, **kwargs):
        raise AssertionError('FileIO/network must never be used')
    with monkeypatch.context() as blocked:
        blocked.setattr(builtins, 'open', forbidden)
        blocked.setattr(os, 'makedirs', forbidden)
        blocked.setattr(os.path, 'exists', forbidden)
        blocked.setattr(socket, 'socket', forbidden)
        exec(compiled, scope)
        scope['init'](r.C)
        scope['log_info']('测试纯控制台日志')
        scope['save_strategy_position']()
    assert timers
    assert not r.ledger.orders
    assert scope['gvar'].position_file is None


def test_restricted_converter_rejects_network_data_substitution(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'code_converter'))
    from converters.jq_to_daqmt import JQToDaQmtConverter
    with pytest.raises(ValueError, match='禁止网络'):
        JQToDaQmtConverter(verbose=False).convert(
            'def initialize(context):\n    stocks = get_all_securities()\n')
