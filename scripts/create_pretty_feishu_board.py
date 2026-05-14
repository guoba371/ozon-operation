#!/usr/bin/env python3
"""Create a more polished Feishu Bitable board for the Ozon campaign.

The first Bitable version intentionally used plain text fields to maximize API
compatibility. This version uses select, number, checkbox, and date fields so
Feishu can render colored labels, grouped boards, and cleaner views.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


API_BASE = "https://open.feishu.cn/open-apis"
TZ = timezone(timedelta(hours=8))

TEXT = 1
NUMBER = 2
SINGLE_SELECT = 3
MULTI_SELECT = 4
DATE = 5
CHECKBOX = 7


SELECT_COLORS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]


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


def option_list(options: list[str]) -> dict[str, Any]:
    return {
        "options": [
            {"name": name, "color": SELECT_COLORS[index % len(SELECT_COLORS)]}
            for index, name in enumerate(options)
        ]
    }


def field(name: str, field_type: int, options: list[str] | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"field_name": name, "type": field_type}
    if field_type in {SINGLE_SELECT, MULTI_SELECT} and options:
        item["property"] = option_list(options)
    return item


def date_ms(date: datetime) -> int:
    return int(date.replace(tzinfo=TZ).timestamp() * 1000)


def create_app(token: str, name: str, folder_token: str | None) -> str:
    payload: dict[str, Any] = {"name": name}
    if folder_token:
        payload["folder_token"] = folder_token
    result = request_json("POST", f"{API_BASE}/bitable/v1/apps", payload, token)
    data = result.get("data", {})
    return data.get("app", {}).get("app_token") or data.get("app_token") or data["app"]["token"]


def list_tables(token: str, app_token: str) -> list[dict[str, Any]]:
    result = request_json("GET", f"{API_BASE}/bitable/v1/apps/{app_token}/tables?page_size=100", token=token)
    return result.get("data", {}).get("items", [])


def delete_table(token: str, app_token: str, table_id: str) -> None:
    try:
        request_json("DELETE", f"{API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}", token=token)
    except RuntimeError:
        return


def create_table(token: str, app_token: str, name: str, fields: list[dict[str, Any]]) -> str:
    result = request_json(
        "POST",
        f"{API_BASE}/bitable/v1/apps/{app_token}/tables",
        {"table": {"name": name, "fields": fields}},
        token,
    )
    data = result.get("data", {})
    table_id = data.get("table_id") or data.get("table", {}).get("table_id")
    if not table_id:
        raise RuntimeError(f"Could not read table_id from response: {json.dumps(result, ensure_ascii=False)}")
    return table_id


def batch_create_records(token: str, app_token: str, table_id: str, records: list[dict[str, Any]]) -> None:
    for start in range(0, len(records), 500):
        chunk = records[start : start + 500]
        request_json(
            "POST",
            f"{API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create",
            {"records": [{"fields": record} for record in chunk]},
            token,
        )
        time.sleep(0.2)


def create_view(token: str, app_token: str, table_id: str, view_name: str, view_type: str) -> None:
    try:
        request_json(
            "POST",
            f"{API_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/views",
            {"view_name": view_name, "view_type": view_type},
            token,
        )
    except RuntimeError:
        return


def content_titles() -> list[tuple[str, str, list[str], list[str], str]]:
    return [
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
            ["为什么很多人做 Ozon，不是输在平台，而是输在启动方式", "Ozon 精铺到底精在哪里？不是少上品这么简单"],
            "恢复账号专业定位，测试小红书痛点选题。",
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
            ["Ozon 选品不是找爆款，而是判断自己能不能稳定承接需求", "公开课答疑：为什么你上架了几十个品，还是没有稳定订单"],
            "完成第一轮公开课循环，开始筛强意向。",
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
            ["Ozon 新手亏钱，通常不是亏在一个动作，而是亏在没有系统", "从国内电商转 Ozon，哪些经验能迁移，哪些经验会害你"],
            "提高微信新增和公开课到场率。",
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
            ["Ozon 精铺启动模型：从产品池到首轮测款", "公开课复盘：做 Ozon 前，你必须先回答这 6 个问题"],
            "沉淀第一批线下课强意向名单。",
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
            ["3 天线下课到底解决什么：不是听课，而是做出自己的启动方案", "Ozon 精铺启动前，为什么一定要先做 30 天执行计划"],
            "进入成交期，明确线下课价值。",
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
            ["公开课复盘：为什么碎片化学习很难跑通 Ozon", "线下 3 天课适合谁，不适合谁"],
            "成交首批线下学员。",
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
            ["线下课前，你需要准备什么", "Ozon 精铺 30 天执行计划应该包含哪些模块"],
            "补齐线下名额，减少犹豫。",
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
            ["3 天 Ozon 精铺线下课复盘：大家最集中的问题是什么", "没来线下课的人，如何先用线上课补齐基础"],
            "完成线下交付，产出后续内容资产，转化线上课。",
        ),
    ]


def build_content_records(start_date: datetime) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    xhs_columns = ["没单诊断", "新手避坑", "精铺认知", "选品方法论", "脱敏证据"]
    for week_index, (week, stage, xhs_titles, oa_titles, goal) in enumerate(content_titles()):
        week_start = start_date + timedelta(days=week_index * 7)
        for index, title in enumerate(xhs_titles):
            records.append(
                {
                    "内容任务": title,
                    "日期": date_ms(week_start + timedelta(days=index)),
                    "周次": week,
                    "阶段": stage,
                    "平台": "小红书",
                    "栏目": xhs_columns[index],
                    "目标": goal,
                    "CTA": "私信/评论领取自检清单 + 选品方法论",
                    "状态": "待写",
                    "优先级": "高" if index in {0, 4} else "中",
                    "引流内容": True,
                    "预估产出": 1,
                    "复盘备注": "",
                }
            )
        for index, title in enumerate(oa_titles):
            publish_day = 1 if index == 0 else 4
            records.append(
                {
                    "内容任务": title,
                    "日期": date_ms(week_start + timedelta(days=publish_day)),
                    "周次": week,
                    "阶段": stage,
                    "平台": "公众号",
                    "栏目": "成交前教育",
                    "目标": goal,
                    "CTA": "文末预约公开课/加微信诊断",
                    "状态": "待写",
                    "优先级": "高",
                    "引流内容": True,
                    "预估产出": 1,
                    "复盘备注": "",
                }
            )
    return records


def build_live_records(start_date: datetime) -> list[dict[str, Any]]:
    sessions = [
        ("第1场", "为什么很多人做 Ozon 上架了也没单", "痛点唤醒", "蓄水", "不卖课，筛出已做但没结果的人"),
        ("第2场", "Ozon 精铺选品前必须判断的 6 个维度", "选品认知", "教育", "讲维度，不给具体品"),
        ("第3场", "Ozon 精铺店铺启动模型", "模型建立", "软转化", "植入线下 3 天启动方案"),
        ("第4场", "脱敏店铺案例复盘 + 线下课邀约", "案例成交", "强转化", "邀约 3 天线下精铺课"),
    ]
    records: list[dict[str, Any]] = []
    for cycle in range(4):
        for offset, (session_no, theme, session_type, conversion_stage, action) in enumerate(sessions):
            absolute_week = cycle * 2 + offset // 2
            day = 1 if offset % 2 == 0 else 3
            live_date = start_date + timedelta(days=absolute_week * 7 + day)
            records.append(
                {
                    "直播场次": f"第{cycle + 1}轮 {session_no}",
                    "日期": date_ms(live_date),
                    "轮次": f"第{cycle + 1}轮",
                    "场次类型": session_type,
                    "公开课主题": theme,
                    "转化阶段": conversion_stage,
                    "预约人数": 0,
                    "到场人数": 0,
                    "强意向数": 0,
                    "成交数": 0,
                    "状态": "未开始",
                    "课后动作": action,
                }
            )
    return records


def build_overview_records() -> list[dict[str, Any]]:
    return [
        {
            "模块": "2个月总目标",
            "目标说明": "70-80 个强意向；线下至少 15 人；线下+线上总付费 30+。",
            "当前策略": "小红书引流、公众号教育、朋友圈邀约、公开课成交。",
            "本周动作": "按内容日历执行并每日更新状态。",
            "看板状态": "进行中",
            "优先级": "高",
            "目标值": 80,
            "当前值": 0,
        },
        {
            "模块": "线下课成交",
            "目标说明": "第 8 周杭州/宁波 3 天线下精铺课，20 人以内。",
            "当前策略": "第 5-7 周集中成交，第 8 周交付。",
            "本周动作": "持续筛选 A 类线索并邀约公开课。",
            "看板状态": "进行中",
            "优先级": "高",
            "目标值": 15,
            "当前值": 0,
        },
        {
            "模块": "公开课直播",
            "目标说明": "每周 2 场，2 周一轮，8 周共 16 场。",
            "当前策略": "前两场蓄水，第 3 场软转化，第 4 场强转化。",
            "本周动作": "备课、邀约、直播后私聊跟进。",
            "看板状态": "进行中",
            "优先级": "高",
            "目标值": 16,
            "当前值": 0,
        },
        {
            "模块": "内容生产",
            "目标说明": "小红书每周 5-7 条，公众号每周 2 篇，朋友圈每天 3-5 条。",
            "当前策略": "用固定栏目批量生产，公开不泄露核心 SOP。",
            "本周动作": "按内容日历完成本周选题。",
            "看板状态": "进行中",
            "优先级": "中",
            "目标值": 56,
            "当前值": 0,
        },
        {
            "模块": "线上课承接",
            "目标说明": "预算不足或暂不能来线下的人，用视频课 + 答疑承接。",
            "当前策略": "直播和私聊中作为备选成交产品。",
            "本周动作": "整理线上课承接话术和适合人群。",
            "看板状态": "准备中",
            "优先级": "中",
            "目标值": 15,
            "当前值": 0,
        },
    ]


def build_lead_records(start_date: datetime) -> list[dict[str, Any]]:
    return [
        {
            "线索昵称": "示例-A类强意向",
            "来源": "小红书",
            "分层": "A类强意向",
            "Ozon阶段": "已上架没稳定出单",
            "核心痛点": ["选品", "定价利润", "店铺模型"],
            "跟进状态": "已诊断",
            "意向分": 85,
            "预算": "5000-10000",
            "最近跟进日期": date_ms(start_date),
            "是否成交": False,
            "下一步动作": "邀约第 3/4 场公开课，私聊线下课是否适合。",
        },
        {
            "线索昵称": "示例-B类培育",
            "来源": "公众号",
            "分层": "B类培育",
            "Ozon阶段": "尚未启动",
            "核心痛点": ["选品", "平台认知"],
            "跟进状态": "已邀约公开课",
            "意向分": 60,
            "预算": "待确认",
            "最近跟进日期": date_ms(start_date),
            "是否成交": False,
            "下一步动作": "先听第 1/2 场公开课，完成自检清单。",
        },
        {
            "线索昵称": "示例-C类基础承接",
            "来源": "转介绍",
            "分层": "C类基础承接",
            "Ozon阶段": "未注册",
            "核心痛点": ["平台认知"],
            "跟进状态": "培育中",
            "意向分": 35,
            "预算": "1000以内",
            "最近跟进日期": date_ms(start_date),
            "是否成交": False,
            "下一步动作": "推公众号文章/线上视频课。",
        },
    ]


def build_moments_records() -> list[dict[str, Any]]:
    return [
        {"素材主题": "直播日痛点预热", "场景": "有直播日", "时间": "上午", "类型": "诊断型", "文案方向": "抛出今晚直播相关痛点", "CTA": "今晚公开课想听的私聊", "状态": "待写"},
        {"素材主题": "直播日备课证据", "场景": "有直播日", "时间": "中午", "类型": "证据型", "文案方向": "备课、学员问题、脱敏截图", "CTA": "展示专业可信度", "状态": "待写"},
        {"素材主题": "直播日正式邀约", "场景": "有直播日", "时间": "下午", "类型": "邀约型", "文案方向": "提醒公开课主题和适合人群", "CTA": "预约直播入口", "状态": "待写"},
        {"素材主题": "直播前最后提醒", "场景": "有直播日", "时间": "直播前", "类型": "邀约型", "文案方向": "最后一次提醒", "CTA": "私聊发入口", "状态": "待写"},
        {"素材主题": "直播后问题复盘", "场景": "有直播日", "时间": "直播后", "类型": "复盘型", "文案方向": "复盘一个高频问题", "CTA": "没听的人私聊领回放/资料", "状态": "待写"},
        {"素材主题": "非直播日精铺认知", "场景": "无直播日", "时间": "上午", "类型": "认知型", "文案方向": "讲一个 Ozon 精铺判断", "CTA": "引导评论/私聊", "状态": "待写"},
        {"素材主题": "非直播日私聊诊断", "场景": "无直播日", "时间": "中午", "类型": "诊断型", "文案方向": "分享一个私聊常见问题", "CTA": "开放 3 问诊断", "状态": "待写"},
        {"素材主题": "非直播日工作证据", "场景": "无直播日", "时间": "下午", "类型": "证据型", "文案方向": "展示工作过程或脱敏案例", "CTA": "建立信任", "状态": "待写"},
        {"素材主题": "非直播日资料领取", "场景": "无直播日", "时间": "晚上", "类型": "邀约型", "文案方向": "资料领取或诊断名额", "CTA": "加微信/私聊", "状态": "待写"},
    ]


def build_review_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for week in range(1, 9):
        records.append(
            {
                "周次": f"第{week}周",
                "小红书发布数": 0,
                "小红书私信数": 0,
                "微信新增数": 0,
                "资料领取数": 0,
                "诊断完成数": 0,
                "A类强意向数": 0,
                "公开课预约数": 0,
                "公开课到场数": 0,
                "线下咨询数": 0,
                "线下成交数": 0,
                "线上成交数": 0,
                "是否达标": False,
                "复盘结论": "",
                "下周调整": "",
            }
        )
    return records


def board_specs(start_date: datetime) -> list[dict[str, Any]]:
    weeks = [f"第{i}周" for i in range(1, 9)]
    return [
        {
            "name": "00 总览",
            "fields": [
                field("模块", TEXT),
                field("目标说明", TEXT),
                field("当前策略", TEXT),
                field("本周动作", TEXT),
                field("看板状态", SINGLE_SELECT, ["准备中", "进行中", "已完成", "需调整"]),
                field("优先级", SINGLE_SELECT, ["高", "中", "低"]),
                field("目标值", NUMBER),
                field("当前值", NUMBER),
            ],
            "records": build_overview_records(),
            "views": [("总览卡片", "gallery"), ("目标表", "grid")],
        },
        {
            "name": "01 内容日历",
            "fields": [
                field("内容任务", TEXT),
                field("日期", DATE),
                field("周次", SINGLE_SELECT, weeks),
                field("阶段", SINGLE_SELECT, [item[1] for item in content_titles()]),
                field("平台", SINGLE_SELECT, ["小红书", "公众号", "朋友圈"]),
                field("栏目", SINGLE_SELECT, ["没单诊断", "新手避坑", "精铺认知", "选品方法论", "脱敏证据", "成交前教育"]),
                field("目标", TEXT),
                field("CTA", TEXT),
                field("状态", SINGLE_SELECT, ["待写", "待审核", "待发布", "已发布", "已复盘"]),
                field("优先级", SINGLE_SELECT, ["高", "中", "低"]),
                field("引流内容", CHECKBOX),
                field("预估产出", NUMBER),
                field("复盘备注", TEXT),
            ],
            "records": build_content_records(start_date),
            "views": [("内容日历", "grid"), ("按状态推进", "kanban"), ("封面/选题画册", "gallery")],
        },
        {
            "name": "02 公开课战役",
            "fields": [
                field("直播场次", TEXT),
                field("日期", DATE),
                field("轮次", SINGLE_SELECT, ["第1轮", "第2轮", "第3轮", "第4轮"]),
                field("场次类型", SINGLE_SELECT, ["痛点唤醒", "选品认知", "模型建立", "案例成交"]),
                field("公开课主题", TEXT),
                field("转化阶段", SINGLE_SELECT, ["蓄水", "教育", "软转化", "强转化"]),
                field("预约人数", NUMBER),
                field("到场人数", NUMBER),
                field("强意向数", NUMBER),
                field("成交数", NUMBER),
                field("状态", SINGLE_SELECT, ["未开始", "备课中", "已直播", "已复盘"]),
                field("课后动作", TEXT),
            ],
            "records": build_live_records(start_date),
            "views": [("直播日程", "grid"), ("转化阶段看板", "kanban")],
        },
        {
            "name": "03 私域线索池",
            "fields": [
                field("线索昵称", TEXT),
                field("来源", SINGLE_SELECT, ["小红书", "公众号", "朋友圈", "公开课", "转介绍", "其他"]),
                field("分层", SINGLE_SELECT, ["A类强意向", "B类培育", "C类基础承接"]),
                field("Ozon阶段", SINGLE_SELECT, ["未注册", "已注册", "已上架没稳定出单", "有单不稳定", "已稳定出单"]),
                field("核心痛点", MULTI_SELECT, ["平台认知", "选品", "上架", "定价利润", "物流", "出单", "店铺模型"]),
                field("跟进状态", SINGLE_SELECT, ["新加微信", "已诊断", "已邀约公开课", "强意向", "已付线下", "已付线上", "暂缓"]),
                field("意向分", NUMBER),
                field("预算", SINGLE_SELECT, ["待确认", "1000以内", "1000-5000", "5000-10000", "10000以上"]),
                field("最近跟进日期", DATE),
                field("是否成交", CHECKBOX),
                field("下一步动作", TEXT),
            ],
            "records": build_lead_records(start_date),
            "views": [("线索池", "grid"), ("跟进看板", "kanban"), ("高意向画册", "gallery")],
        },
        {
            "name": "04 朋友圈素材库",
            "fields": [
                field("素材主题", TEXT),
                field("场景", SINGLE_SELECT, ["有直播日", "无直播日"]),
                field("时间", SINGLE_SELECT, ["上午", "中午", "下午", "直播前", "直播后", "晚上"]),
                field("类型", SINGLE_SELECT, ["诊断型", "证据型", "认知型", "邀约型", "复盘型", "人设生活型"]),
                field("文案方向", TEXT),
                field("CTA", TEXT),
                field("状态", SINGLE_SELECT, ["待写", "可复用", "已发布", "需优化"]),
            ],
            "records": build_moments_records(),
            "views": [("素材卡片", "gallery"), ("按类型看", "kanban"), ("模板表", "grid")],
        },
        {
            "name": "05 每周复盘",
            "fields": [
                field("周次", TEXT),
                field("小红书发布数", NUMBER),
                field("小红书私信数", NUMBER),
                field("微信新增数", NUMBER),
                field("资料领取数", NUMBER),
                field("诊断完成数", NUMBER),
                field("A类强意向数", NUMBER),
                field("公开课预约数", NUMBER),
                field("公开课到场数", NUMBER),
                field("线下咨询数", NUMBER),
                field("线下成交数", NUMBER),
                field("线上成交数", NUMBER),
                field("是否达标", CHECKBOX),
                field("复盘结论", TEXT),
                field("下周调整", TEXT),
            ],
            "records": build_review_records(),
            "views": [("复盘仪表", "grid")],
        },
    ]


def create_board(token: str, folder_token: str | None, start_date: datetime) -> str:
    app_token = create_app(token, "Ozon内容增长作战看板 - 漂亮版", folder_token)
    created_tables: list[str] = []

    for spec in board_specs(start_date):
        table_id = create_table(token, app_token, spec["name"], spec["fields"])
        created_tables.append(table_id)
        batch_create_records(token, app_token, table_id, spec["records"])
        for view_name, view_type in spec["views"]:
            create_view(token, app_token, table_id, view_name, view_type)

    created_set = set(created_tables)
    for table in list_tables(token, app_token):
        if table["table_id"] not in created_set and table.get("name") == "数据表":
            delete_table(token, app_token, table["table_id"])

    return app_token


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a polished Feishu Bitable board for the Ozon campaign.")
    parser.add_argument("--folder-token", default=os.getenv("FEISHU_FOLDER_TOKEN"), help="Target folder token")
    parser.add_argument("--env", default=".env", help="Path to .env file")
    parser.add_argument("--start-date", default="2026-05-18", help="Campaign start date in YYYY-MM-DD")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv(Path(args.env))
    app_id = os.getenv("FEISHU_APP_ID") or input("FEISHU_APP_ID: ").strip()
    app_secret = os.getenv("FEISHU_APP_SECRET") or getpass.getpass("FEISHU_APP_SECRET: ").strip()
    if not app_id or not app_secret:
        print("Missing FEISHU_APP_ID or FEISHU_APP_SECRET", file=sys.stderr)
        return 1

    start_date = datetime.strptime(args.start_date, "%Y-%m-%d").replace(tzinfo=TZ)
    token = get_tenant_access_token(app_id, app_secret)
    app_token = create_board(token, args.folder_token, start_date)
    print(f"Created polished Feishu Bitable app: {app_token}")
    print(f"URL: https://my.feishu.cn/base/{app_token}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
