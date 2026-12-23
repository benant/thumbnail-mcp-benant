#!/usr/bin/env python3
"""thumbnail-mcp-benant — 로컬 썸네일 생성 MCP 서버 (stdio).

의존성은 Pillow 하나뿐이라 별도 MCP SDK 설치 없이 동작합니다.
MCP 클라이언트 설정 예시는 README.md 참고.

CLI로 직접 쓸 수도 있습니다:
    python3 server.py --title "제목 *강조*" --template color --size youtube -o out.png
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from .thumbnail import SIZES, TEMPLATES, make_thumbnail
except ImportError:  # direct script execution
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from thumbnail import SIZES, TEMPLATES, make_thumbnail  # noqa: E402

SERVER_INFO = {"name": "thumbnail-mcp-benant", "version": "0.1.0"}
DEFAULT_PROTOCOL = "2024-11-05"

TOOLS = [
    {
        "name": "make_thumbnail",
        "description": (
            "썸네일 이미지를 PNG로 생성합니다. 제목에서 *별표*로 감싼 부분은 강조되고, "
            "긴 제목은 자동으로 글자가 작아집니다. image_path를 주면 사진 템플릿에 사진이 들어갑니다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "제목. *강조* 표기 가능, \\n 줄바꿈 가능"},
                "subtitle": {"type": "string", "description": "부제목 (선택)"},
                "image_path": {"type": "string", "description": "배경/삽입 사진 경로 (선택)"},
                "template": {
                    "type": "string",
                    "enum": list(TEMPLATES),
                    "default": "photo",
                    "description": "photo=사진 위 글, color=색 배경, card=카드/프레임, handwriting=손글씨 감성",
                },
                "size": {
                    "type": "string",
                    "default": "square",
                    "description": "square 1080x1080, blog 1600x900, youtube 1280x720, "
                                   "portrait 1080x1350, story 1080x1920, 또는 '1080x1080' 직접 지정",
                },
                "output_path": {"type": "string", "description": "저장 경로 (기본 ./thumbnail.png)"},
                "bg_color": {"type": "string", "description": "배경색 hex, 예 #5B5BD6 (선택)"},
                "accent_color": {"type": "string", "description": "강조색 hex (선택)"},
                "focal_x": {"type": "number", "default": 0.5, "description": "사진 가로 초점 0~1"},
                "focal_y": {"type": "number", "default": 0.5, "description": "사진 세로 초점 0~1"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "list_templates",
        "description": "사용 가능한 썸네일 템플릿 목록을 반환합니다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_sizes",
        "description": "사용 가능한 썸네일 크기 목록을 반환합니다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def call_tool(name: str, args: dict):
    if name == "make_thumbnail":
        return make_thumbnail(
            title=args.get("title"),
            subtitle=args.get("subtitle"),
            image_path=args.get("image_path"),
            template=args.get("template", "photo"),
            size=args.get("size", "square"),
            output_path=args.get("output_path"),
            bg_color=args.get("bg_color"),
            accent_color=args.get("accent_color"),
            focal_x=args.get("focal_x", 0.5),
            focal_y=args.get("focal_y", 0.5),
        )
    if name == "list_templates":
        return {"templates": [{"name": k, "description": v} for k, v in TEMPLATES.items()]}
    if name == "list_sizes":
        return {"sizes": [{"name": k, "width": w, "height": h,
                           "label": f"{w}x{h}"} for k, (w, h) in SIZES.items()]}
    raise ValueError(f"unknown tool: {name}")


# ------------------------------------------------------------------ MCP stdio
def _send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(msg: dict):
    method = msg.get("method", "")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if method.startswith("notifications/"):
        return
    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion", DEFAULT_PROTOCOL),
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            data = call_tool(params.get("name", ""), params.get("arguments") or {})
            result = {
                "content": [{"type": "text",
                             "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                "structuredContent": data,
                "isError": False,
            }
        except Exception as exc:  # 도구 오류는 프로토콜 오류가 아니라 결과로
            result = {
                "content": [{"type": "text", "text": f"error: {exc}"}],
                "isError": True,
            }
    else:
        if msg_id is not None:
            _send({"jsonrpc": "2.0", "id": msg_id,
                   "error": {"code": -32601, "message": f"method not found: {method}"}})
        return
    if msg_id is not None:
        _send({"jsonrpc": "2.0", "id": msg_id, "result": result})


def serve():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            handle(json.loads(line))
        except Exception as exc:
            print(f"thumbnail-mcp-benant: {exc}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="썸네일 생성 MCP 서버 / CLI")
    ap.add_argument("--title")
    ap.add_argument("--subtitle")
    ap.add_argument("--image", dest="image_path")
    ap.add_argument("--template", default="photo", choices=list(TEMPLATES))
    ap.add_argument("--size", default="square")
    ap.add_argument("-o", "--output", dest="output_path")
    ap.add_argument("--bg-color")
    ap.add_argument("--accent-color")
    args = ap.parse_args()
    if args.title:
        result = make_thumbnail(
            title=args.title, subtitle=args.subtitle, image_path=args.image_path,
            template=args.template, size=args.size, output_path=args.output_path,
            bg_color=args.bg_color, accent_color=args.accent_color)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        serve()


if __name__ == "__main__":
    main()
