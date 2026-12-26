"""AI 研究工作台。运行 streamlit run workbench.py。"""
import io
import json

import streamlit as st

from research import PaperSearchUnavailable, build_graph
from workbench_store import create_task, finish_task, get_task, list_tasks
from workbench_export import report_html


STAGES = {"coordinate": "制定计划", "research": "检索资料", "analyze": "提取证据",
          "report": "生成报告", "check": "审核引用"}


def run_with_progress(request):
    result = dict(request)
    with st.status("正在执行研究", expanded=True) as status:
        progress = st.progress(0)
        try:
            for update in build_graph().stream(request, stream_mode="updates"):
                for node, values in update.items():
                    if values:
                        result.update(values)
                    if node in STAGES:
                        st.write(STAGES[node] + "完成")
                        progress.progress((list(STAGES).index(node) + 1) / len(STAGES))
            status.update(label="研究流程完成", state="complete", expanded=False)
        except Exception:
            status.update(label="研究流程未完成", state="error")
            raise
    return result


def extract_document(upload):
    data = upload.getvalue()
    if len(data) > 10 * 1024 * 1024:
        raise ValueError("单个文件不能超过 10 MB")
    ext = upload.name.rsplit(".", 1)[-1].lower()
    if ext in ("txt", "md"):
        text = data.decode("utf-8-sig")
    elif ext == "pdf":
        from pypdf import PdfReader
        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    elif ext == "docx":
        from docx import Document
        document = Document(io.BytesIO(data))
        text = "\n".join(p.text for p in document.paragraphs)
        for table in document.tables:
            text += "\n" + "\n".join(" | ".join(cell.text for cell in row.cells) for row in table.rows)
    else:
        raise ValueError("不支持的文件类型")
    if not text.strip():
        raise ValueError("文件没有可读取的文字，扫描版 PDF 需要先进行文字识别")
    return {"name": upload.name, "text": text}


def render_task(task, location):
    st.subheader(task["question"])
    st.caption(f"任务 #{task['id']} · {task['created']} · {task['status']}")
    if task["status"] == "failed":
        st.error(task["error"] or "任务失败")
        return
    if not task["result"]:
        st.info("任务尚无结果。若上次运行被中断，可以重新提交。")
        return
    result = json.loads(task["result"])
    if not result.get("sources"):
        st.warning("本次没有找到相关资料。请上传文档、选择项目资料或启用学术检索后重新提交。")
        return
    report = result.get("report", "")
    audit = result.get("audit", {})
    report_tab, sources_tab, audit_tab = st.tabs(["研究报告", "资料来源", "引用审核"])
    with report_tab:
        st.markdown(report)
        st.download_button("下载 Markdown 报告", report, file_name=f"research_{task['id']}.md",
                           mime="text/markdown", key=f"{location}_{task['id']}_report")
        st.download_button("下载 HTML 报告", report_html(report, task["question"]),
                           file_name=f"research_{task['id']}.html", mime="text/html",
                           key=f"{location}_{task['id']}_html")
    with sources_tab:
        for source in result.get("sources", []):
            with st.expander(f"[{source['id']}] {source['title']}"):
                st.write(source.get("source", ""))
                if source.get("kind") == "scholarly":
                    st.caption(f"索引发表年：{source.get('year') or '未知'} · "
                               f"文献类型：{source.get('work_type') or '未知'} · "
                               f"刊物：{source.get('venue') or '未知'} · 依据摘要")
                else:
                    st.caption(f"来源类型：{source.get('kind', '未知')}")
                st.text(source["text"])
    with audit_tab:
        st.write("审核状态", audit.get("status", "not_reviewed"))
        if audit.get("summary"):
            summary = audit["summary"]
            cols = st.columns(3)
            cols[0].metric("支持", summary.get("supported", 0))
            cols[1].metric("部分支持", summary.get("partial", 0))
            cols[2].metric("需复核", summary.get("needs_review", 0))
            st.caption("模型审核仅覆盖所给摘录，正式使用前请核对原文。")
            with st.expander("需复核条目"):
                for item in audit.get("items", []):
                    if item.get("verdict") in ("partial", "unsupported", "unverified"):
                        st.write(item.get("claim", ""))
                        st.caption(item.get("reason", ""))
        st.download_button("下载审核记录", json.dumps(audit, ensure_ascii=False, indent=2),
                           file_name=f"research_{task['id']}.audit.json", mime="application/json",
                           key=f"{location}_{task['id']}_audit")
        with st.expander("审核详情"):
            st.json(audit)


def main():
    st.set_page_config(page_title="AI 研究工作台", page_icon="📚", layout="wide")
    st.title("AI 研究工作台")
    st.caption("创建研究任务，查看资料、引用审核和历史报告。")
    new_tab, history_tab = st.tabs(["新建研究", "研究历史"])
    with new_tab:
        with st.form("research_form"):
            question = st.text_area("研究问题", placeholder="例如：远程工作对生产率有什么影响？")
            uploads = st.file_uploader("上传资料", type=["txt", "md", "pdf", "docx"],
                                       accept_multiple_files=True)
            use_local = st.checkbox("同时使用项目 documents 目录")
            papers = st.checkbox("检索学术文献")
            paper_query = st.text_input("学术检索词", placeholder="remote work productivity")
            web = st.checkbox("检索英文维基百科")
            ai = st.checkbox("使用 DeepSeek 撰写并审核报告")
            st.caption("启用 DeepSeek 后，检索到的资料会发送至模型服务，可能产生费用。")
            submitted = st.form_submit_button("开始研究")
        if submitted:
            if not question.strip():
                st.error("请填写研究问题。")
            elif not uploads and not use_local and not papers and not web:
                st.error("请上传资料或选择至少一种检索来源。")
            else:
                try:
                    documents = [extract_document(upload) for upload in uploads]
                except Exception as exc:
                    st.error(f"读取资料失败：{exc}")
                else:
                    request = {"question": question.strip(), "uploaded_documents": documents,
                               "use_local": use_local, "papers": papers, "paper_query": paper_query.strip(),
                               "web": web, "ai": ai}
                    task_id = create_task(request)
                    with st.container():
                        try:
                            result = run_with_progress(request)
                            if not result.get("sources"):
                                finish_task(task_id, error="未找到相关资料，请上传文档或选择其他检索来源。")
                                st.warning("未找到相关资料，请调整来源后重试。")
                            else:
                                finish_task(task_id, result=result)
                                st.success(f"任务 #{task_id} 已保存，可在研究历史中查看。")
                                render_task(get_task(task_id), "new")
                        except PaperSearchUnavailable as exc:
                            finish_task(task_id, error=str(exc))
                            st.error(str(exc))
                        except Exception as exc:
                            finish_task(task_id, error=f"任务失败（{type(exc).__name__}）")
                            st.error(f"任务失败（{type(exc).__name__}），请检查配置后重试。")
    with history_tab:
        tasks = list_tasks()
        if not tasks:
            st.info("暂无研究任务。")
        else:
            query = st.text_input("搜索研究问题", key="history_search").strip().casefold()
            state_filter = st.selectbox("任务状态", ["全部", "completed", "failed", "running"],
                                        key="history_status")
            tasks = [t for t in tasks if query in t["question"].casefold()
                     and (state_filter == "全部" or t["status"] == state_filter)]
            st.caption(f"找到 {len(tasks)} 个任务")
            if not tasks:
                st.info("没有符合条件的任务。")
                return
            labels = {t["id"]: f"#{t['id']} · {t['question'][:60]} · {t['status']}" for t in tasks}
            selected = st.selectbox("选择任务", list(labels), format_func=labels.get)
            render_task(get_task(selected), "history")


if __name__ == "__main__":
    main()
