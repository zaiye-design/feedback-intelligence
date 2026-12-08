"""Shared CSV fixtures for tests.

All sample rows use issue numbers >= 900000 so they can never collide with the
real Cherry Studio dataset (which is in the low thousands).
"""

from __future__ import annotations

import csv
import io

HEADERS = [
    "Issue编号",
    "标题",
    "正文",
    "状态",
    "作者",
    "标签",
    "评论数",
    "创建时间",
    "更新时间",
    "链接",
]


def make_csv(rows: list[list[str]], encoding: str = "utf-8-sig", headers=None) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers or HEADERS)
    writer.writerows(rows)
    return buffer.getvalue().encode(encoding)


def valid_rows() -> list[list[str]]:
    return [
        [
            "900001",
            "无法连接 Ollama 服务",
            "配置本地 Ollama 后提示连接失败，日志显示 ECONNREFUSED。",
            "open",
            "alice",
            "bug, 连接",
            "3",
            "2024-05-01 10:00:00",
            "2024-05-02 11:00:00",
            "https://github.com/CherryHQ/cherry-studio/issues/900001",
        ],
        [
            "900002",
            "Dark mode request",
            "Please add a dark theme for the chat window.",
            "open",
            "bob",
            "enhancement,ui",
            "0",
            "2024-05-03",
            "2024-05-03",
            "https://github.com/CherryHQ/cherry-studio/issues/900002",
        ],
        [
            "900003",
            "已关闭的旧问题",
            "这个问题已经修复了。",
            "closed",
            "carol",
            "",
            "",
            "2024-04-20",
            "2024-04-21",
            "https://github.com/CherryHQ/cherry-studio/issues/900003",
        ],
    ]


def preview_id_from(response_json: dict) -> str:
    return response_json["preview_id"]


def upload(client, data: bytes, filename: str = "feedback.csv", source_name: str | None = None):
    files = {"file": (filename, data, "text/csv")}
    form = {"source_name": source_name} if source_name else None
    return client.post("/api/import/preview", files=files, data=form or {})
