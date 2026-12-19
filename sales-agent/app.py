from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from evidence import show_evidence
from agent import prepare_data, detect_types, convert_data, profile, run_agent

st.set_page_config(page_title='通用数据分析 Agent', layout='wide')
st.title('通用数据分析 Agent')
st.caption('上传 CSV 或 Excel，确认字段类型后开始分析。')
upload = st.file_uploader('选择数据文件', type=['csv', 'xlsx'])
encoding = st.selectbox('CSV 编码', ['自动识别', 'utf-8-sig', 'gb18030', 'cp1252', 'latin1'])
try:
    if upload is None:
        raw = pd.read_csv(Path(__file__).with_name('sample.csv'))
    elif upload.name.lower().endswith('.xlsx'):
        raw = pd.read_excel(upload)
    else:
        from io import BytesIO
        content = upload.getvalue()
        candidates = ['utf-8-sig', 'gb18030', 'cp1252', 'latin1'] if encoding == '自动识别' else [encoding]
        for candidate in candidates:
            try:
                decoded = content.decode(candidate)
            except UnicodeDecodeError:
                continue
            raw = pd.read_csv(BytesIO(decoded.encode('utf-8')))
            st.caption(f'使用编码 {candidate}')
            break
        else:
            raise ValueError('无法使用所选编码读取，请尝试其他编码')
    raw = prepare_data(raw)
except (ValueError, UnicodeError, OSError, ImportError) as exc:
    st.error(f'无法读取文件：{exc}')
    st.stop()

detected = detect_types(raw)
st.subheader('字段类型')
st.caption('自动识别可能有误。可手动修改类型，转换失败的日期和数值会作为缺失值处理。')
types = {}
for col, kind in detected.items():
    types[col] = st.selectbox(f'{col}', ['数值', '日期', '类别', '文本'],
                              index=['数值', '日期', '类别', '文本'].index(kind))
df = convert_data(raw, types)
st.write(f'共 {len(df)} 行，{len(df.columns)} 列')
st.dataframe(pd.DataFrame(profile(df, types)['columns']), use_container_width=True)
with st.expander('查看数据'):
    st.dataframe(df, use_container_width=True)

st.subheader('数据质量')
quality = pd.DataFrame({
    '字段': df.columns,
    '缺失数': [int(df[c].isna().sum()) for c in df],
    '缺失率': [f'{df[c].isna().mean():.1%}' for c in df],
    '唯一值数': [int(df[c].nunique()) for c in df]
})
duplicate_rows = int(df.duplicated().sum())
st.caption(f'完全重复行数：{duplicate_rows}。重复行可能是合法订单，需结合业务判断。')
st.dataframe(quality, use_container_width=True)

nums = [c for c, t in types.items() if t == '数值']
dates = [c for c, t in types.items() if t == '日期']
if nums:
    st.subheader('数据预览图表')
    metric = st.selectbox('数值列', nums)
    if dates:
        date = st.selectbox('日期列', dates)
        trend = df.dropna(subset=[date, metric]).groupby(df[date].dt.to_period('M'))[metric].sum().reset_index()
        trend[date] = trend[date].astype(str)
        if not trend.empty:
            st.plotly_chart(px.line(trend, x=date, y=metric, markers=True, title='月度汇总'), key='preview_trend')
    else:
        valid = df.dropna(subset=[metric])
        if not valid.empty:
            st.plotly_chart(px.histogram(valid, x=metric, title='数值分布'), key='preview_distribution')

def show_charts(trace, chart_key):
    import json

    charts = []
    seen = set()
    for entry in trace:
        result = entry.get('result', {})
        rows = result.get('rows')
        if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
            continue
        table = pd.DataFrame.from_records(rows)
        kind = ('compare' if {'label', 'base', 'current'}.issubset(table.columns) else
                'line' if {'month', 'value'}.issubset(table.columns) else
                'bar' if {'label', 'value'}.issubset(table.columns) else None)
        if kind is None:
            continue
        signature = json.dumps([kind, result.get('metric'), result.get('group'),
                                result.get('operation'), rows], ensure_ascii=False, sort_keys=True)
        if signature in seen:
            continue
        seen.add(signature)
        filters = entry.get('arguments', {}).get('filters', [])
        scope = '，'.join(f"{f.get('column')} {f.get('operator')} {f.get('value')}" for f in filters) or '全部数据'
        if kind == 'compare':
            args = entry.get('arguments', {})
            def describe(items):
                return '，'.join(f"{f.get('column')} {f.get('operator')} {f.get('value')}" for f in items) or '全部数据'
            scope = f"基期：{describe(args.get('base_filters', []))}；本期：{describe(args.get('current_filters', []))}"
        title = ' · '.join(str(result[k]) for k in ['metric', 'group', 'operation'] if k in result)
        charts.append((kind, table, title, scope))

    if not charts:
        return
    selected = 0
    if len(charts) > 1:
        selected = st.selectbox(
            '选择查看图表', range(len(charts)), key=chart_key,
            format_func=lambda i: f"{i + 1}. {charts[i][2]} | {charts[i][3]}"
        )
    kind, table, title, scope = charts[selected]
    st.caption(f'数据范围：{scope}')
    if kind == 'compare':
        long = table.melt(id_vars='label', value_vars=['base', 'current'], var_name='时期', value_name='数值')
        st.plotly_chart(px.bar(long, x='label', y='数值', color='时期', barmode='group', title=title), key=f'{chart_key}_compare')
    elif kind == 'line':
        st.plotly_chart(px.line(table, x='month', y='value', markers=True, title=title), key=f'{chart_key}_line')
    else:
        st.plotly_chart(px.bar(table, x='label', y='value', title=title), key=f'{chart_key}_bar')


import hashlib
fingerprint = hashlib.sha256(pd.util.hash_pandas_object(raw, index=True).values.tobytes()
                             + repr(list(types.items())).encode()).hexdigest()
if st.session_state.get('data_hash') != fingerprint:
    st.session_state.messages = []
    st.session_state.data_hash = fingerprint
if st.button('清空对话'):
    st.session_state.messages = []
for message_index, item in enumerate(st.session_state.messages):
    with st.chat_message(item['role']):
        st.markdown(item['content'])
        if item.get('trace'):
            show_charts(item['trace'], f'chart_history_{message_index}')
            show_evidence(item['trace'], df, types)
        if item.get('trace'):
            with st.expander('工具调用记录'):
                st.json(item['trace'])

question = st.chat_input('例如：各类别的平均值是多少？')
if question:
    history = [{'role': m['role'], 'content': m['content']} for m in st.session_state.messages]
    with st.chat_message('user'):
        st.markdown(question)
    try:
        with st.status('正在分析', expanded=True) as status:
            def progress(stage, detail):
                status.write(f'{stage} · {detail}')
            answer, trace = run_agent(df, types, history, question, progress)
            status.update(label='分析完成', state='complete')
    except Exception as exc:
        st.error(f'分析失败：{exc}')
    else:
        st.session_state.messages.extend([{'role': 'user', 'content': question},
                                          {'role': 'assistant', 'content': answer, 'trace': trace}])
        with st.chat_message('assistant'):
            st.markdown(answer)
            show_charts(trace, f'chart_history_{len(st.session_state.messages) - 1}')
            show_evidence(trace, df, types)
            with st.expander('工具调用记录'):
                st.json(trace)











if st.session_state.messages:
    include_evidence = st.checkbox('报告附带计算证据摘要', value=False)
    text_report = ['# 数据分析报告',
                   f'数据行数 {len(df)}，字段数 {len(df.columns)}，完全重复行数 {duplicate_rows}',
                   '## 数据质量',
                   '\n'.join(f"- {row['字段']}：缺失 {row['缺失数']}，唯一值 {row['唯一值数']}"
                             for row in quality.to_dict('records')),
                   '## 分析对话']
    for item in st.session_state.messages:
        label = '问题' if item['role'] == 'user' else '分析结果'
        text_report.append(f"### {label}\n\n{item['content']}")
        if include_evidence and item.get('trace'):
            from evidence import evidence_claims
            claims = evidence_claims(item['trace'])
            if not claims.empty:
                text_report.append('#### 计算证据摘要')
                text_report.extend(f"- {r['结论']}（{r['覆盖范围']}）" for r in claims.to_dict('records'))
    st.download_button('下载纯文字报告', '\n\n'.join(text_report),
                       file_name='analysis_report.md', mime='text/markdown')

    from report_export import build_report

    html_report = build_report(st.session_state.messages, quality, len(df), len(df.columns), duplicate_rows, include_evidence=include_evidence)
    st.download_button('下载含图片的 HTML 报告', html_report,
                       file_name='analysis_report.html', mime='text/html')









