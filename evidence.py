"""只读复核 GPAS knowledge read 响应与正文片段。"""

import hashlib
import json
import re
from typing import Any


def read_response(envelope: dict, task_id: str) -> Any:
    """核对任务和正文响应，SHA-256 的覆盖范围为规范化的 response。"""
    if (
        not task_id
        or envelope.get("schema_version") != 1
        or envelope.get("task_id") != task_id
        or envelope.get("command") != "knowledge read"
        or not isinstance(envelope.get("request"), dict)
        or "response" not in envelope
    ):
        raise ValueError("需要与当前任务对应的 knowledge read 正文存档")
    canonical = json.dumps(
        envelope["response"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    if hashlib.sha256(canonical.encode("utf-8")).hexdigest() != envelope.get("sha256"):
        raise ValueError("正文响应摘要校验失败")
    return envelope["response"]


def select_response(response: Any, pointer: str) -> Any:
    """按 RFC 6901 JSON Pointer 定位节点。"""
    current = response
    if not pointer:
        return current
    if not pointer.startswith("/"):
        raise ValueError("JSON Pointer 必须为空或以 / 开头")
    try:
        for part in pointer[1:].split("/"):
            if re.search(r"~(?![01])", part):
                raise ValueError
            key = part.replace("~1", "/").replace("~0", "~")
            if isinstance(current, dict):
                current = current[key]
            elif isinstance(current, list) and re.fullmatch(r"0|[1-9][0-9]*", key):
                current = current[int(key)]
            else:
                raise ValueError
        return current
    except (KeyError, IndexError, ValueError) as exc:
        raise ValueError("JSON Pointer 未指向已有响应字段") from exc
