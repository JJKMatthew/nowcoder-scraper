import os
from datetime import datetime
from collections import Counter

from analyzer.classifier import (
    classify_paper, cross_analysis, get_paper_topic_distribution,
)
from analyzer.segmenter import build_keyword_map, aggregate_keywords


def generate_report(paper_list: list, output_path: str) -> str:
    """
    生成综合分析报告。

    paper_list: list of Paper dataclass 对象
    output_path: 输出 Markdown 文件路径
    """
    all_stats = []
    all_questions_data = []

    for paper in paper_list:
        # 提取每道题的关键词
        q_data = build_keyword_map(paper.questions)
        for qd, q in zip(q_data, paper.questions):
            qd["options"] = q.options
            qd["analysis"] = q.analysis
            qd["question_type"] = q.question_type
        all_questions_data.extend(q_data)

        # 分类统计
        stats = classify_paper(q_data)
        all_stats.append({
            "paper": paper,
            "stats": stats,
            "questions": q_data,
        })

    lines = []
    _write_header(lines, paper_list)
    _write_paper_overview(lines, paper_list)
    _write_topic_heatmap(lines, all_stats, all_questions_data)
    _write_type_analysis(lines, all_questions_data)
    _write_cross_comparison(lines, all_stats)
    _write_weakness_suggestions(lines, all_stats)

    report = "\n".join(lines)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)

    return report


def _write_header(lines: list, paper_list: list):
    lines.append(f"# 牛客网笔试真题分析报告\n")
    lines.append(f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"> 分析试卷数：{len(paper_list)} 套")
    lines.append(f"> 总题量：{sum(p.total_questions for p in paper_list)} 道\n")
    lines.append("---\n")


def _write_paper_overview(lines: list, paper_list: list):
    lines.append("## 一、试卷概览\n")
    lines.append("| # | 试卷名称 | 企业 | 题量 | 时长(min) |")
    lines.append("|---|----------|------|------|-----------|")

    for i, paper in enumerate(paper_list, 1):
        lines.append(f"| {i} | {paper.title or '未知'} | {paper.company or '未知'} | {paper.total_questions} | {paper.duration_minutes} |")

    lines.append("")

    # 题型分布
    all_types: Counter = Counter()
    for paper in paper_list:
        for q in paper.questions:
            all_types[q.question_type] += 1

    lines.append("### 题型分布\n")
    lines.append("| 题型 | 数量 | 占比 |")
    lines.append("|------|------|------|")
    total = sum(all_types.values()) or 1
    type_names = {
        "single_choice": "单选题",
        "multi_choice": "多选题",
        "true_false": "判断题",
        "fill_blank": "填空题",
        "programming": "编程题",
        "short_answer": "问答题",
    }
    for t, count in all_types.most_common():
        name = type_names.get(t, t)
        lines.append(f"| {name} | {count} | {count/total*100:.1f}% |")

    lines.append("")


def _write_topic_heatmap(lines: list, all_stats: list, all_questions: list):
    lines.append("## 二、知识点热度分析\n")
    lines.append("> 数值为该知识点在所有试卷中的加权出现频率\n")

    # 聚合所有题目的关键词
    all_kw = [qd.get("keywords", []) for qd in all_questions]
    aggregated = aggregate_keywords(all_kw)

    # Top 30 高频知识点关键词
    lines.append("### 高频知识点关键词 TOP 30\n")
    lines.append("| 排名 | 关键词 | 权重 |")
    lines.append("|------|--------|------|")
    for rank, (word, score) in enumerate(aggregated[:30], 1):
        lines.append(f"| {rank} | {word} | {score:.4f} |")

    lines.append("")

    # 知识点分类统计
    lines.append("### 知识点分类统计\n")
    merged: Counter = Counter()
    for s in all_stats:
        for cat, info in s["stats"].get("by_category", {}).items():
            merged[cat] += info["count"]

    lines.append("| 知识点分类 | 出现次数 | 占比 |")
    lines.append("|------------|----------|------|")
    t = sum(merged.values()) or 1
    for cat, count in merged.most_common(30):
        lines.append(f"| {cat} | {count} | {count/t*100:.1f}% |")

    lines.append("")


def _write_type_analysis(lines: list, all_questions: list):
    lines.append("## 三、题型 × 知识点交叉分析\n")

    type_topic: dict[str, Counter] = {}
    for qd in all_questions:
        q_type = qd.get("question_type", "unknown")
        if q_type not in type_topic:
            type_topic[q_type] = Counter()
        for cat, conf in qd.get("classifications", [("未分类", 1.0)]):
            type_topic[q_type][cat] += 1

    type_names = {
        "single_choice": "单选题",
        "multi_choice": "多选题",
        "true_false": "判断题",
        "fill_blank": "填空题",
        "programming": "编程题",
        "short_answer": "问答题",
    }

    for q_type, counter in sorted(type_topic.items()):
        name = type_names.get(q_type, q_type)
        lines.append(f"### {name} — 考察知识点 TOP 5\n")
        for cat, count in counter.most_common(5):
            lines.append(f"- **{cat}**: {count} 题")
        lines.append("")


def _write_cross_comparison(lines: list, all_stats: list):
    if len(all_stats) < 2:
        return

    lines.append("## 四、多套试卷横向对比\n")

    # 知识领域分布对比
    lines.append("### 各大知识领域题量对比\n")

    distributions = []
    paper_names = []
    for s in all_stats:
        dist = get_paper_topic_distribution(s["stats"])
        distributions.append(dist)
        name = s["paper"].title or s["paper"].company or s["paper"].paper_id
        paper_names.append(name[:20])

    lines.append("| 知识领域 | " + " | ".join(paper_names) + " |")
    lines.append("|----------|" + "|".join(["------"] * len(paper_names)) + "|")

    for domain in ["数据结构", "算法", "操作系统", "计算机网络", "数据库", "编程语言", "设计模式", "系统设计"]:
        values = [str(d.get(domain, 0)) for d in distributions]
        lines.append(f"| {domain} | " + " | ".join(values) + " |")

    lines.append("")

    # 各卷侧重点分析
    lines.append("### 各卷考察侧重点\n")
    for i, s in enumerate(all_stats):
        paper = s["paper"]
        name = paper.title or paper.company or f"试卷{i+1}"
        by_cat = s["stats"].get("by_category", {})
        top_cats = sorted(by_cat.items(), key=lambda x: x[1]["count"], reverse=True)[:5]

        lines.append(f"**{name}** 主要考察: ")
        cats_str = " > ".join(f"{cat}({info['count']}题)" for cat, info in top_cats)
        lines.append(f"  {cats_str}\n")


def _write_weakness_suggestions(lines: list, all_stats: list):
    lines.append("## 五、备考建议\n")

    # 统计整体最高频的知识点分类
    merged: Counter = Counter()
    total_papers = len(all_stats)
    for s in all_stats:
        for cat, info in s["stats"].get("by_category", {}).items():
            merged[cat] += info["count"]

    lines.append("### 高频考点 TOP 10（重点复习）\n")
    for rank, (cat, count) in enumerate(merged.most_common(10), 1):
        lines.append(f"{rank}. **{cat}** — 出现 {count} 次")

    lines.append("")

    # 各领域建议
    lines.append("### 复习优先级建议\n")

    # 按大类聚合
    domain_counts: Counter = Counter()
    for cat, count in merged.items():
        for domain in ["数据结构", "算法", "操作系统", "计算机网络", "数据库", "编程语言", "设计模式", "系统设计"]:
            if cat.startswith(domain):
                domain_counts[domain] += count
                break

    total = sum(domain_counts.values()) or 1
    suggestions = {
        "数据结构": "重点复习链表、二叉树、哈希表、堆的常见操作和面试题",
        "算法": "多刷动态规划、回溯、贪心、排序搜索的经典题目",
        "操作系统": "巩固进程线程、内存管理、锁机制、IO 模型的核心概念",
        "计算机网络": "TCP/IP 协议栈、HTTP/HTTPS、DNS、TCP 拥塞控制是常考重点",
        "数据库": "深入理解索引原理、事务隔离级别、MVCC、SQL 优化",
        "编程语言": "熟悉主流语言（Java/C++）的核心机制：GC、并发模型、内存模型",
        "设计模式": "掌握常见设计模式的类图和适用场景，能手写单例、工厂等",
        "系统设计": "了解分布式基础：CAP、一致性哈希、消息队列、微服务架构",
    }

    for domain, count in domain_counts.most_common():
        pct = count / total * 100
        bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
        lines.append(f"- **{domain}** {bar} {pct:.1f}%")
        lines.append(f"  {suggestions.get(domain, '')}")

    lines.append("")
    lines.append("---")
    lines.append(f"*报告由 nowcoder-scraper 自动生成 | {datetime.now().strftime('%Y-%m-%d %H:%M')}*")
