import json
import os

import pandas as pd
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()


def prepare_data(frame):
    if frame.empty or not len(frame.columns):
        raise ValueError('文件没有可分析的数据')
    df = frame.copy()
    df.columns = [str(c).strip() for c in df.columns]
    if not df.columns.is_unique or '' in df.columns:
        raise ValueError('列名不能为空或重复')
    return df


def detect_types(df):
    types = {}
    for col in df:
        s = df[col].dropna()
        if s.empty:
            types[col] = '文本'
        elif pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            types[col] = '数值'
        elif pd.api.types.is_datetime64_any_dtype(s):
            types[col] = '日期'
        else:
            sample = s.astype(str).str.strip()
            numeric = pd.to_numeric(sample, errors='coerce').notna().mean()
            date_like = sample.str.contains(r'^\d{4}[-/年]\d{1,2}', regex=True).mean()
            us_date = sample.str.fullmatch(r'\d{1,2}/\d{1,2}/\d{4}').mean()
            types[col] = '日期' if date_like >= 0.9 or us_date >= 0.9 else '数值' if numeric >= 0.95 else '类别' if s.nunique() <= max(20, len(s) * 0.2) else '文本'
    return types


def convert_data(df, types):
    result = df.copy()
    for col, kind in types.items():
        if kind == '数值':
            result[col] = pd.to_numeric(result[col], errors='coerce').replace([float('inf'), float('-inf')], float('nan'))
        elif kind == '日期':
            result[col] = pd.to_datetime(result[col], errors='coerce', format='mixed')
        else:
            result[col] = result[col].astype('string')
    return result


def profile(df, types):
    return {'rows': len(df), 'columns': [
        {'name': col, 'type': types[col], 'missing': int(df[col].isna().sum()),
         'unique': int(df[col].nunique())} for col in df]}


def filter_data(df, types, filters):
    result = df
    if not isinstance(filters, list) or len(filters) > 12:
        raise ValueError('筛选条件必须是列表，最多12项')
    for f in filters:
        col, op, value = f['column'], f['operator'], f['value']
        if col not in types:
            raise ValueError('未知筛选列')
        kind = types[col]
        if kind == '数值':
            value = float(value)
            if not __import__('math').isfinite(value):
                raise ValueError('数值必须有限')
        elif kind == '日期':
            value = pd.Timestamp(value)
        elif op not in ['eq', 'ne', 'contains']:
            raise ValueError('文本列仅支持 eq、ne、contains')
        s = result[col]
        if op == 'eq':
            mask = s == value
        elif op == 'ne':
            mask = s != value
        elif op == 'gt':
            mask = s > value
        elif op == 'ge':
            mask = s >= value
        elif op == 'lt':
            mask = s < value
        elif op == 'le':
            mask = s <= value
        elif op == 'contains' and kind in ['类别', '文本']:
            mask = s.str.contains(str(value), regex=False, na=False)
        else:
            raise ValueError('不支持的筛选操作')
        result = result.loc[mask.fillna(False) & s.notna()]
    return result


def analyze(df, types, name, **args):
    data = filter_data(df, types, args.get('filters', []))
    if name == 'overview':
        return {**profile(data, types), 'matched_rows': len(data)}
    if name in ['compare_groups', 'compare_cross']:
        metric, group = args.get('metric'), args.get('group')
        groups = args.get('groups', []) if name == 'compare_cross' else [group]
        if types.get(metric) != '数值' or not groups or len(groups) > 2 or len(set(groups)) != len(groups) or any(types.get(g) not in ['类别', '文本'] for g in groups):
            raise ValueError('请选择数值列和分组列')
        group = groups if len(groups) > 1 else groups[0]
        base = filter_data(df, types, args['base_filters'])
        current = filter_data(df, types, args['current_filters'])
        b = base.groupby(group)[metric].sum(min_count=1).rename('base')
        c = current.groupby(group)[metric].sum(min_count=1).rename('current')
        table = pd.concat([b, c], axis=1)
        comparable = table.dropna(subset=['base', 'current']).copy()
        comparable['change'] = comparable['current'] - comparable['base']
        total_change = float(comparable['change'].sum()) if len(comparable) else None
        records = []
        for label, row in comparable.sort_values('change', ascending=False).head(30).iterrows():
            records.append({'label': str(label), 'base': float(row['base']),
                            'current': float(row['current']), 'change': float(row['change']),
                            'change_pct': float(row['change'] / row['base'] * 100) if row['base'] != 0 else None,
                            'contribution_pct': float(row['change'] / total_change * 100) if total_change not in (None, 0) else None})
        return {'metric': metric, 'group': group, 'comparable_groups': len(comparable),
                'excluded_groups': len(table) - len(comparable),
                'comparable_total_change': total_change, 'rows': records}
    if name == 'calculate_change':
        metric = args.get('metric')
        if types.get(metric) != '数值':
            raise ValueError('请选择数值列')
        base = filter_data(df, types, args['base_filters'])[metric].dropna()
        current = filter_data(df, types, args['current_filters'])[metric].dropna()
        b = float(base.sum()) if len(base) else None
        c = float(current.sum()) if len(current) else None
        return {'metric': metric, 'base_valid': len(base), 'current_valid': len(current),
                'base_sum': b, 'current_sum': c,
                'change': c - b if b is not None and c is not None else None,
                'change_pct': (c - b) / b * 100 if b not in (None, 0) and c is not None else None}
    metric = args.get('metric')
    if types.get(metric) != '数值':
        raise ValueError('请选择数值列')
    s = data[metric].dropna()
    info = {'matched_rows': len(data), 'valid_values': len(s), 'metric': metric}
    if name == 'numeric_summary':
        return {**info, 'mean': float(s.mean()) if len(s) else None,
                'min': float(s.min()) if len(s) else None, 'max': float(s.max()) if len(s) else None,
                'sum': float(s.sum()) if len(s) else None}
    if name == 'group_summary':
        group = args.get('group')
        if types.get(group) not in ['类别', '文本']:
            raise ValueError('请选择类别或文本列')
        op = args.get('operation', 'sum')
        if op not in ['sum', 'mean', 'count', 'min', 'max']:
            raise ValueError('不支持的统计方式')
        table = data.groupby(group)[metric].agg(op).dropna().sort_values(ascending=False)
        return {**info, 'group': group, 'operation': op, 'total_groups': len(table),
                'rows': [{'label': str(k), 'value': float(v)} for k, v in table.head(30).items()] } 
    if name == 'monthly_trend':
        date = args.get('date')
        if types.get(date) != '日期':
            raise ValueError('请选择日期列')
        table = data.groupby(data[date].dt.to_period('M'))[metric].sum(min_count=1).dropna().sort_index()
        return {**info, 'rows': [{'month': str(k), 'value': float(v)} for k, v in table.items()]}
    raise ValueError('未知工具')


def build_tools(types):
    nums = [c for c, t in types.items() if t == '数值']
    groups = [c for c, t in types.items() if t in ['类别', '文本']]
    dates = [c for c, t in types.items() if t == '日期']

    def enum(values):
        return {'type': 'string', 'enum': values}

    filters = {'type': 'array', 'description': '多个条件取交集。日期用 YYYY-MM-DD，数值用数字字符串。无条件传空数组。',
               'items': {'type': 'object', 'properties': {
                   'column': enum(list(types)), 'operator': enum(['eq', 'ne', 'gt', 'ge', 'lt', 'le', 'contains']),
                   'value': {'type': 'string'}}, 'required': ['column', 'operator', 'value'], 'additionalProperties': False}}

    def tool(name, description, props):
        props = {**props, 'filters': filters}
        return {'type': 'function', 'function': {'name': name, 'description': description,
                'parameters': {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}}}

    tools = [tool('overview', '查看筛选后的字段概况', {})]
    if nums:
        tools.append(tool('numeric_summary', '数值列统计', {'metric': enum(nums)}))
        if groups:
            tools.append(tool('group_summary', '按类别分组统计，最多返回30组', {'metric': enum(nums), 'group': enum(groups),
                              'operation': enum(['sum', 'mean', 'count', 'min', 'max'])}))
        if dates:
            tools.append(tool('monthly_trend', '按月求和', {'metric': enum(nums), 'date': enum(dates)}))
    if nums:
        tools.append({'type': 'function', 'function': {
            'name': 'calculate_change', 'description': '比较两组筛选数据的指标总和，计算变化额和增长百分比。filters 分别放在两组条件中。',
            'parameters': {'type': 'object', 'properties': {
                'metric': enum(nums), 'base_filters': filters, 'current_filters': filters},
                'required': ['metric', 'base_filters', 'current_filters'], 'additionalProperties': False}}})
    if nums and groups:
        tools.append({'type': 'function', 'function': {
            'name': 'compare_groups', 'description': '按组比较两期总额、增长率和增长贡献。贡献率基于两期均有有效值的组的总变化。最多返回30组。',
            'parameters': {'type': 'object', 'properties': {
                'metric': enum(nums), 'group': enum(groups), 'base_filters': filters, 'current_filters': filters},
                'required': ['metric', 'group', 'base_filters', 'current_filters'], 'additionalProperties': False}}})
    if nums and len(groups) >= 2:
        tools.append({'type': 'function', 'function': {
            'name': 'compare_cross', 'description': '按两个字段交叉分组比较两期总额、增长率和贡献率，例如地区与商品类别。',
            'parameters': {'type': 'object', 'properties': {
                'metric': enum(nums), 'groups': {'type': 'array', 'items': enum(groups), 'minItems': 2, 'maxItems': 2},
                'base_filters': filters, 'current_filters': filters},
                'required': ['metric', 'groups', 'base_filters', 'current_filters'], 'additionalProperties': False}}})
    return tools


def execute_agent(df, types, history, question, guidance=''):
    key = os.getenv('DEEPSEEK_API_KEY')
    if not key:
        raise ValueError('请在 .env 中设置 DEEPSEEK_API_KEY')
    client = OpenAI(api_key=key, base_url='https://api.deepseek.com')
    instructions = """你是数据分析助手，用中文回答。
先理解问题并调用工具获得计算结果。多步骤分析时，每次调用都传入所需筛选条件。
根据问题的复杂度组织回答。简单问题直接回答，比较和趋势问题提供充分的分析。
对于比较和趋势问题，尽量覆盖以下内容。
1. 用表格列出关键指标、单位（仅在数据明确时填写）、变化额和增长率。
2. 指出最高、最低、增长最快和下降的对象，并给出具体数值和对比。
3. 在适用且有数据时，计算各组对整体变化的贡献，解释整体变化由哪些组贡献。
4. 关注异常、波动和数据覆盖范围，必要时调用更多工具核对。
5. 提供与发现直接相关的建议，并说明数据不足之处。
交叉组合的判断必须使用 compare_cross 获取组合数据。单维度分组比较优先使用 compare_groups，注意贡献率仅基于可比较组，缺失组不等于零。增长率优先使用 calculate_change，基期为零或缺失时说明无法计算。
区分观察事实和待验证的解释。没有证据时不要断言原因、币种、税务口径或年份完整性。
核对匹配行数和有效值数，空数据不能当零。不要为了凑字数重复结论。
字段概况："""
    messages = [{'role': 'system', 'content': instructions + json.dumps(profile(df, types), ensure_ascii=False) + '\n' + guidance},
                *history, {'role': 'user', 'content': question}]
    trace = []
    for _ in range(8):
        response = client.chat.completions.create(model=os.getenv('DEEPSEEK_MODEL', 'deepseek-chat'), messages=messages, tools=build_tools(types))
        msg = response.choices[0].message
        if not msg.tool_calls:
            return msg.content or '模型未返回文本。', trace
        messages.append({'role': 'assistant', 'content': msg.content, 'tool_calls': [
            {'id': c.id, 'type': 'function', 'function': {'name': c.function.name, 'arguments': c.function.arguments}} for c in msg.tool_calls]})
        for call in msg.tool_calls:
            args = {}
            try:
                args = json.loads(call.function.arguments)
                result = analyze(df, types, call.function.name, **args)
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                result = {'error': str(exc)}
            trace.append({'tool': call.function.name, 'arguments': args, 'result': result})
            messages.append({'role': 'tool', 'tool_call_id': call.id, 'content': json.dumps(result, ensure_ascii=False)})
    raise RuntimeError('达到工具调用轮数上限，请缩小问题范围。')









def run_agent(df, types, history, question, progress=None):
    from graph_workflow import run_workflow
    return run_workflow(execute_agent, df, types, history, question, progress)





