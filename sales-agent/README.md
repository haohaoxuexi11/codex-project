# 通用数据分析 Agent

基于 Python、Streamlit、Pandas、DeepSeek 和 LangGraph 的数据分析助手。

## 功能

- 导入 CSV 和 XLSX，识别字段类型并允许手动调整
- 检查缺失值、唯一值和重复行
- 筛选、分组、交叉比较，计算增长率和增长贡献
- 使用 LangGraph 规划、执行和审核分析，支持有限重试
- 展示图表、计算证据和汇总核对
- 导出 Markdown 和包含 PNG 图片的 HTML 报告

## 启动

需要 Python 3.10 或更新版本。在本目录运行

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

在 .env 中填写 DEEPSEEK_API_KEY，按需调整 DEEPSEEK_MODEL。然后运行

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

打开 Streamlit 显示的本地地址。内置 sample.csv 为虚构销售数据。也可上传自己的 CSV 或 XLSX。

## 示例问题

- 各地区销售额是多少？
- 比较两个时期各地区的销售额，计算增长率和增长贡献。
- 按地区和商品类别交叉比较销售额，找出增量最大的组合。

## 项目结构

- app.py：页面和对话
- agent.py：数据处理、统计工具和模型调用
- graph_workflow.py：规划、执行和审核
- evidence.py：计算证据和汇总核对
- report_export.py：HTML 图片报告

## 使用说明

字段名、问题和工具统计结果会发送给 DeepSeek。请根据数据使用权限选择上传内容。模型审核可能遗漏错误，重要结论应结合证据表复核。