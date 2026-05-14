#!/usr/bin/env python3
"""Create a Feishu docx document from a Markdown file.

This script intentionally uses only Python stdlib so it can run without
installing project dependencies.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


API_BASE = "https://open.feishu.cn/open-apis"
MAX_BLOCKS_PER_REQUEST = 40


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def request_json(
    method: str,
    url: str,
    payload: dict[str, Any] | None = None,
    token: str | None = None,
) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error calling {url}: {exc}") from exc

    parsed = json.loads(body)
    if parsed.get("code") != 0:
        raise RuntimeError(f"Feishu API error from {url}: {json.dumps(parsed, ensure_ascii=False)}")
    return parsed


def get_tenant_access_token(app_id: str, app_secret: str) -> str:
    payload = {"app_id": app_id, "app_secret": app_secret}
    result = request_json(
        "POST",
        f"{API_BASE}/auth/v3/tenant_access_token/internal",
        payload,
    )
    return result["tenant_access_token"]


def text_data(content: str) -> dict[str, Any]:
    return {
        "elements": [
            {
                "text_run": {
                    "content": content,
                    "text_element_style": {},
                }
            }
        ],
        "style": {},
    }


def make_text_block(block_type: int, field_name: str, content: str) -> dict[str, Any]:
    return {
        "block_type": block_type,
        field_name: text_data(content),
    }


def markdown_to_blocks(markdown: str) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    in_code = False
    code_lines: list[str] = []

    for raw_line in markdown.splitlines():
        line = raw_line.rstrip()

        if line.startswith("```"):
            if in_code:
                blocks.append(
                    {
                        "block_type": 14,
                        "code": {
                            **text_data("\n".join(code_lines)),
                            "language": 39,
                        },
                    }
                )
                code_lines = []
                in_code = False
            else:
                in_code = True
            continue

        if in_code:
            code_lines.append(line)
            continue

        if not line.strip():
            continue

        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            level = len(heading.group(1))
            content = heading.group(2).strip()
            blocks.append(make_text_block(level + 2, f"heading{level}", content))
            continue

        ordered = re.match(r"^\d+\.\s+(.+)$", line)
        if ordered:
            blocks.append(make_text_block(13, "ordered", ordered.group(1).strip()))
            continue

        if line.startswith("- "):
            blocks.append(make_text_block(12, "bullet", line[2:].strip()))
            continue

        if line.startswith("> "):
            blocks.append(make_text_block(15, "quote", line[2:].strip()))
            continue

        blocks.append(make_text_block(2, "text", line.strip()))

    if in_code and code_lines:
        blocks.append(
            {
                "block_type": 14,
                "code": {
                    **text_data("\n".join(code_lines)),
                    "language": 39,
                },
            }
        )

    return blocks


def create_document(token: str, title: str, folder_token: str) -> str:
    payload = {"title": title}
    if folder_token:
        payload["folder_token"] = folder_token
    result = request_json("POST", f"{API_BASE}/docx/v1/documents", payload, token)
    return result["data"]["document"]["document_id"]


def append_blocks(token: str, document_id: str, blocks: list[dict[str, Any]]) -> None:
    index = 0
    for start in range(0, len(blocks), MAX_BLOCKS_PER_REQUEST):
        chunk = blocks[start : start + MAX_BLOCKS_PER_REQUEST]
        request_json(
            "POST",
            f"{API_BASE}/docx/v1/documents/{document_id}/blocks/{document_id}/children",
            {"index": index, "children": chunk},
            token,
        )
        index += len(chunk)
        time.sleep(0.45)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sync Markdown content to a new Feishu docx document.")
    parser.add_argument("--source", default="Ozon内容引流变现2个月计划.md", help="Markdown source file")
    parser.add_argument("--title", default="Ozon 精铺内容引流变现 2 个月作战计划", help="Feishu document title")
    parser.add_argument("--folder-token", default=os.getenv("FEISHU_FOLDER_TOKEN"), help="Target Feishu folder token")
    parser.add_argument("--env", default=".env", help="Path to .env file")
    parser.add_argument("--dry-run", action="store_true", help="Parse Markdown and print block count only")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv(Path(args.env))

    source = Path(args.source)
    if not source.exists():
        print(f"Source file not found: {source}", file=sys.stderr)
        return 1

    markdown = source.read_text(encoding="utf-8")
    blocks = markdown_to_blocks(markdown)

    if args.dry_run:
        print(f"Parsed {len(blocks)} Feishu blocks from {source}")
        return 0

    app_id = os.getenv("FEISHU_APP_ID")
    app_secret = os.getenv("FEISHU_APP_SECRET")
    folder_token = args.folder_token or os.getenv("FEISHU_FOLDER_TOKEN")

    if not app_id:
        app_id = input("FEISHU_APP_ID: ").strip()
    if not app_secret:
        app_secret = getpass.getpass("FEISHU_APP_SECRET: ").strip()

    missing = [
        name
        for name, value in {
            "FEISHU_APP_ID": app_id,
            "FEISHU_APP_SECRET": app_secret,
        }.items()
        if not value
    ]
    if missing:
        print(f"Missing required config: {', '.join(missing)}", file=sys.stderr)
        return 1

    token = get_tenant_access_token(app_id, app_secret)
    document_id = create_document(token, args.title, folder_token)
    append_blocks(token, document_id, blocks)

    print(f"Created Feishu document: {document_id}")
    print(f"Likely URL: https://docs.feishu.cn/docx/{document_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
