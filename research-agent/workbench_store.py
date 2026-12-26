"""工作台任务记录。"""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).resolve().parent / "data" / "workbench.sqlite3"


def connect():
    DB.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL,
        question TEXT NOT NULL, status TEXT NOT NULL, request TEXT NOT NULL,
        result TEXT, error TEXT)""")
    return conn


def create_task(request):
    with closing(connect()) as conn, conn:
        cursor = conn.execute("INSERT INTO tasks(created, question, status, request) VALUES(?,?,?,?)",
                              (datetime.now(timezone.utc).isoformat(), request["question"],
                               "running", json.dumps(request, ensure_ascii=False)))
        return cursor.lastrowid


def finish_task(task_id, result=None, error=None):
    with closing(connect()) as conn, conn:
        conn.execute("UPDATE tasks SET status=?, result=?, error=? WHERE id=?",
                     ("failed" if error else "completed",
                      json.dumps(result, ensure_ascii=False) if result is not None else None,
                      error, task_id))


def list_tasks():
    with closing(connect()) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT id, created, question, status FROM tasks ORDER BY id DESC")]


def get_task(task_id):
    with closing(connect()) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None
