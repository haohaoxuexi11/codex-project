"""根据评估结果生成保守回退副本，保留所有原始文件。"""
import argparse
import json
from pathlib import Path


def rollback(revised, evaluation):
    if evaluation.get("revised_status") != "reviewed" or evaluation.get("original_status") != "reviewed":
        raise ValueError("审核未完整完成，请先人工复核")
    decisions = []
    for row in reversed(evaluation["changes"]):
        reasons = list(row.get("flags", []))
        if row.get("after_verdict") != "supported":
            reasons.append("修订后未获得完整支持")
        if not reasons:
            continue
        before, after = row["before"], row["after"]
        if not after or revised.count(after) != 1:
            decisions.append({"claim_id": row["claim_id"], "action": "manual",
                              "reasons": reasons + ["无法唯一定位修订原句"]})
            continue
        revised = revised.replace(after, before, 1)
        decisions.append({"claim_id": row["claim_id"], "action": "reverted", "reasons": reasons})
    return revised, list(reversed(decisions))


def save_rollback(base, revised, evaluation):
    text, decisions = rollback(revised, evaluation)
    path = Path(str(base) + ".conservative.md")
    log = Path(str(base) + ".rollback.json")
    path.write_text(text, encoding="utf-8")
    log.write_text(json.dumps(decisions, ensure_ascii=False, indent=2), encoding="utf-8")
    return path, log, decisions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成保守回退副本，无需调用模型")
    parser.add_argument("base", help="报告路径前缀，不含扩展名")
    base = Path(parser.parse_args().base)
    revised = Path(str(base) + ".revised.md").read_text(encoding="utf-8-sig")
    evaluation = json.loads(Path(str(base) + ".evaluation.json").read_text(encoding="utf-8-sig"))
    path, log, decisions = save_rollback(base, revised, evaluation)
    print("回退副本", path, "记录", log, "回退", sum(d["action"] == "reverted" for d in decisions),
          "待人工处理", sum(d["action"] == "manual" for d in decisions))
