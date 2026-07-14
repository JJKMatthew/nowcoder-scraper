import re
import logging
from typing import Optional

from analyzer.knowledge_base import KNOWLEDGE_KEYWORDS

logger = logging.getLogger(__name__)

# 预编译关键词正则，加速匹配
_COMPILED_PATTERNS: dict[str, list[re.Pattern]] = {}
for category, keywords in KNOWLEDGE_KEYWORDS.items():
    patterns = []
    for kw in keywords:
        try:
            patterns.append(re.compile(re.escape(kw), re.IGNORECASE))
        except re.error:
            pass
    _COMPILED_PATTERNS[category] = patterns


def classify_question(title: str, keywords: list[tuple[str, float]], options: list[str] = None, analysis: str = "") -> list[tuple[str, float]]:
    """对单道题进行知识点分类，返回带置信度的分类列表"""
    text = title + " " + " ".join(options or []) + " " + analysis
    text_lower = text.lower()

    scores: dict[str, float] = {}

    # 规则匹配：每个知识点类别计分
    for category, patterns in _COMPILED_PATTERNS.items():
        score = 0.0
        for pattern in patterns:
            matches = pattern.findall(text_lower)
            if matches:
                # 每个唯一匹配 +1 基础分，多次出现加权
                score += min(len(matches), 5) * 1.0

        if score > 0:
            scores[category] = score

    # TF-IDF 关键词加权
    for word, weight in keywords:
        word_lower = word.lower()
        for category, patterns in _COMPILED_PATTERNS.items():
            for pattern in patterns:
                if pattern.search(word_lower):
                    scores[category] = scores.get(category, 0) + weight * 2.0
                    break

    # 归一化为百分比置信度
    if not scores:
        return [("未分类", 1.0)]

    max_score = max(scores.values())
    if max_score == 0:
        return [("未分类", 1.0)]

    normalized = [(cat, s / max_score) for cat, s in scores.items()]
    normalized.sort(key=lambda x: x[1], reverse=True)
    return normalized[:5]


def classify_paper(question_data: list[dict]) -> dict:
    """对整套试卷进行知识点分类统计"""
    category_stats: dict[str, dict] = {}

    for qd in question_data:
        classifications = classify_question(
            title=qd.get("title", ""),
            keywords=qd.get("keywords", []),
            options=qd.get("options", []),
            analysis=qd.get("analysis", ""),
        )

        qd["classifications"] = classifications

        primary = classifications[0][0] if classifications else "未分类"
        if primary not in category_stats:
            category_stats[primary] = {
                "count": 0,
                "questions": [],
                "sub_categories": {},
            }
        category_stats[primary]["count"] += 1
        category_stats[primary]["questions"].append({
            "id": qd.get("question_id", ""),
            "title": qd.get("title", "")[:80],
            "type": qd.get("question_type", ""),
        })

        # 子分类统计
        if len(classifications) > 1:
            sub = classifications[1][0]
            category_stats[primary]["sub_categories"][sub] = \
                category_stats[primary]["sub_categories"].get(sub, 0) + 1

    return {
        "by_category": category_stats,
        "total_classified": len(question_data),
    }


def cross_analysis(paper_stats_list: list[dict]) -> dict:
    """多套试卷的交叉对比分析"""
    all_categories: dict[str, list[int]] = {}
    paper_names = []

    for i, stats in enumerate(paper_stats_list):
        paper_names.append(f"试卷{i+1}")
        seen = set()
        for cat, info in stats.get("by_category", {}).items():
            if cat not in all_categories:
                all_categories[cat] = [0] * len(paper_stats_list)
            all_categories[cat][i] = info["count"]
            seen.add(cat)

        # 已经在 all_categories 但本卷没出现的置 0
        for cat in all_categories:
            if cat not in seen:
                all_categories[cat][i] = 0

    # 排序：按总出现次数降序
    sorted_cats = sorted(all_categories.items(), key=lambda x: sum(x[1]), reverse=True)

    return {
        "paper_names": paper_names,
        "cross_table": {cat: counts for cat, counts in sorted_cats},
    }


def get_paper_topic_distribution(paper_stats: dict) -> dict:
    """获取试卷的知识领域分布（聚合到大类）"""
    major_categories = {
        "数据结构": 0, "算法": 0, "操作系统": 0,
        "计算机网络": 0, "数据库": 0, "编程语言": 0,
        "设计模式": 0, "系统设计": 0,
    }

    for cat, info in paper_stats.get("by_category", {}).items():
        for major in major_categories:
            if cat.startswith(major):
                major_categories[major] += info["count"]
                break

    return major_categories
