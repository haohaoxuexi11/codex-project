import math

import pandas as pd


def evidence_tables(trace, df, types):
    from agent import filter_data

    tables, checks = [], []
    for index, entry in enumerate(trace, 1):
        tool = entry.get('tool')
        if tool not in ['compare_groups', 'compare_cross', 'calculate_change']:
            continue
        result = entry.get('result', {})
        args = entry.get('arguments', {})
        if not isinstance(result, dict) or 'error' in result:
            continue
        metric = args.get('metric')
        if metric not in types or types[metric] != '数值':
            continue
        if tool == 'calculate_change':
            rows = [{'对象': '整体', '基期': result.get('base_sum'), '本期': result.get('current_sum'),
                     '变化额': result.get('change'), '增长率(%)': result.get('change_pct')}]
        else:
            rows = [{'对象': r.get('label'), '基期': r.get('base'), '本期': r.get('current'),
                     '变化额': r.get('change'), '增长率(%)': r.get('change_pct'),
                     '贡献率(%)': r.get('contribution_pct')} for r in result.get('rows', [])]
        if rows:
            tables.append((f'工具 {index} · {tool} · {metric}', pd.DataFrame(rows)))
        try:
            base = filter_data(df, types, args['base_filters'])[metric].dropna()
            current = filter_data(df, types, args['current_filters'])[metric].dropna()
            if tool == 'calculate_change':
                for label, source, reported in [('基期', base, result.get('base_sum')),
                                                ('本期', current, result.get('current_sum'))]:
                    expected = float(source.sum()) if len(source) else None
                    ok = (expected is None and reported is None) or (
                        expected is not None and reported is not None and math.isclose(expected, reported, rel_tol=1e-7, abs_tol=1e-6))
                    checks.append({'工具': index, '核对项': label + '总额', '结果': '一致' if ok else '不一致'})
            else:
                # 重算完整分组，避免工具只返回前30组导致汇总遗漏。
                groups = args.get('groups') if tool == 'compare_cross' else [args['group']]
                b = base = filter_data(df, types, args['base_filters'])
                c = current = filter_data(df, types, args['current_filters'])
                bs = b.groupby(groups)[metric].sum(min_count=1).rename('base')
                cs = c.groupby(groups)[metric].sum(min_count=1).rename('current')
                paired = pd.concat([bs, cs], axis=1).dropna()
                expected = float((paired['current'] - paired['base']).sum()) if len(paired) else None
                raw_base = base[metric].dropna()
                raw_current = current[metric].dropna()
                if len(raw_base) and len(raw_current):
                    raw_change = float(raw_current.sum() - raw_base.sum())
                    checks.append({'工具': index, '核对项': '原始数据整体增量', '结果': f'{raw_change:,.2f}'})
                    if expected is not None and not math.isclose(raw_change, expected, rel_tol=1e-7, abs_tol=1e-6):
                        checks.append({'工具': index, '核对项': '整体与可比较组差额',
                                       '结果': f'{raw_change - expected:,.2f}，检查缺失分组或缺少一期的组'})
                reported = result.get('comparable_total_change')
                ok = (expected is None and reported is None) or (
                    expected is not None and reported is not None and math.isclose(expected, reported, rel_tol=1e-7, abs_tol=1e-6))
                checks.append({'工具': index, '核对项': '可比较组总增量', '结果': '一致' if ok else '不一致'})
                checks.append({'工具': index, '核对项': '分组覆盖',
                               '结果': f'可比较 {len(paired)} 组，排除 {len(pd.concat([bs, cs], axis=1)) - len(paired)} 组'})
        except (ValueError, TypeError, KeyError):
            checks.append({'工具': index, '核对项': '原始数据复核', '结果': '无法复核'})
    return tables, pd.DataFrame(checks)


def show_evidence(trace, df, types):
    import streamlit as st

    tables, checks = evidence_tables(trace, df, types)
    if not tables and checks.empty:
        return
    with st.expander('分析证据与汇总核对'):
        claims = evidence_claims(trace)
        if not claims.empty:
            st.caption('由计算结果生成的结论及来源')
            st.dataframe(claims, use_container_width=True)
        for title, table in tables:
            st.caption(title)
            st.dataframe(table, use_container_width=True)
        if not checks.empty:
            st.dataframe(checks, use_container_width=True)




def evidence_claims(trace):
    claims = []
    for index, entry in enumerate(trace, 1):
        tool = entry.get('tool')
        result = entry.get('result', {})
        if tool not in ['compare_groups', 'compare_cross'] or not isinstance(result, dict):
            continue
        rows = result.get('rows', [])
        if not rows:
            continue
        metric = result.get('metric', '指标')
        source = f'工具 {index} · {tool}'
        best = max(rows, key=lambda r: r['change'])
        claims.append({'结论': f"{best['label']} 的 {metric} 增量在返回组中最大，为 {best['change']:,.2f}",
                       '证据来源': source, '覆盖范围': f"返回 {len(rows)} / {result.get('comparable_groups', len(rows))} 个可比较组"})
        valid_rates = [r for r in rows if r.get('change_pct') is not None]
        if valid_rates:
            fastest = max(valid_rates, key=lambda r: r['change_pct'])
            claims.append({'结论': f"返回组中 {fastest['label']} 的有效增长率最高，为 {fastest['change_pct']:.2f}%",
                           '证据来源': source, '覆盖范围': f"返回组中 {len(valid_rates)} 组增长率可计算"})
        negative = [r for r in rows if r['change'] < 0]
        if negative:
            claims.append({'结论': '返回组中负增长对象为 ' + '、'.join(str(r['label']) for r in negative),
                           '证据来源': source, '覆盖范围': '仅包含工具返回的组'})
        if best.get('contribution_pct') is not None:
            claims.append({'结论': f"{best['label']} 对可比较组总增量的贡献率为 {best['contribution_pct']:.2f}%",
                           '证据来源': source, '覆盖范围': f"分母 {result.get('comparable_total_change'):,.2f}"})
    return pd.DataFrame(claims)



