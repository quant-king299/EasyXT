# -*- coding: utf-8 -*-
"""QMT 本地化一键流程：聚宽/大QMT策略 → 转换 → 本地回测验证 → 报告。
解决"每次生成代码还要复制进 QMT 跑，很麻烦"的痛点：
  本地先把逻辑跑通、看报告没问题，再复制进 QMT 实盘/正式环境。

用法示例:
  # 聚宽策略 -> 转换 -> 本地日线回测 -> 报告
  python qmt_local_flow.py 聚宽策略.py --source-type joinquant --account 123456

  # 已是 QMT 策略 -> 直接用本地 1m 数据验证
  python qmt_local_flow.py 我的QMT策略.py --period 1m --code 000300.SH --start 20260309

  # 只转换不运行（拿到转换后的策略文件）
  python qmt_local_flow.py 聚宽策略.py --source-type joinquant --convert-only -o out.py

退出码: 0=回测完成(无论盈亏), 2=策略有错误/未通过。
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER = HERE / 'qmt_local_runner.py'


def main():
    ap = argparse.ArgumentParser(description='QMT 本地化一键流程（转换+本地回测验证）')
    ap.add_argument('strategy', help='聚宽或大QMT策略 .py')
    ap.add_argument('--source-type', choices=['qmt', 'joinquant'], default='qmt')
    ap.add_argument('--account', default='LOCAL_SIM', help='聚宽转换的模拟账号')
    ap.add_argument('--convert-only', action='store_true', help='只做转换、输出文件，不运行')
    ap.add_argument('-o', '--output', help='convert-only 时输出的策略文件')
    ap.add_argument('--preview', action='store_true', help='转换后先打印策略前若干行再运行')
    # runner 参数透传
    ap.add_argument('--code', default='000300.SH')
    ap.add_argument('--period', default='1d',
                    choices=['1m', '5m', '15m', '30m', '60m', '1h', '1d', '1w'])
    ap.add_argument('--start', default='20240101')
    ap.add_argument('--end', default='20991231')
    ap.add_argument('--cash', type=float, default=1000000)
    ap.add_argument('--qmt-root', default=r'D:\国金QMT交易端模拟')
    ap.add_argument('--fill-mode', choices=['next_open', 'same_close'], default='next_open')
    ap.add_argument('--report', help='保存 JSON 报告')
    ap.add_argument('--bars-csv')
    ap.add_argument('--adjusted-csv')
    ap.add_argument('--metadata-json')
    ap.add_argument('--financial-csv')
    a = ap.parse_args()

    if not os.path.isfile(a.strategy):
        print('策略文件不存在:', a.strategy)
        sys.exit(2)

    # 转换阶段（聚宽 -> 大QMT）
    converted_path = a.strategy
    if a.source_type == 'joinquant':
        sys.path.insert(0, str(HERE / 'code_converter'))
        from converters.jq_to_daqmt import JQToDaQmtConverter
        src = Path(a.strategy).read_text(encoding='utf-8', errors='replace')
        conv = JQToDaQmtConverter(verbose=False, account_id=a.account)
        converted = conv.convert(src)
        # 归一化：保证写出的文件字节与其 #coding 声明一致，避免 tokenize.open 按 cookie 误读
        import re
        converted = re.sub(r'(?mi)^(\s*#.*?coding\s*[:=]\s*)[-\w.]+', r'\1utf-8', converted, count=1)
        if a.convert_only:
            out = Path(a.output) if a.output else HERE / ('converted_' + Path(a.strategy).name)
            out.write_text(converted, encoding='utf-8')
            print('转换完成 ->', out)
            sys.exit(0)
        with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False, encoding='utf-8') as f:
            f.write(converted)
            converted_path = f.name
        if a.preview:
            print('--- 转换结果预览 ---')
            print('\n'.join(converted.splitlines()[:30]))
            print('--- 预览结束 ---')

    # 运行阶段：交给 qmt_local_runner
    # 注意 source_type：wrapper 已自行完成 聚宽->大QMT 转换，传给 runner 的必须已是 QMT 格式（qmt），
    # 否则 runner 会二次转换，反而报错。
    runner_source_type = 'qmt'
    cmd = [sys.executable, str(RUNNER), converted_path,
           '--code', a.code, '--period', a.period, '--start', a.start, '--end', a.end,
           '--cash', str(a.cash), '--qmt-root', a.qmt_root, '--fill-mode', a.fill_mode,
           '--source-type', runner_source_type, '--account', a.account]
    for opt, val in (('--report', a.report), ('--bars-csv', a.bars_csv),
                     ('--adjusted-csv', a.adjusted_csv), ('--metadata-json', a.metadata_json),
                     ('--financial-csv', a.financial_csv)):
        if val:
            cmd += [opt, val]
    import subprocess
    r = subprocess.run(cmd)
    if r.returncode != 0:
        print('\n[本地验证失败 exit=%d] 修复后再复制进 QMT。' % r.returncode)
        sys.exit(2)
    print('\n[本地验证通过] 逻辑已在本机数据上跑通，可复制进 QMT 正式运行。')


if __name__ == '__main__':
    main()
