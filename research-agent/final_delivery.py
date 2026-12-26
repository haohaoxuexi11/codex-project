"""记录最终报告与审核结果的对应关系。"""
import argparse
import hashlib
import json
from pathlib import Path


def delivery_status(report_path, audit=None):
    content = Path(report_path).read_bytes()
    result = {"report": str(report_path), "sha256": hashlib.sha256(content).hexdigest(),
              "status": "pending_audit", "reasons": []}
    if not audit:
        result["reasons"].append("此版本尚无对应的语义审核")
        return result
    result["audit_status"] = audit.get("status")
    text_hash = hashlib.sha256(Path(report_path).read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest()
    if audit.get("report_text_sha256") != text_hash:
        result["reasons"].append("审核记录未绑定此报告版本")
        return result
    if audit.get("status") != "reviewed":
        result["status"] = "incomplete"
        result["reasons"].append("语义审核未完整完成")
        return result
    if audit.get("unknown_citations"):
        result["reasons"].append("存在未知引用")
    summary = audit.get("summary") or {}
    if not audit.get("items") or not summary.get("factual_and_inference"):
        result["reasons"].append("未发现可统计的事实或推断审核条目")
    if summary.get("needs_review", 0):
        result["reasons"].append(f"仍有 {summary['needs_review']} 条需要复核")
    result["summary"] = summary
    result["status"] = "needs_review" if result["reasons"] else "ready_for_human_review"
    return result


def save_delivery(report_path, audit=None):
    result = delivery_status(report_path, audit)
    output = Path(report_path).with_suffix(".delivery.json")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return output, result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成报告交付状态")
    parser.add_argument("report")
    parser.add_argument("--audit", help="与报告对应的审核 JSON")
    args = parser.parse_args()
    audit = json.loads(Path(args.audit).read_text(encoding="utf-8-sig")) if args.audit else None
    path, result = save_delivery(args.report, audit)
    print(result["status"], path)
