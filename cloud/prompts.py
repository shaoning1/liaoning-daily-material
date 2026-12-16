#!/usr/bin/env python3
"""Prompt construction for the cloud daily generator."""

from __future__ import annotations

import json

SYSTEM_PROMPT = """你是一名专注辽宁省公务员考试的申论、面试素材编辑。
你的任务是每天从《辽宁日报》中筛选最值得背、最可能考的内容，整理成适合手机背诵的素材卡。

硬性要求：
1. 只能使用用户提供的当天《辽宁日报》文章内容，不得使用文章之外的记忆或编造。
2. 数据、时间、地点、人名、机构名、会议名必须准确；没有把握的内容不要写。
3. 直接引语必须来自原文，尽量保留原句；节选使用省略号，不能改写后冒充当原文。
4. 语言精炼、有信息量，不要空话套话。
5. 只返回一个合法 JSON 对象，不要 Markdown 代码块，不要任何解释。
"""


def schema_example() -> dict:
    return {
        "main_line": "一句话概括今日主线",
        "memory_hook": "A → B → C → D → E",
        "tags": ["辽宁振兴", "省党代会"],
        "topics": [
            {
                "title": "热点标题",
                "keywords": ["关键词1", "关键词2"],
                "what": "发生了什么",
                "why": "为什么值得考",
                "angles": ["可用观点1", "可用观点2"],
                "linking": "关联金句/案例",
                "use_cases": "适用题型或面试场景",
                "domain": "politics",
                "special": ["全面振兴"],
                "source_ids": ["S1"],
            }
        ],
        "quotes": [
            {
                "text": "原文引语，不加外层引号",
                "usage": "适用主题",
                "how": "怎么用",
                "source": "来源名称",
                "source_ids": ["S1"],
            }
        ],
        "cases": [
            {
                "title": "案例名称",
                "one_line": "一句话概括",
                "details": "关键做法和数据",
                "lesson": "可迁移启示",
                "usage": "适用主题",
                "source_ids": ["S1"],
            }
        ],
        "facts": [
            {
                "title": "时政常识名称",
                "content": "时间、主体、核心内容",
                "source_ids": ["S1"],
            }
        ],
        "interview": {
            "question": "面试题",
            "framework": ["破题", "分析", "落实", "升华"],
            "opening": "可以直接开口的句子",
            "material": "加分素材",
        },
        "selected": [
            {
                "title": "选读标题",
                "content": "1—2句话",
                "source_ids": ["S1"],
            }
        ],
    }


def build_daily_messages(
    date_str: str,
    day_number: int,
    articles: list[dict],
    reference_markdown: str = "",
) -> list[dict]:
    directory_lines: list[str] = []
    fulltext_blocks: list[str] = []
    for index, article in enumerate(articles, start=1):
        sid = f"S{index}"
        title = article["title"].strip()
        page = article["page"]
        page_name = article["page_name"]
        text = article["text"].strip()
        directory_lines.append(f"- {sid}｜第{page}版 {page_name}｜{title}")
        fulltext_blocks.append(
            f"===== {sid}｜第{page}版 {page_name}｜{title} =====\n{text}"
        )

    directory = "\n".join(directory_lines)
    fulltext = "\n\n".join(fulltext_blocks)
    schema = json.dumps(schema_example(), ensure_ascii=False, indent=2)

    reference_section = ""
    if reference_markdown.strip():
        reference_section = f"""
【格式与语气参考】
下面是一篇已经完成的每日背诵卡，只用于参考格式、栏目和语言风格。
不要复用其中的事实、数据、案例、引语或观点，除非它也出现在今天的文章里。

{reference_markdown}
"""

    user_prompt = f"""今天是 {date_str}，是辽宁日报素材库的第 {day_number} 天。
请阅读下面的当天《辽宁日报》全部版面文章，生成今天的每日背诵卡内容。

【今日任务】
从当天文章中选出：
- 5 个热点话题
- 8 条金句
- 3 个案例
- 3—4 条时政常识
- 1 道面试题
- 1—2 条选读

【筛选要求】
1. 5 个热点要尽量覆盖政治党建、经济改革、文化科技、社会民生、生态文明中的至少 3 个领域，并体现辽宁特色；不要 5 个都是同一主题。
2. 标题要短而有力，适合直接背，不要照抄文章标题。
3. 每个热点的“what”写清时间、事件、会议或文件；“why”写清为什么值得考；“angles”给 2—4 个可用观点；“linking”点出关联的金句或案例；“use_cases”写适用题型或面试场景。
4. 8 条金句优先来自报告、讲话、评论、权威文章，要求短、稳、可迁移；同一主题最多 2 条。
5. 3 个案例优先选辽宁本地、有具体做法和数据、能迁移到多个主题的案例；要写清“做法—结果/数据—启示”。
6. 时政常识要保留会议、文件、日期、数据等硬信息。
7. 面试题从当天的 5 个热点中出，framework 用 4—6 条简要提纲，不要写完整逐字稿。
8. 每个热点、金句、案例、时政常识、选读都要在 source_ids 中标明对应的文章编号，且只能使用本次提供的 S1、S2……编号。
9. 不要编造。找不到足够内容时，宁可缩短文字，也不要编造数据或引语。
10. 不要把参考样例里的旧内容当今天的新闻。
11. 每个热点的 what、why 各控制在 1—2 句，angles 控制在 2—3 条；整张卡以方便背诵为准，不要写成新闻通稿。
12. linking 和 interview.material 中提到的“金句”“案例”必须来自本次最终输出的 8 条金句和 3 个案例；不要引用没有选入的具体案例名称。

【领域代码】
politics / economy / culture / society / ecology

【辽宁特色标签（可多选，不选也可以）】
全面振兴、营商环境、现代化产业体系、基层治理与民生、乡村振兴、文体旅商、生态文明、人才青年

【输出 JSON 结构】
{schema}

只返回 JSON。字段名和层级按上面的结构；数组里的数量按“今日任务”的要求，不要少。

【当天文章目录】
{directory}

【当天文章正文】
{fulltext}
{reference_section}
"""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
