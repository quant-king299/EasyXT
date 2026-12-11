"""Generate traceable native-QMT validation files, keeping original functions intact."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'code_converter/策略原版归档/桌面聚宽策略_20261016'
OUTPUT = ROOT / 'code_converter/大QMT代码/桌面真实策略_首批'
SELECTED = [
    ('聚宽年度策略/2022年度精选策略/72.年化15.48%，盈亏比3.818的双均线策略.txt',
     '01_原版双均线5与60', '510310.SH', '分钟回测；盘前、开盘、收盘后原调度；金叉用全部可用现金，死叉清仓'),
    ('聚宽年度策略/2022年度精选策略/49.LLT低延迟趋势线择时交易初探.txt',
     '02_原版LLT低延迟趋势线', '510300.SH', '日线回测；alpha=0.05，斜率阈值0.995/1.005；买入目标为原策略可用现金，卖出清仓'),
    ('聚宽年度策略/2023年度精选策略/17.20行代码8年胜率100%躲过了牛年第一场大跌.txt',
     '03_原版32日信号股债切换', '000001.SH', '分钟回测；开盘执行；保留32日信号、510300/511010及先卖后买原代码顺序'),
]

# 预热自然日为交易日需求留出周末/长假余量，不是改写原指标窗口。
HISTORY_PLANS = [
    [('510310.SH', '1m', 0), ('510310.SH', '1d', 120)],
    [('510300.SH', '1d', 40)],
    [('000001.SH', '1m', 0), ('000001.SH', '1d', 80),
     ('510300.SH', '1m', 0), ('511010.SH', '1m', 0)],
]


def render_runtime(runtime, source, index):
    return runtime.replace('__ORIGINAL_SOURCE__', strip_jq_imports(source)).replace(
        '__HISTORY_REQUIREMENTS__', repr(HISTORY_PLANS[index]))


def read_source(path):
    raw = path.read_bytes()
    for encoding in ('utf-8-sig', 'gb18030'):
        try:
            return raw.decode(encoding), raw
        except UnicodeDecodeError:
            pass
    raise ValueError('源文件编码不可识别：' + str(path))


def strip_jq_imports(source):
    lines = source.splitlines(True)
    tree = ast.parse(source)
    for node in sorted(tree.body, key=lambda item: item.lineno, reverse=True):
        if isinstance(node, ast.ImportFrom) and node.module == 'jqdata':
            lines[node.lineno - 1:node.end_lineno] = ['# 原jqdata导入由上方QMT适配层替代\n']
    return ''.join(lines)


def function_contracts(source):
    return {node.name: ast.dump(node, include_attributes=False)
            for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)}


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    runtime = (ROOT / 'code_converter/converters/jq_native_validation_runtime.py.template').read_text(encoding='utf-8')
    records = []
    for index, (relative, name, main_code, notes) in enumerate(SELECTED):
        source, raw = read_source(ARCHIVE / relative)
        cleaned = strip_jq_imports(source)
        if function_contracts(source) != function_contracts(cleaned):
            raise AssertionError('不得改写原策略函数体')
        generated = render_runtime(runtime, source, index)
        target = OUTPUT / (name + '_大QMT.txt')
        digest = hashlib.sha256(raw).hexdigest()
        generated = generated.replace('#encoding:gbk', '#encoding:gbk\n# 原文件: ' + relative + '\n# 原文件SHA256: ' + digest, 1)
        payload = generated.encode('gbk')
        compile(payload, str(target), 'exec')
        generated_functions = function_contracts(generated)
        for fname, contract in function_contracts(source).items():
            if generated_functions[fname] != contract:
                raise AssertionError('生成代码中的原函数被更改：' + fname)
        target.write_bytes(payload)
        records.append({'source_relative': relative, 'source_sha256': digest,
                        'generated': target.name, 'main_code': main_code, 'usage': notes,
                        'original_function_bodies': 'AST identical',
                        'status': 'compiled; original-function AST verified; client verification required'})
    (OUTPUT / '来源与转换清单.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# 桌面聚宽策略：真实原版首批迁移', '',
             '来源：Mac桌面“聚宽策略”，全部816个文件已逐字节归档并生成SHA256清单。',
             '以下三份来自原合集，不是新编样本；原策略函数体与生成文件逐一AST比较，完全一致。', '',
             '| 文件 | 主图建议 | 原仓位/执行逻辑 |', '| --- | --- | --- |']
    for record in records:
        lines.append('| %s | %s | %s |' % (record['generated'], record['main_code'], record['usage']))
    lines += ['', '## 使用前必须核对', '',
              '- 只提供QMT历史回测验证版，明确禁止实盘/模拟实盘下单。',
              '- 无Tushare、文件持仓或外部网络依赖。',
              '- 未改为固定100股；order_value的金额直接传给原生1102金额委托。',
              '- 原证券保持不变，尤其第一份是510310而不是510300。',
              '- 前复权、历史预热、资金、手续费及滑点需与原策略一致；费用原参数在初始化日志显示，须在QMT回测界面设置。',
              '- 适配层不复刻客户端撮合，不能保证收益一致；先卖后买时资金刷新可能不同，第三份应重点对照。',
              '- 分钟回测按首根不早于目标时刻的K线执行调度，若主图首根为09:31而原目标为09:30，日志会显示差异；不能视为精确时点等价。',
              '- 第二份LLT初始化需要回测开始前10根历史；其余需至少60/32根历史。缺数据明确报错，不填假行情。',
              '- 文件名中的收益/胜率来自原文件标题，不是本次验证结果或承诺。',
              '- 日期在代码顶部BACKTEST_START/BACKTEST_END设置，默认2026-03-10至2026-04-10；init内写入ContextInfo.start/end，覆盖界面日期。周期仍在界面选择。默认区间为本次验证选定，并非随时间自动滚动。',
              '- K线若不在代码配置区间内明确报错，禁止继续执行交易；不会把2026年的行情伪装为2021年。',
              '- AUTO_DOWNLOAD_HISTORY默认开启，先做本地预检，已通过的证券/周期跳过补数；缺失才调用内置download_history_data。没有导入xtquant或外部网络库。',
              '- 按用户当前终端能力，MINUTE_DOWNLOAD_LOOKBACK_DAYS默认365，起点按电脑当前日期减365天计算，仅约束1m/5m下载，不限制已有旧本地数据，也不限制日线。不是所有券商的通用限制。',
              '- 任何未通过验收的分钟窗口若跨出补数范围，全体预检后立即停止，避免先下载其他数据再空等；不自动裁剪日期或改用日线。需要其他回测区间时修改代码顶部日期。',
              '- 为兼容旧终端采用四参数下载，不保证逐洞增量；已有区间可能重复请求，但不会无范围下载。日线预热留周末长假余量，第一份120自然日、第二份40、第三份80。',
              '- 下载后每2秒轮询本地窗口，默认最多等120秒（HISTORY_WAIT_SECONDS可调）。只读取subscribe=False/fill_data=False的本地原始数据，检查有效日期、首尾覆盖、日线预热，以及已出现分钟交易日不少于240根。',
              '- 此验收不是逐根完整性证明：没有官方交易日历对照，不能保证中间没有整日缺口；首尾留10个自然日节假日余量，仅适用于本批A股/ETF全天回测。超时则不初始化策略、不执行交易。原生接口本身若阻塞，Python轮询超时不能中断它。',
              '- 后续仍保留缺行情/预热不足/日期错位报错。客户端若未刷新主图，需要下载后重新回测；等待本地数据不能强制重建客户端已经加载的K线序列。券商权限或服务端历史不足也可能导致补数失败。',
              '- 已通过生成、语法、原函数一致性检查及22项模拟上下文适配测试（含旧分钟数据拦截、本地旧数据放行和禁用Series.to_numpy的兼容用例）；未经目标客户端回测，不声称收益一致。',
              '- 控制台输出回测配置、逐日K线驱动、日历/行情请求与返回、调度完成和异常；最后一条只有请求没有返回时，可定位尚未返回的原生接口。',
              '- 第三份保留原Series整数索引写法，在新版pandas会提示弃用警告；未擅自改写原信号公式。',
              '', '原始文件保留于code_converter/策略原版归档/桌面聚宽策略_20261016。']
    (OUTPUT / '使用说明与原逻辑对照.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps(records, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
