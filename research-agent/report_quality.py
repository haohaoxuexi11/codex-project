"""离线检查修订变化与同版本审核的一致性。"""
import argparse
import hashlib
import json
import re
from pathlib import Path


def markers(text):
    citations = set(re.findall(r"\[(S\d+)\]", text))
    stripped = re.sub(r"\[S\d+\]", "", text)
    numbers = set(re.findall(r"\d+(?:\.\d+)?%?", stripped))
    return citations, numbers


def fidelity(changes):
    rows = []
    for change in changes:
        old_c, old_n = markers(change["before"])
        new_c, new_n = markers(change["after"])
        flags = []
        if old_c - new_c:
            flags.append("引用移除")
        if new_c - old_c:
            flags.append("引用增加")
        if old_n - new_n:
            flags.append("数字移除或改变")
        if new_n - old_n:
            flags.append("数字增加或改变")
        rows.append({"claim_id": change["claim_id"], "before": change["before"],
                     "after": change["after"], "flags": flags,
                     "removed_citations": sorted(old_c - new_c),
                     "removed_numbers": sorted(old_n - new_n),
                     "added_numbers": sorted(new_n - old_n)})
    return {"changes": rows, "flagged": sum(bool(r["flags"]) for r in rows),
            "limitations": "仅检查显式数字和引用。未标记的改写仍可能改变含义。"}


def stability(first, second):
    digest = first.get("report_text_sha256")
    if not digest or digest != second.get("report_text_sha256"):
        raise ValueError("只能比较同一报告版本的审核")
    if first.get("status") != "reviewed" or second.get("status") != "reviewed":
        raise ValueError("审核未完整完成")
    left = {i["claim_id"]: i for i in first.get("items", [])}
    right = {i["claim_id"]: i for i in second.get("items", [])}
    disagreements = []
    for cid in sorted(left.keys() | right.keys()):
        a, b = left.get(cid), right.get(cid)
        if not a or not b or a["claim"] != b["claim"] or a["verdict"] != b["verdict"]:
            disagreements.append({"claim_id": cid, "first": a.get("verdict") if a else None,
                                  "second": b.get("verdict") if b else None})
    return {"compared": len(left.keys() | right.keys()), "disagreements": disagreements}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="离线检查修订保真与审核一致性")
    parser.add_argument("base", help="报告前缀")
    parser.add_argument("--compare-audits", nargs=2, metavar=("FIRST", "SECOND"))
    args = parser.parse_args()
    def read(path):
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    result = {"fidelity": fidelity(read(args.base + ".focused.changes.json"))}
    if args.compare_audits:
        result["stability"] = stability(*(read(p) for p in args.compare_audits))
    output = Path(args.base + ".quality.json")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("内容变化提示", result["fidelity"]["flagged"], "处，结果", output)
