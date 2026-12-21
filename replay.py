"""以虚构文献和预写文本离线回放三角色编排。"""

import argparse
import json
from pathlib import Path

from evidence import read_response, select_response
from orchestrator import research


def replay(case):
    calls = []

    def check_source(task):
        response = read_response(case["sources"][task["id"]], task["id"])
        passage = select_response(response, task["pointer"])
        return {
            "id": task["id"],
            "title": response["title"],
            "pointer": task["pointer"],
            "values": passage["values"],
            "scope": passage["scope"],
        }

    def audit(payload):
        # 独立回查原文位置，核对草稿实际展示的结构化数值与引用。
        expected = [
            check_source(task) for task in payload["plan"]["tasks"] if task["status"] == "可执行"
        ]
        draft = payload["draft"]
        blockers = []
        observations = draft["observations"]
        if [row["id"] for row in observations] != [row["id"] for row in expected]:
            blockers.append("按任务顺序逐项核对引文编号和覆盖范围")
        for row, source in zip(observations, expected):
            if row["id"] != source["id"]:
                continue
            for key in ("title", "pointer", "scope", "values"):
                if row.get(key) != source[key]:
                    blockers.append(
                        f"回查 {source['id']}{source['pointer']}，"
                        f"将 {key} 从 {row.get(key)} 更正为 {source[key]}"
                    )
        if not draft["limitations"].strip():
            blockers.append("补充资料局限")
        return {"verdict": "REVISE" if blockers else "PASS", "blockers": blockers}

    def delegate(request):
        # 回放时在本地按批次顺序读取预置材料。
        tasks = request.get("tasks", [request])
        role = tasks[0]["agent"]
        event = {"agent": role, "async": request["async"], "count": len(tasks)}
        calls.append(event)
        payloads = [json.loads(t["task"]) for t in tasks]
        if role == "planner":
            return case["plan"]
        if role == "researcher":
            results = [check_source(p["assignment"]) for p in payloads]
            event["ids"] = [r["id"] for r in results]
            return results if "tasks" in request else results[0]
        if role == "reflector":
            result = audit(payloads[0])
            event.update(result)
            return result
        raise ValueError("未知角色")

    def compose(state, feedback):
        # 例中初稿有一处抄录错误。收到反馈时按已读证据重建观察表。
        return {
            "answer": case["answer"],
            "observations": case["initial_table"] if feedback is None else state["evidence"],
            "limitations": case["limitations"],
        }

    result = research(case["question"], delegate, compose)
    return {**result, "calls": calls}


def render(result):
    if result["status"] != "PASS":
        raise ValueError("仅可交付通过审计的草稿")
    draft = result["draft"]
    lines = [f"# {result['question']}", "", draft["answer"], "", "## 观测与来源", ""]
    for item in draft["observations"]:
        facts = "，".join(f"{key} {value}" for key, value in item["values"].items())
        lines.append(
            f"- {item['title']}，{item['scope']}。{facts}。见 `{item['id']}{item['pointer']}`。"
        )
    lines.extend(["", "## 局限", "", draft["limitations"]])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--trace", action="store_true", help="显示编排和证据记录")
    args = parser.parse_args()
    try:
        result = replay(json.loads(args.case.read_text(encoding="utf-8")))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    if args.trace or result["status"] != "PASS":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
