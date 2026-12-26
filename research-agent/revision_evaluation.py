"""对照修订记录与两份审核结果，生成可追溯的评估。"""
import argparse
import json
from pathlib import Path
import re


def evaluate_revision(changes, original_audit, revised_audit):
    before = {i["claim"]: i for i in original_audit.get("items", [])}
    after = {i["claim"]: i for i in revised_audit.get("items", [])}
    rows = []
    for change in changes:
        old, new = change["before"], change["after"]
        old_item, new_item = before.get(old), after.get(new)
        # 一次修订可能拆成多句，无法精确对应时留给人工核对。
        old_refs = set(re.findall(r"\[(S\d+)\]", old))
        new_refs = set(re.findall(r"\[(S\d+)\]", new))
        numbers = lambda text: set(re.findall(r"\d+(?:\.\d+)?%?", text))
        flags = []
        if old_refs - new_refs:
            flags.append("引用减少")
        if numbers(old) != numbers(new):
            flags.append("数字发生变化")
        if not old_item or not new_item:
            flags.append("无法精确匹配审核条目")
        rows.append({**change,
                     "before_verdict": old_item.get("verdict") if old_item else None,
                     "after_verdict": new_item.get("verdict") if new_item else None,
                     "before_reason": old_item.get("reason") if old_item else None,
                     "after_reason": new_item.get("reason") if new_item else None,
                     "flags": flags})
    return {"original_status": original_audit.get("status"),
            "revised_status": revised_audit.get("status"),
            "original_summary": original_audit.get("summary"),
            "revised_summary": revised_audit.get("summary"),
            "changes": rows,
            "limitations": "审核条目按原句匹配。拆句可能无法匹配。数字和引用变化需要人工判断，语义完整性仍需复核。"}


def save_evaluation(base, changes, original_audit, revised_audit):
    result = evaluate_revision(changes, original_audit, revised_audit)
    output = Path(str(base) + ".evaluation.json")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return output, result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="评估已有修订文件，无需调用模型")
    parser.add_argument("base", help="报告路径前缀，不含 .md")
    args = parser.parse_args()
    base = Path(args.base)
    def read(suffix):
        return json.loads(Path(str(base) + suffix).read_text(encoding="utf-8-sig"))
    path, result = save_evaluation(base, read(".changes.json"), read(".audit.json"),
                                   read(".revised.audit.json"))
    print("修订处数", len(result["changes"]), "评估文件", path)
