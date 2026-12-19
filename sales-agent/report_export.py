import base64
import io
from html import escape

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import markdown


def chart_image(result):
    rows = result.get('rows')
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        return None
    if all({'label', 'base', 'current'} <= r.keys() for r in rows):
        kind = 'compare'
        labels = [r['label'] for r in rows]
    elif all({'month', 'value'} <= r.keys() for r in rows):
        kind = 'line'
        labels = [r['month'] for r in rows]
    elif all({'label', 'value'} <= r.keys() for r in rows):
        kind = 'bar'
        labels = [r['label'] for r in rows]
    else:
        return None
    available = {f.name for f in font_manager.fontManager.ttflist}
    font = next((f for f in ['Microsoft YaHei', 'SimHei', 'Noto Sans CJK SC', 'Arial Unicode MS'] if f in available), 'DejaVu Sans')
    with plt.rc_context({'font.family': font, 'axes.unicode_minus': False}):
        fig, ax = plt.subplots(figsize=(9, 4.5))
        try:
            x = list(range(len(labels)))
            if kind == 'compare':
                ax.bar([i - 0.2 for i in x], [r['base'] for r in rows], width=0.4, label='基期')
                ax.bar([i + 0.2 for i in x], [r['current'] for r in rows], width=0.4, label='本期')
                ax.legend()
            elif kind == 'line':
                ax.plot(x, [r['value'] for r in rows], marker='o')
            else:
                ax.bar(x, [r['value'] for r in rows])
            ax.set_xticks(x, labels, rotation=35 if len(labels) > 5 else 0)
            ax.set_title(str(result.get('metric', '数据分析')))
            fig.tight_layout()
            buf = io.BytesIO()
            fig.savefig(buf, format='png', dpi=140, bbox_inches='tight')
            return base64.b64encode(buf.getvalue()).decode('ascii')
        finally:
            plt.close(fig)


def build_report(messages, quality, row_count, column_count, duplicate_rows, include_evidence=False):
    parts = ['<h1>数据分析报告</h1>',
             f'<p>数据行数 {row_count}，字段数 {column_count}，完全重复行数 {duplicate_rows}</p>',
             '<h2>数据质量</h2><ul>']
    for row in quality.to_dict('records'):
        parts.append(f"<li>{escape(str(row['字段']))}，缺失 {row['缺失数']}，唯一值 {row['唯一值数']}</li>")
    parts.append('</ul><h2>分析对话</h2>')
    seen = set()
    for item in messages:
        label = '问题' if item['role'] == 'user' else '分析结果'
        parts.append(f'<h3>{label}</h3>')
        # 转义原始 HTML，避免报告中执行模型输出的 HTML。
        parts.append(markdown.markdown(escape(item['content']), extensions=['tables', 'fenced_code']))
        if item['role'] != 'assistant':
            continue
        if include_evidence:
            from evidence import evidence_claims
            claims = evidence_claims(item.get('trace', []))
            if not claims.empty:
                parts.append('<h4>计算证据摘要</h4><ul>')
                for row in claims.to_dict('records'):
                    parts.append(f"<li>{escape(row['结论'])}（{escape(row['覆盖范围'])}）</li>")
                parts.append('</ul>')
        for entry in item.get('trace', []):
            result = entry.get('result', {})
            if not isinstance(result, dict):
                continue
            import json
            signature = json.dumps([result.get('metric'), result.get('group'), result.get('rows')], ensure_ascii=False, sort_keys=True)
            if signature in seen:
                continue
            image = chart_image(result)
            if image:
                seen.add(signature)
                title = escape(str(result.get('metric', '分析图表')))
                args = entry.get('arguments', {})
                def describe(filters):
                    return '，'.join(f"{f.get('column')} {f.get('operator')} {f.get('value')}" for f in filters) or '全部数据'
                scope = describe(args.get('filters', []))
                if 'base_filters' in args:
                    scope = '基期 ' + describe(args['base_filters']) + '；本期 ' + describe(args.get('current_filters', []))
                caption = escape(scope)
                parts.append(f'<figure><img alt="{title}" src="data:image/png;base64,{image}"><figcaption>{title} · {caption}</figcaption></figure>')
    return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>body{font-family:Arial,"Microsoft YaHei",sans-serif;max-width:960px;margin:32px auto;line-height:1.6;padding:0 16px}img{max-width:100%}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:6px}figure{margin:20px 0}</style></head><body>' + ''.join(parts) + '</body></html>'





