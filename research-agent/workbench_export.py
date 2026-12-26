"""研究报告导出。"""
from html import escape

from markdown_it import MarkdownIt


def report_html(report, title):
    body = MarkdownIt("commonmark", {"html": False}).enable("table").render(report)
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>{escape(title)}</title>
<style>body{{max-width:900px;margin:40px auto;padding:0 20px;
font:16px/1.75 system-ui,sans-serif;color:#202124}}table{{border-collapse:collapse}}
td,th{{border:1px solid #ccc;padding:6px}}pre{{overflow:auto}}</style>
</head><body>{body}</body></html>"""
