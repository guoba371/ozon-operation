#!/usr/bin/env python3
"""Create a Feishu Bitable execution board for the Ozon campaign."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


API_BASE = "https://open.feishu.cn/open-apis"
TEXT_FIELD = 1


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
    result = request_json(
        "POST",
        f"{API_BASE}/auth/v3/tenant_access_token/internal",
        {"app_id": app_id, "app_secret": app_secret},
    )
    return result["tenant_access_token"]


def create_app(token: str, name: str, folder_token: str | None) -> str:
    payload: dict[str, Any] = {"name": name}
    if folder_token:
        payload["folder_token"] = folder_token
    result = request_json("POST", f"{API_BASE}/bitable/v1/apps", payload, token)
    data = result.get("data", {})
    return data.get("app", {}).get("app_token") or data.get("app_token") or data["app"]["token"]


def table_fields(names: list[str]) -> list[dict[str, Any]]:
    return [{"field_name": name, "type": TEXT_FIELD} for name in names]


def create_table(token: str, app_token: str, name: str, fields: list[str]) -> str:
    result = request_json(
        "POST",
        f"{API_BASE}/bitable/v1/apps/{app_token}/tables",
        {"table": {"name": name, "fields": table_fields(fields)}},
        token,
    )
    data = result.get("data", {})
    return data.get("table_id") or data.get("table", {}).get("table_id")


def batch_create_records(token: str, app_token: str, table_id: str, records: list[dict[str, str]]) -> None:
    for start in range(0, len(records), 500):
        chunk = records[start : start + 500]
        request_json(
            "POST",
            f"{API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create",
            {"records": [{"fields": record} for record in chunk]},
            token,
        )
        time.sleep(0.3)


def create_view(token: str, app_token: str, table_id: str, view_name: str, view_type: str) -> None:
    try:
        request_json(
            "POST",
            f"{API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/views",
            {"view_name": view_name, "view_type": view_type},
            token,
        )
    except RuntimeError:
        # View creation is cosmetic; keep the data board usable even if the API
        # rejects a specific view type in this tenant.
        return


def content_schedule() -> list[dict[str, str]]:
    weeks = [
        (
            "第1周",
            "重新定位与流量测试",
            [
                "为什么你做 Ozon 上架了也没单？",
                "Ozon 新手最容易踩的 5 个坑",
                "做 Ozon，不要一上来就乱铺货",
                "判断一个 Ozon 品能不能做，先看这 3 点",
                "脱敏证据：我们看店铺时最先看什么",
            ],
            [
                "为什么很多人做 Ozon，不是输在平台，而是输在启动方式",
                "Ozon 精铺到底精在哪里？不是少上品这么简单",
            ],
            "发布资料领取入口；展示备课和诊断截图；收集用户问题",
        ),
        (
            "第2周",
            "建立选品与店铺模型认知",
            [
                "Ozon 选品前别急着找货源，先做这几个判断",
                "有淘宝/拼多多经验，做 Ozon 最容易误判什么？",
                "为什么 Ozon 不能只看别人卖什么？",
                "精铺店铺启动前，先做一张自检表",
                "脱敏案例：一个店铺方向混乱时会出现什么问题",
            ],
            [
                "Ozon 选品不是找爆款，而是判断自己能不能稳定承接需求",
                "公开课答疑：为什么你上架了几十个品，还是没有稳定订单",
            ],
            "第3场前软植入线下课；第4场后开放诊断名额；跟进 A 类用户",
        ),
        (
            "第3周",
            "第二轮放大痛点",
            [
                "做 Ozon 没单，先别怪流量",
                "Ozon 新手上架前最该算清楚的一笔账",
                "你以为是选品问题，其实是店铺结构问题",
                "Ozon 精铺适合什么样的人做？",
                "脱敏证据：一个问题店铺通常有哪些共同点",
            ],
            [
                "Ozon 新手亏钱，通常不是亏在一个动作，而是亏在没有系统",
                "从国内电商转 Ozon，哪些经验能迁移，哪些经验会害你",
            ],
            "每天 1 条直播邀约；发布学员问题和诊断片段；提及线下小班筹备",
        ),
        (
            "第4周",
            "第二轮转化",
            [
                "Ozon 精铺不是高大上，而是先把这几件事做对",
                "为什么有些人做 Ozon 一直卡在“试试看”",
                "新手做 Ozon，哪些东西不该公开问？",
                "选品方法论：不要只看销量，还要看进入难度",
                "脱敏案例：为什么一个品看起来能卖，实际不适合你",
            ],
            [
                "Ozon 精铺启动模型：从产品池到首轮测款",
                "公开课复盘：做 Ozon 前，你必须先回答这 6 个问题",
            ],
            "公布杭州/宁波线下小班方向；私聊 A 类用户；建立意向名单",
        ),
        (
            "第5周",
            "线下课集中预热",
            [
                "Ozon 店铺做不起来，通常是启动方案不清晰",
                "你现在适不适合做 Ozon 精铺？看这几个信号",
                "从国内电商转 Ozon，最该补的不是技巧",
                "精铺选品为什么不能直接抄答案？",
                "脱敏证据：一次店铺诊断通常会看哪些问题",
            ],
            [
                "3 天线下课到底解决什么：不是听课，而是做出自己的启动方案",
                "Ozon 精铺启动前，为什么一定要先做 30 天执行计划",
            ],
            "展示线下课筹备；发布适合/不适合标准；强调 20 人以内",
        ),
        (
            "第6周",
            "第一波集中成交",
            [
                "Ozon 新手为什么越学越乱？",
                "做 Ozon，不要只问“卖什么”，先问“怎么判断”",
                "上架前没算清楚利润，后面所有动作都会变形",
                "精铺店铺第一步，不是装修也不是上品",
                "脱敏案例：一个 Ozon 店铺从乱到清晰，通常改什么",
            ],
            [
                "公开课复盘：为什么碎片化学习很难跑通 Ozon",
                "线下 3 天课适合谁，不适合谁",
            ],
            "第4场后开放报名；私聊强意向；预算不足转线上课",
        ),
        (
            "第7周",
            "补招与行前教育",
            [
                "做 Ozon，什么样的人更容易跑出来？",
                "为什么我不建议所有人都来线下课？",
                "Ozon 精铺前 30 天，最怕没有节奏",
                "选品不是要答案，而是要判断系统",
                "脱敏证据：线下课会解决哪些具体问题",
            ],
            [
                "线下课前，你需要准备什么",
                "Ozon 精铺 30 天执行计划应该包含哪些模块",
            ],
            "发布剩余名额；行前准备；强调不承诺收益；最后私聊跟进",
        ),
        (
            "第8周",
            "线下交付与复盘转化",
            [
                "Ozon 精铺线下课，我们为什么先做小班？",
                "做 Ozon，真正难的是把判断变成动作",
                "线下课现场常见问题脱敏整理",
                "为什么我们不承诺收益，但要求你带着问题来",
                "脱敏证据：3 天线下课的学习现场/备课/作业",
            ],
            [
                "3 天 Ozon 精铺线下课复盘：大家最集中的问题是什么",
                "没来线下课的人，如何先用线上课补齐基础",
            ],
            "现场记录；问题脱敏；交付展示；未成交推线上课",
        ),
    ]

    records: list[dict[str, str]] = []
    for week, goal, xhs_titles, oa_titles, moments in weeks:
        for index, title in enumerate(xhs_titles, 1):
            records.append(
                {
                    "周次": week,
                    "阶段目标": goal,
                    "平台": "小红书",
                    "栏目": ["没单诊断", "新手避坑", "精铺认知", "选品方法论", "脱敏证据"][min(index - 1, 4)],
                    "主题/标题": title,
                    "发布节奏": f"本周第 {index} 条",
                    "CTA": "评论/私信领取《Ozon 入门/精铺自检清单 + 选品方法论》",
                    "状态": "待写",
                    "复盘指标": "曝光、收藏、私信、微信新增",
                }
            )
        for index, title in enumerate(oa_titles, 1):
            records.append(
                {
                    "周次": week,
                    "阶段目标": goal,
                    "平台": "公众号",
                    "栏目": "成交前教育",
                    "主题/标题": title,
                    "发布节奏": "周二" if index == 1 else "周五",
                    "CTA": "文末引导预约公开课/加微信诊断",
                    "状态": "待写",
                    "复盘指标": "阅读、在看、转发、加微信",
                }
            )
        records.append(
            {
                "周次": week,
                "阶段目标": goal,
                "平台": "朋友圈",
                "栏目": "诊断/证据/认知/邀约/人设",
                "主题/标题": moments,
                "发布节奏": "每天 3-5 条",
                "CTA": "邀约公开课、诊断名额、线下课咨询",
                "状态": "待执行",
                "复盘指标": "点赞、评论、私聊、预约",
            }
        )
    return records


def live_records() -> list[dict[str, str]]:
    sessions = [
        ("第1场", "为什么很多人做 Ozon 上架了也没单", "痛点唤醒", "不卖课，筛出已做但没结果的人"),
        ("第2场", "Ozon 精铺选品前必须判断的 6 个维度", "建立专业感", "讲维度，不给具体品"),
        ("第3场", "Ozon 精铺店铺启动模型", "软转化", "植入线下 3 天启动方案"),
        ("第4场", "脱敏店铺案例复盘 + 线下课邀约", "明确成交", "邀约 3 天线下精铺课"),
    ]
    records: list[dict[str, str]] = []
    for cycle in range(1, 5):
        for session_no, theme, goal, conversion in sessions:
            records.append(
                {
                    "轮次": f"第{cycle}轮",
                    "场次": session_no,
                    "公开课主题": theme,
                    "直播目的": goal,
                    "转化动作": conversion,
                    "预约人数": "",
                    "到场人数": "",
                    "强意向数": "",
                    "成交数": "",
                    "复盘结论": "",
                }
            )
    return records


def moments_records() -> list[dict[str, str]]:
    return [
        {"场景": "有直播日", "时间": "上午", "类型": "诊断型", "内容方向": "抛出今晚直播相关痛点", "CTA": "今晚公开课想听的私聊"},
        {"场景": "有直播日", "时间": "中午", "类型": "证据型", "内容方向": "备课、学员问题、脱敏截图", "CTA": "展示专业可信度"},
        {"场景": "有直播日", "时间": "下午", "类型": "邀约型", "内容方向": "提醒公开课主题和适合人群", "CTA": "预约直播入口"},
        {"场景": "有直播日", "时间": "直播前", "类型": "邀约型", "内容方向": "最后一次提醒", "CTA": "私聊发入口"},
        {"场景": "有直播日", "时间": "直播后", "类型": "复盘型", "内容方向": "复盘一个高频问题", "CTA": "没听的人私聊领回放/资料"},
        {"场景": "无直播日", "时间": "上午", "类型": "认知型", "内容方向": "讲一个 Ozon 精铺判断", "CTA": "引导评论/私聊"},
        {"场景": "无直播日", "时间": "中午", "类型": "诊断型", "内容方向": "分享一个私聊常见问题", "CTA": "开放 3 问诊断"},
        {"场景": "无直播日", "时间": "下午", "类型": "证据型", "内容方向": "展示工作过程或脱敏案例", "CTA": "建立信任"},
        {"场景": "无直播日", "时间": "晚上", "类型": "邀约型", "内容方向": "资料领取或诊断名额", "CTA": "加微信/私聊"},
    ]


def lead_records() -> list[dict[str, str]]:
    return [
        {
            "线索昵称": "示例-A类",
            "来源": "小红书",
            "用户类型": "有电商经验",
            "Ozon阶段": "已上架但没稳定出单",
            "主要痛点": "选品/定价/店铺模型",
            "诊断结果": "A 类强意向",
            "下一步动作": "邀约第 3/4 场公开课并私聊线下课",
            "成交产品": "线下 3 天课",
            "跟进状态": "待跟进",
        },
        {
            "线索昵称": "示例-B类",
            "来源": "公众号",
            "用户类型": "有电商经验",
            "Ozon阶段": "尚未启动",
            "主要痛点": "不知道是否适合做",
            "诊断结果": "B 类培育",
            "下一步动作": "先听第 1/2 场公开课",
            "成交产品": "待定",
            "跟进状态": "培育中",
        },
        {
            "线索昵称": "示例-C类",
            "来源": "朋友圈转介绍",
            "用户类型": "完全小白",
            "Ozon阶段": "未注册",
            "主要痛点": "不了解平台",
            "诊断结果": "C 类基础承接",
            "下一步动作": "推公众号文章/线上视频课",
            "成交产品": "线上视频课 + 答疑",
            "跟进状态": "培育中",
        },
    ]


def review_records() -> list[dict[str, str]]:
    metrics = [
        "小红书发布数",
        "小红书私信数",
        "微信新增数",
        "资料领取数",
        "3 问诊断完成数",
        "A 类强意向数",
        "公开课预约数",
        "公开课到场数",
        "线下课咨询数",
        "线下课成交数",
        "线上视频课 + 答疑成交数",
    ]
    return [{"周次": f"第{week}周", **{metric: "" for metric in metrics}, "复盘结论": "", "下周调整": ""} for week in range(1, 9)]


def create_board(token: str, folder_token: str | None) -> str:
    app_token = create_app(token, "Ozon内容增长作战看板", folder_token)
    specs = [
        (
            "内容排期",
            ["周次", "阶段目标", "平台", "栏目", "主题/标题", "发布节奏", "CTA", "状态", "复盘指标"],
            content_schedule(),
            [("按平台看", "grid"), ("内容看板", "kanban"), ("封面画册", "gallery")],
        ),
        (
            "公开课排期",
            ["轮次", "场次", "公开课主题", "直播目的", "转化动作", "预约人数", "到场人数", "强意向数", "成交数", "复盘结论"],
            live_records(),
            [("直播排期", "grid"), ("按轮次看", "kanban")],
        ),
        (
            "私域线索",
            ["线索昵称", "来源", "用户类型", "Ozon阶段", "主要痛点", "诊断结果", "下一步动作", "成交产品", "跟进状态"],
            lead_records(),
            [("线索池", "grid"), ("跟进看板", "kanban")],
        ),
        (
            "朋友圈模板",
            ["场景", "时间", "类型", "内容方向", "CTA"],
            moments_records(),
            [("日更模板", "grid"), ("按类型看", "kanban")],
        ),
        (
            "每周复盘",
            [
                "周次",
                "小红书发布数",
                "小红书私信数",
                "微信新增数",
                "资料领取数",
                "3 问诊断完成数",
                "A 类强意向数",
                "公开课预约数",
                "公开课到场数",
                "线下课咨询数",
                "线下课成交数",
                "线上视频课 + 答疑成交数",
                "复盘结论",
                "下周调整",
            ],
            review_records(),
            [("复盘表", "grid")],
        ),
    ]

    for name, fields, records, views in specs:
        table_id = create_table(token, app_token, name, fields)
        batch_create_records(token, app_token, table_id, records)
        for view_name, view_type in views:
            create_view(token, app_token, table_id, view_name, view_type)

    return app_token


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create an Ozon campaign Bitable board in Feishu.")
    parser.add_argument("--folder-token", default=os.getenv("FEISHU_FOLDER_TOKEN"), help="Target folder token")
    parser.add_argument("--env", default=".env", help="Path to .env file")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv(Path(args.env))
    app_id = os.getenv("FEISHU_APP_ID") or input("FEISHU_APP_ID: ").strip()
    app_secret = os.getenv("FEISHU_APP_SECRET") or getpass.getpass("FEISHU_APP_SECRET: ").strip()
    if not app_id or not app_secret:
        print("Missing FEISHU_APP_ID or FEISHU_APP_SECRET", file=sys.stderr)
        return 1

    token = get_tenant_access_token(app_id, app_secret)
    app_token = create_board(token, args.folder_token)
    print(f"Created Feishu Bitable app: {app_token}")
    print(f"Likely URL: https://my.feishu.cn/base/{app_token}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
