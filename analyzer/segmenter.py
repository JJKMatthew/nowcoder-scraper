import re
import logging
from collections import Counter
from typing import Optional

import jieba
import jieba.analyse
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from analyzer.knowledge_base import IT_DICT

logger = logging.getLogger(__name__)

# 加载 IT 专业词典到 jieba
for word in IT_DICT:
    jieba.add_word(word)

# jieba 停用词
_STOP_WORDS = set("""
的 了 在 是 我 有 和 就 不 人 都 一 一个 上 也 很 到 说 要 去 你
会 着 没有 看 好 自己 这 他 她 它 们 那 些 什么 而 为 所以 因为
可以 及 与 或 当 被 从 对 但 如果 虽然 然而 因此 此外
以下 其中 关于 以及 是否 已经 那么 通过 之后 之前
请 描述 简述 写出 实现 编写 给定 要求 输出 输入
正确 错误 选项 题目 解析 答案 选择 属于 说法 正确的是 错误的是
下列 哪 哪些 的是 本题 考察 考查 分值 难度
""".split())

# 包含、包括、除了 这些词在选择题中很常见
_ADDITIONAL_STOP = {"包含", "包括", "除了", "下列", "哪些", "哪个"}
_STOP_WORDS.update(_ADDITIONAL_STOP)


def tokenize(text: str) -> list[str]:
    """对文本进行分词，过滤停用词和单字"""
    cleaned = re.sub(r"[^一-鿿\w\+\#\.\-]", " ", text)
    words = jieba.cut(cleaned)
    return [w.strip() for w in words if w.strip() and w.strip() not in _STOP_WORDS and len(w.strip()) >= 2]


def extract_keywords_tfidf(documents: list[str], top_k: int = 10) -> list[list[tuple[str, float]]]:
    """使用 TF-IDF 从多个文档中提取关键词"""
    if not documents:
        return []

    vectorizer = TfidfVectorizer(
        tokenizer=tokenize,
        token_pattern=None,
        max_df=0.85,
        min_df=1,
        max_features=500,
    )

    try:
        tfidf_matrix = vectorizer.fit_transform(documents)
    except ValueError:
        return []

    feature_names = vectorizer.get_feature_names_out()
    results = []

    for i in range(tfidf_matrix.shape[0]):
        row = tfidf_matrix[i].toarray().flatten()
        indices = row.argsort()[::-1][:top_k]
        keywords = [(feature_names[j], float(row[j])) for j in indices if row[j] > 0]
        results.append(keywords)

    return results


def extract_keywords_jieba(text: str, top_k: int = 10) -> list[tuple[str, float]]:
    """使用 jieba 的 TF-IDF 算法提取单个文本的关键词"""
    if not text:
        return []

    try:
        keywords = jieba.analyse.extract_tags(
            text, topK=top_k, withWeight=True,
            allowPOS=("n", "nr", "ns", "nt", "nz", "v", "vn", "eng"),
        )
        return [(w, float(s)) for w, s in keywords]
    except Exception:
        return []


def aggregate_keywords(all_keywords: list[list[tuple[str, float]]]) -> list[tuple[str, float]]:
    """聚合多个文档的关键词，按出现次数加权"""
    counter: Counter = Counter()
    for kw_list in all_keywords:
        for word, score in kw_list:
            counter[word] += score

    total = sum(counter.values()) if counter else 1
    return [(word, count / total) for word, count in counter.most_common(50)]


def build_keyword_map(questions: list) -> list[dict]:
    """为每道题提取关键词，返回带有关键词的题目数据"""
    # 组装每道题的分析文本（题目 + 选项 + 解析）
    docs = []
    for q in questions:
        parts = [q.title]
        for opt in q.options:
            parts.append(opt)
        if q.analysis:
            parts.append(q.analysis)
        docs.append(" ".join(parts))

    # TF-IDF 提取关键词
    tfidf_results = extract_keywords_tfidf(docs)

    result = []
    for i, q in enumerate(questions):
        kw_list = tfidf_results[i] if i < len(tfidf_results) else []
        kw_dict = {w: s for w, s in kw_list}
        result.append({
            "question_id": q.question_id,
            "title": q.title,
            "question_type": q.question_type,
            "keywords": kw_list,
            "keyword_dict": kw_dict,
        })
    return result
