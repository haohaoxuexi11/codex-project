# 多 Agent 研究助手

## AI 研究工作台

在项目目录运行

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run workbench.py
~~~

浏览器打开终端显示的地址，通常为 http://localhost:8501 。工作台支持上传 TXT、Markdown、PDF、DOCX，创建研究任务，查看来源与审核并下载报告。扫描版 PDF 需先转换成文字。任务和上传资料保存在 data/workbench.sqlite3。

研究历史支持按问题搜索和按状态筛选。创建任务时页面显示各阶段进度。报告页可下载 Markdown 和 HTML，审核页可下载审核记录。

使用 DeepSeek 时，在项目 .env 设置 DEEPSEEK_API_KEY。启用模型选项会发送检索资料并可能产生费用。学术检索可选设置 OPENALEX_API_KEY。

容器部署可使用 Dockerfile。构建后运行容器时将 data 目录挂载到 /app/data，使用环境变量提供模型密钥，端口映射到 8501。多用户部署需要另行设计账号、权限和持久化方案。

LangGraph 依次运行协调、研究、分析、报告与引用检查节点。

## 启动

~~~powershell
cd F:\Codex\codex\codex-project\research-agent
.\.venv\Scripts\python.exe research.py "远程办公试点需要跟踪什么？"
~~~

将 UTF-8 TXT 或 Markdown 放进 documents 目录。报告保存在 output。

## 可选网络检索

~~~powershell
.\.venv\Scripts\python.exe research.py "remote work" --web
~~~

网络检索使用英文维基百科公开 API，失败时记录警告。

## 可选模型报告

复制 .env.example 为 .env，填写 DeepSeek API Key 后运行

~~~powershell
.\.venv\Scripts\python.exe research.py "远程办公试点需要跟踪什么？" --ai
~~~

调用模型会产生费用，检索到的摘录会发送给 DeepSeek。请勿上传敏感资料。

## 测试

~~~powershell
.\.venv\Scripts\python.exe -m unittest test_research.py
~~~

引用检查验证编号存在；引用是否充分支持结论仍需人工核对。

## 引用证据审核

每次运行同时保存同名 .audit.json。使用 --ai 时会额外请求模型审核结论与来源的语义关系，可能产生费用。审核记录包含 supported、partial、unsupported 或 unverified。程序检查引文是否出现在来源摘录中，以及结论原句是否出现在报告中。模型的语义判断和覆盖范围仍需人工复核。

新版审核可为同一结论记录多个来源的原文，单独列出 scope_note（报告方法或局限说明）。这类分类也由模型判断，建议抽查，不能视为已获来源支持。summary 中 needs_review 统计部分支持、不支持和未核验的条目；终端会显示汇总。审核失败时查看 JSON 中的 error。

## 学术文献检索

~~~powershell
.\.venv\Scripts\python.exe research.py "remote work productivity" --papers
.\.venv\Scripts\python.exe research.py "远程工作对生产率有什么影响？" --papers --paper-query "remote work productivity" --ai
~~~

优先检索 OpenAlex，有摘要的结果不足或检索失败时尝试 Crossref。可在 .env 中设置 OPENALEX_API_KEY。报告列出年份、文献类型、刊物和 DOI。文献可能包含预印本，摘要不足以评价研究质量。使用 --ai 时模型尝试比较研究对象、方法和结论，需核对原文。

## 自动修订

~~~powershell
.\.venv\Scripts\python.exe research.py "远程工作对生产率有什么影响？" --papers --paper-query "remote work productivity" --ai --revise
~~~

原报告及审核记录保留。修订版保存为 .revised.md，修改记录保存为 .changes.json，修订审核保存为 .revised.audit.json。仅对需复核条目提出一次修订，审核仍需人工抽查。此选项会增加模型调用和费用。

## 修订效果评估

使用 --revise 后会生成 .evaluation.json，逐条列出修改前后的审核判断和变化提示。也可对已有文件离线评估，传入不含扩展名的报告路径前缀。

~~~powershell
.\.venv\Scripts\python.exe revision_evaluation.py output\20261225_153309_629590
~~~

评估不调用模型。拆句或改写可能导致无法精确匹配；数字提示也可能由引用编号变化触发。请人工核对信息是否遗漏。

## 保守回退

--revise 完成后生成 .conservative.md 和 .rollback.json。对修订后未获完整支持或有变化提示的条目，尝试恢复原句。无法唯一定位时记录为人工处理。回退副本未经再次语义审核，使用前请核对。

已有文件可离线生成回退副本

~~~powershell
.\.venv\Scripts\python.exe revision_rollback.py output\20261225_153309_629590
~~~

## 最终交付检查

使用 --ai --revise --final-audit 可对回退副本进行额外的语义审核，并生成 .delivery.json。额外审核会产生 API 费用。交付记录包含文件哈希，报告变化后需重新审核。ready_for_human_review 表示可交人工验收，needs_review 表示仍有问题，pending_audit 表示缺少对应审核，incomplete 表示审核未完成。

## 审核定位

## 逐条证据复核

~~~powershell
.\.venv\Scripts\python.exe evidence_review.py output\报告时间戳
.\.venv\Scripts\python.exe evidence_review.py output\报告时间戳 --ai
~~~

默认离线生成待复核清单。加 --ai 后使用来源快照逐条复核未核验项，保存独立的审核文件。完整流程可在 --final-audit 后加 --repair-evidence，额外调用模型可能产生费用。证据仍无法匹配时保留未核验状态。

报告运行时保存 .sources.json 来源快照。审核条目包含 claim_type，匹配失败时可查看 evidence_diagnostics 中的原始引文请求及候选位置。候选位置仅供人工核对，程序不会将近似文本自动认定为有效引文。

已有报告可用 final_delivery.py 报告路径 --audit 对应审核路径 生成状态。旧审核文件没有报告哈希时会提示待审核。
