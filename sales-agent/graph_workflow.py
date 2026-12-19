import math
from typing import TypedDict

from langgraph.graph import StateGraph, START, END


class AnalysisState(TypedDict, total=False):
    question: str
    plan: str
    answer: str
    trace: list
    attempts: int
    review: str


def audit_trace(trace):
    issues = []

    def close(a, b):
        return math.isclose(a, b, rel_tol=1e-7, abs_tol=1e-6)

    for entry in trace:
        result = entry.get('result', {})
        if not isinstance(result, dict):
            continue
        if 'error' in result:
            issues.append('工具错误：' + str(result['error']))
            continue
        if entry.get('tool') == 'calculate_change':
            b, c = result.get('base_sum'), result.get('current_sum')
            if b is not None and c is not None:
                if result.get('change') is None or not close(result['change'], c - b):
                    issues.append('变化额与两期总额不一致')
                if b != 0 and (result.get('change_pct') is None or
                               not close(result['change_pct'], (c - b) / b * 100)):
                    issues.append('增长率与两期总额不一致')
        if entry.get('tool') in ['compare_groups', 'compare_cross']:
            for row in result.get('rows', []):
                b, c = row['base'], row['current']
                if not close(row['change'], c - b):
                    issues.append(f"{row['label']} 的变化额不一致")
                if b != 0 and (row.get('change_pct') is None or
                               not close(row['change_pct'], (c - b) / b * 100)):
                    issues.append(f"{row['label']} 的增长率不一致")
                total = result.get('comparable_total_change')
                if total not in (None, 0) and (row.get('contribution_pct') is None or
                    not close(row['contribution_pct'], row['change'] / total * 100)):
                    issues.append(f"{row['label']} 的贡献率不一致")
            if result.get('excluded_groups', 0):
                issues.append('存在缺少一期有效值的组，需在结论中说明贡献率范围')
        if result.get('valid_values') == 0:
            issues.append('筛选范围内没有有效数值，请说明数据不足')
    return issues


def review_evidence(question, answer, trace):
    import json
    import os
    from openai import OpenAI

    evidence = json.dumps(trace, ensure_ascii=False)
    if len(evidence) > 80000:
        return '工具记录过长，无法完成结论证据审核，请缩小分析范围。'
    try:
        client = OpenAI(api_key=os.getenv('DEEPSEEK_API_KEY'), base_url='https://api.deepseek.com')
        response = client.chat.completions.create(
            model=os.getenv('DEEPSEEK_MODEL', 'deepseek-chat'),
            response_format={'type': 'json_object'},
            messages=[
                {'role': 'system', 'content': '你负责核对分析结论。仅依据工具结果检查回答中的数字、排名、类别归属、交叉组合与因果判断。各维度分别排名不能证明组合排名。允许合理四舍五入。返回 JSON 对象，issues 为需要修正的具体问题字符串数组。证据不足时指出需要删除或限定的判断。'},
                {'role': 'user', 'content': json.dumps({'question': question, 'answer': answer,
                                                     'tool_results': trace}, ensure_ascii=False)}
            ])
        issues = json.loads(response.choices[0].message.content)['issues']
        if not isinstance(issues, list) or not all(isinstance(s, str) for s in issues):
            return '证据审核返回格式无效。'
        return '；'.join(issues)
    except Exception:
        return '结论证据审核未完成，请人工核对结论。'


def run_workflow(execute, df, types, history, question, progress=None):
    def notify(stage, detail):
        if progress:
            progress(stage, detail)

    def plan(state):
        notify('规划', '根据问题和字段制定分析步骤')
        import json
        import os
        from openai import OpenAI
        fallback = '核对字段和筛选范围；调用统计工具；核对结果并总结。'
        try:
            client = OpenAI(api_key=os.getenv('DEEPSEEK_API_KEY'), base_url='https://api.deepseek.com')
            response = client.chat.completions.create(
                model=os.getenv('DEEPSEEK_MODEL', 'deepseek-chat'),
                response_format={'type': 'json_object'},
                messages=[
                    {'role': 'system', 'content': '根据问题和字段类型生成简短分析计划。返回 JSON 对象，steps 为 1 至 6 个中文步骤组成的字符串数组。只规划可用工具能完成的任务。'},
                    {'role': 'user', 'content': json.dumps({'question': state['question'], 'fields': types,
                        'tools': ['overview', 'numeric_summary', 'group_summary', 'monthly_trend', 'calculate_change', 'compare_groups', 'compare_cross'],
                        'recent_history': history[-4:]}, ensure_ascii=False)}
                ])
            steps = json.loads(response.choices[0].message.content)['steps']
            if not isinstance(steps, list) or not 1 <= len(steps) <= 6 or not all(isinstance(s, str) and s.strip() for s in steps):
                raise ValueError('计划格式无效')
            plan_text = chr(10).join(f'{i + 1}. {s}' for i, s in enumerate(steps))
        except Exception:
            plan_text = '使用默认计划：' + fallback
        notify('计划', plan_text)
        return {'plan': plan_text, 'attempts': 0}

    def analyze(state):
        notify('执行', f"第 {state['attempts'] + 1} 轮分析")
        guidance = '分析计划：' + state['plan']
        if state.get('review'):
            guidance += '\n上轮审核反馈：' + state['review']
        answer, trace = execute(df, types, history, state['question'], guidance)
        return {'answer': answer, 'trace': trace, 'attempts': state['attempts'] + 1}

    def review(state):
        notify('审核', '检查工具结果和计算一致性')
        if not state['trace']:
            return {'review': '未调用工具，请先获取计算结果。'}
        issues = audit_trace(state['trace'])
        if issues:
            return {'review': '；'.join(issues)}
        evidence_issues = review_evidence(state['question'], state['answer'], state['trace'])
        if evidence_issues:
            return {'review': evidence_issues}
        return {'review': '通过'}

    def route(state):
        if state['review'] != '通过' and state['attempts'] < 2:
            return 'retry'
        return 'finish'

    graph = StateGraph(AnalysisState)
    graph.add_node('plan', plan)
    graph.add_node('analyze', analyze)
    graph.add_node('review', review)
    graph.add_edge(START, 'plan')
    graph.add_edge('plan', 'analyze')
    graph.add_edge('analyze', 'review')
    graph.add_conditional_edges('review', route, {'retry': 'analyze', 'finish': END})
    result = graph.compile().invoke({'question': question})
    answer = result['answer']
    if result['review'] != '通过':
        answer += '\n\n审核提示：' + result['review']
    trace = result['trace'] + [{'tool': 'workflow_review', 'result': {
        'plan': result['plan'], 'attempts': result['attempts'], 'review': result['review']}}]
    return answer, trace











