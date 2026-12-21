"""GPAS 前台研究委派。主会话提供角色调用函数和起草函数。"""

import json


def _call(delegate, role, payloads):
    """同轮独立任务共享一次调用。返回值按任务顺序排列。"""
    tasks = [{"agent": role, "task": json.dumps(p, ensure_ascii=False)} for p in payloads]
    request = tasks[0] if len(tasks) == 1 else {"tasks": tasks}
    result = delegate({**request, "async": False})
    if len(tasks) == 1:
        return [result]
    if not isinstance(result, list) or len(result) != len(tasks):
        raise ValueError("委派结果数量与任务数量不一致")
    return result


def research(question, delegate, compose):
    """执行一组相互独立的取证任务。未通过审计时不返回可交付草稿。"""
    (plan,) = _call(delegate, "planner", [{"question": question}])
    if not 2 <= len(plan["hypotheses"]) <= 3 or not 3 <= len(plan["tasks"]) <= 5:
        raise ValueError("规划单应有 2–3 个竞争假设、3–5 项任务")

    ids = [task["id"] for task in plan["tasks"]]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("规划单中的任务标识必须非空且唯一")

    active = []
    pending = []
    for task in plan["tasks"]:
        if task["status"] == "可执行":
            active.append(task)
        elif task["status"] in {"需授权", "缺口→验证设计"}:
            pending.append(task)
        else:
            raise ValueError("未知任务状态")

    state = {"question": question, "plan": plan, "pending": pending}
    if not active:
        return {**state, "status": "PENDING"}

    jobs = [
        {"question": question, "hypotheses": plan["hypotheses"], "assignment": task}
        for task in active
    ]
    evidence = _call(delegate, "researcher", jobs)
    if [e["id"] for e in evidence] != [task["id"] for task in active]:
        raise ValueError("证据包与委派任务不匹配")
    state["evidence"] = evidence

    feedback = None
    for _ in range(2):  # 初稿和至多一次定向修订
        draft = compose(state, feedback)
        (audit,) = _call(delegate, "reflector", [{**state, "draft": draft}])
        if audit["verdict"] == "PASS" and not audit["blockers"]:
            return {**state, "status": "PASS", "draft": draft}
        if audit["verdict"] != "REVISE" or not audit["blockers"]:
            raise ValueError("审计结论与阻断项不一致")
        feedback = audit["blockers"]
    return {**state, "status": "REVISE", "blockers": feedback}
