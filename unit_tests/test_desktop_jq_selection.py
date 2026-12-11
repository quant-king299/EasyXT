"""Contract tests for the actual archived sources, never newly invented strategies."""
import ast
import datetime as dt
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('desktop_jq_convert', ROOT / 'tools/convert_desktop_jq_selection.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class NativeContext:
    do_back_test = True
    start = '20240318093000'
    barpos = -1
    now = dt.datetime(2024, 3, 18, 9, 30)

    def set_account(self, account):
        self.account = account

    def get_bar_timetag(self, position):
        return 1

    def get_trading_dates(self, market, start, end, count):
        return pd.bdate_range(start, end).strftime('%Y%m%d').tolist()

    def get_market_data_ex(self, **kwargs):
        end = pd.to_datetime(kwargs['end_time'])
        dates = pd.bdate_range(end=end.normalize(), periods=kwargs['count'])
        frame = pd.DataFrame({field: [10 + i * .01 for i in range(len(dates))]
                              for field in kwargs['fields']}, index=dates)
        return {kwargs['stock_code'][0]: frame}


def load(index):
    relative = builder.SELECTED[index][0]
    source, raw = builder.read_source(builder.ARCHIVE / relative)
    template = (ROOT / 'code_converter/converters/jq_native_validation_runtime.py.template').read_text()
    output = builder.render_runtime(template, source, index)
    context, orders = NativeContext(), []
    def query(account, account_type, kind):
        if kind == 'ACCOUNT':
            return [SimpleNamespace(m_dAvailable=100000., m_dBalance=100000.)]
        return []
    scope = {'get_trade_detail_data': query,
             'passorder': lambda *args: orders.append(args),
             'timetag_to_datetime': lambda tag, fmt: context.now.strftime(fmt)}
    exec(compile(output, '<actual_source>', 'exec'), scope)
    scope['BACKTEST_START'] = '2024-03-18 00:00:00'
    scope['BACKTEST_END'] = '2024-03-19 00:00:00'
    scope['AUTO_DOWNLOAD_HISTORY'] = False
    scope['_download_today'] = lambda: dt.datetime(2024, 3, 19)
    return source, output, context, scope, orders


@pytest.mark.parametrize('index', [0, 1, 2])
def test_original_functions_are_identical_and_callbacks_execute(index):
    source, output, context, scope, orders = load(index)
    original = builder.function_contracts(source)
    generated = builder.function_contracts(output)
    assert all(generated[name] == contract for name, contract in original.items())
    scope['init'](context)
    context.barpos = 0
    scope['handlebar'](context)
    assert scope['g'].__dict__
    for node in ast.walk(ast.parse(output)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {'open', 'eval', 'exec'}


def test_amount_order_keeps_original_full_cash_instead_of_100_shares():
    _, _, context, scope, orders = load(0)
    scope['init'](context)
    scope['order_value']('510310.XSHG', 100000.)
    assert orders[-1][0:4] == (23, 1102, 'LOCAL_SIM', '510310.SH')
    assert orders[-1][6] == 100000.


def test_actual_llt_seeds_previous_history_at_initialization():
    _, _, context, scope, orders = load(1)
    scope['init'](context)
    assert len(scope['g'].LLT) == 2
    assert scope['g'].alpha == .05
    context.barpos = 0
    scope['handlebar'](context)
    assert len(scope['g'].LLT) == 3


def test_daily_schedule_deduplicates_but_uses_original_times():
    _, _, context, scope, orders = load(0)
    scope['init'](context)
    assert [target for function, target in scope['_SCHEDULE']] == ['09:00:00', '09:30:00', '15:00:00']
    context.barpos = 0
    scope['handlebar'](context)
    fired = set(scope['_FIRED'])
    scope['handlebar'](context)
    assert scope['_FIRED'] == fired
    context.now = dt.datetime(2024, 3, 18, 15, 0)
    scope['handlebar'](context)
    assert len(scope['_FIRED']) == 3


def test_live_mode_is_not_silently_enabled():
    _, _, context, scope, orders = load(0)
    context.do_back_test = False
    with pytest.raises(RuntimeError, match='回测'):
        scope['init'](context)


def test_callback_progress_and_blocking_call_boundaries(capsys):
    _, _, context, scope, _ = load(0)
    scope['init'](context)
    context.barpos = 0
    scope['handlebar'](context)
    output = capsys.readouterr().out
    for marker in ('[回测配置]', '[K线驱动]', '[日历请求]', '[日历返回]',
                   '[行情请求]', '[行情返回]', '[调度完成]'):
        assert marker in output


def test_market_failure_is_reported_not_swallowed(capsys):
    _, _, context, scope, _ = load(0)
    scope['init'](context)
    def fail(**kwargs):
        raise RuntimeError('native history unavailable')
    context.get_market_data_ex = fail
    context.barpos = 0
    with pytest.raises(RuntimeError, match='native history unavailable'):
        scope['handlebar'](context)
    output = capsys.readouterr().out
    assert '[行情请求]' in output
    assert '[调度异常]' in output
    assert '[行情返回]' not in output


def test_code_dates_override_client_and_out_of_range_never_trades():
    _, _, context, scope, orders = load(0)
    scope['init'](context)
    assert context.start == scope['BACKTEST_START']
    assert context.end == scope['BACKTEST_END']
    context.now = dt.datetime(2026, 3, 9, 9, 30)
    with pytest.raises(RuntimeError, match='回测区间不一致'):
        scope['handlebar'](context)
    assert not orders
    assert not scope['_FIRED']


def test_reversed_code_dates_are_rejected():
    _, _, context, scope, _ = load(0)
    scope['BACKTEST_END'] = scope['BACKTEST_START']
    with pytest.raises(ValueError, match='结束时间'):
        scope['init'](context)


def test_bounded_native_download_before_first_callback():
    _, _, context, scope, orders = load(0)
    downloads = []
    scope['AUTO_DOWNLOAD_HISTORY'] = True
    scope['download_history_data'] = lambda *args: downloads.append(args)
    scope['_history_status'] = lambda *args: (len(downloads) == 2, 'ready after download')
    scope['init'](context)
    assert downloads == [
        ('510310.SH', '1m', '20240318000000', '20240319000000'),
        ('510310.SH', '1d', '20231119000000', '20240319000000')]
    assert not orders


def test_missing_native_downloader_is_explicit():
    _, _, context, scope, _ = load(0)
    scope['AUTO_DOWNLOAD_HISTORY'] = True
    with pytest.raises(RuntimeError, match='未提供内置download_history_data'):
        scope['init'](context)


def test_download_failure_is_not_claimed_as_success(capsys):
    _, _, context, scope, _ = load(0)
    scope['AUTO_DOWNLOAD_HISTORY'] = True
    scope['_history_status'] = lambda *args: (False, 'missing')
    def fail(*args):
        raise RuntimeError('download denied')
    scope['download_history_data'] = fail
    with pytest.raises(RuntimeError, match='download denied'):
        scope['init'](context)
    output = capsys.readouterr().out
    assert '[补数异常]' in output
    assert '[补数调用返回]' not in output


def test_waits_for_local_data_before_strategy_initializes(capsys):
    _, _, context, scope, _ = load(0)
    ticks = [0.]
    sleeps = []
    scope['_clock'] = SimpleNamespace(perf_counter=lambda: ticks[0],
        sleep=lambda value: (sleeps.append(value), ticks.__setitem__(0, ticks[0] + value)))
    scope['AUTO_DOWNLOAD_HISTORY'] = True
    scope['download_history_data'] = lambda *args: None
    scope['_history_status'] = lambda *args: (bool(sleeps), 'data pending')
    scope['init'](context)
    assert sleeps == [2]
    output = capsys.readouterr().out
    assert output.index('[等待补数]') < output.index('[数据准备完成]') < output.index('初始函数开始')


def test_timeout_does_not_initialize_or_trade():
    _, _, context, scope, orders = load(0)
    ticks = [0.]
    scope['_clock'] = SimpleNamespace(perf_counter=lambda: ticks[0],
        sleep=lambda value: ticks.__setitem__(0, ticks[0] + value))
    scope['AUTO_DOWNLOAD_HISTORY'] = True
    scope['HISTORY_WAIT_SECONDS'] = 3
    scope['download_history_data'] = lambda *args: None
    scope['_history_status'] = lambda *args: (False, 'no local bars')
    with pytest.raises(RuntimeError, match='等待历史数据超时'):
        scope['init'](context)
    assert not scope['_SCHEDULE']
    assert not orders


def test_local_verifier_rejects_wrong_dates_and_partial_minutes():
    _, _, context, scope, _ = load(0)
    scope['init'](context)
    def read(**kwargs):
        return {'510310.SH': pd.DataFrame({'close': [4.]}, index=['20260309093000'])}
    context.get_market_data_ex = read
    args = ('510310.SH', '1m', 0, dt.datetime(2024, 3, 18), dt.datetime(2024, 3, 19))
    assert not scope['_history_status'](*args)[0]
    context.get_market_data_ex = lambda **kwargs: {'510310.SH': pd.DataFrame(
        {'close': [4.]}, index=['20240318093000'])}
    assert not scope['_history_status'](*args)[0]


def test_legacy_pandas_without_series_to_numpy(monkeypatch):
    def unsupported(*args, **kwargs):
        raise AttributeError('legacy pandas: no to_numpy')
    monkeypatch.setattr(pd.Series, 'to_numpy', unsupported)
    _, _, context, scope, _ = load(0)
    scope['init'](context)
    dates = pd.bdate_range(end='2024-03-18', periods=85)
    context.get_market_data_ex = lambda **kwargs: {'510310.SH': pd.DataFrame(
        {'close': [4.] * len(dates)}, index=dates)}
    assert scope['_history_status']('510310.SH', '1d', 120,
        dt.datetime(2024, 3, 18), dt.datetime(2024, 3, 19))[0]
    history = scope['attribute_history']('510310.SH', 10, fields=['close'], df=False)
    assert isinstance(history['close'], __import__('numpy').ndarray)


@pytest.mark.parametrize('period', ['1m', '5m'])
def test_old_missing_minutes_fail_before_any_download_or_wait(period):
    _, _, context, scope, orders = load(0)
    downloads = []
    scope['AUTO_DOWNLOAD_HISTORY'] = True
    scope['_download_today'] = lambda: dt.datetime(2026, 10, 16)
    scope['HISTORY_REQUIREMENTS'] = [('510310.SH', '1d', 120), ('510310.SH', period, 0)]
    scope['_history_status'] = lambda *args: (False, 'missing')
    scope['download_history_data'] = lambda *args: downloads.append(args)
    scope['_clock'] = SimpleNamespace(sleep=lambda value: pytest.fail('must not wait'))
    with pytest.raises(RuntimeError, match='不下载、不等待'):
        scope['init'](context)
    assert not downloads and not orders and not scope['_SCHEDULE']


def test_old_local_history_passes_without_downloader():
    _, _, context, scope, _ = load(0)
    scope['AUTO_DOWNLOAD_HISTORY'] = True
    scope['_download_today'] = lambda: dt.datetime(2026, 10, 16)
    scope['_history_status'] = lambda *args: (True, 'old local ready')
    scope['init'](context)
    assert len(scope['_SCHEDULE']) == 3


def test_daily_only_history_has_no_minute_retention_limit():
    _, _, context, scope, _ = load(0)
    downloads = []
    scope['AUTO_DOWNLOAD_HISTORY'] = True
    scope['HISTORY_REQUIREMENTS'] = [('510310.SH', '1d', 120)]
    scope['_download_today'] = lambda: dt.datetime(2026, 10, 16)
    scope['_history_status'] = lambda *args: (bool(downloads), 'daily')
    scope['download_history_data'] = lambda *args: downloads.append(args)
    scope['init'](context)
    assert len(downloads) == 1 and downloads[0][1] == '1d'
