"""Inventory the user-supplied Desktop archive; verify copies byte for byte."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('/Users/quantaria/Desktop/聚宽策略')
ARCHIVE = ROOT / 'code_converter/策略原版归档/桌面聚宽策略_20261016'


def main():
    records = []
    for path in sorted(SOURCE.rglob('*')):
        if not path.is_file():
            continue
        relative = path.relative_to(SOURCE)
        raw = path.read_bytes()
        copied = ARCHIVE / relative
        if not copied.exists() or copied.read_bytes() != raw:
            raise AssertionError('归档缺失或字节不一致: ' + str(relative))
        record = {'path': str(relative), 'bytes': len(raw),
                  'sha256': hashlib.sha256(raw).hexdigest()}
        if path.suffix.lower() == '.txt':
            for encoding in ('utf-8-sig', 'gb18030'):
                try:
                    text = raw.decode(encoding)
                    record['encoding'] = encoding
                    break
                except UnicodeDecodeError:
                    text = None
            if text:
                record['lines'] = len(text.splitlines())
                try:
                    tree = ast.parse(text)
                    record['syntax'] = 'passed'
                    calls = {node.func.id for node in ast.walk(tree)
                             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
                    record['data_apis'] = sorted(calls & {
                        'get_price', 'attribute_history', 'history', 'get_bars',
                        'get_current_data', 'get_fundamentals', 'get_factor_values',
                        'get_all_securities', 'get_index_stocks', 'get_extras'})
                except SyntaxError as exc:
                    record['syntax'] = 'needs_extraction_or_repair'
                    record['syntax_error'] = str(exc)
        records.append(record)
    target = ARCHIVE.parent / '桌面聚宽策略_20261016_清单.json'
    target.write_text(json.dumps({'source': str(SOURCE), 'archive': str(ARCHIVE),
                                 'count': len(records), 'files': records},
                                ensure_ascii=False, indent=2), encoding='utf-8')
    candidates = [record for record in records if record.get('syntax') == 'passed'
                  and record.get('lines', 9999) < 160
                  and not set(record.get('data_apis', [])) & {
                      'get_current_data', 'get_fundamentals', 'get_factor_values',
                      'get_all_securities', 'get_extras', 'get_index_stocks'}]
    print('文件字节校验通过:', len(records))
    for record in candidates:
        print(record['lines'], record['path'], record.get('data_apis'))
    print('清单:', target)


if __name__ == '__main__':
    main()
