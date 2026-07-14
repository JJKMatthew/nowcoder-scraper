import re
import logging
from typing import Optional

from bs4 import BeautifulSoup, Tag

from scraper.models import Question

logger = logging.getLogger(__name__)

# 题目类型识别关键词
TYPE_PATTERNS = {
    "single_choice": re.compile(r"(单选题|单项选择|单选)"),
    "multi_choice": re.compile(r"(多选题|多项选择|多选|不定项)"),
    "true_false": re.compile(r"(判断题|判断)"),
    "fill_blank": re.compile(r"(填空题|填空)"),
    "programming": re.compile(r"(编程题|编程|算法题|代码题)"),
    "short_answer": re.compile(r"(问答题|简答题|问答|简答)"),
}


class QuestionParser:

    def parse_from_html(self, element: Tag) -> Optional[Question]:
        html_str = str(element)
        question_id = element.get("data-id", element.get("data-question-id", ""))

        # 提取题目正文
        title_el = element.select_one(
            ".question-title, .subject-title, .question-content, .title, .q-content"
        )
        title = title_el.get_text("\n", strip=True) if title_el else ""

        if not title:
            # 尝试直接从元素获取文本
            title = element.get_text("\n", strip=True)

        # 识别题型
        q_type = self._detect_type(title)

        # 提取选项
        options = []
        option_els = element.select(
            ".option, .subject-option, .answer-option, .q-option, li, .choice-item"
        )
        for opt in option_els:
            text = opt.get_text(strip=True)
            if text and len(text) < 500:
                options.append(text)

        # 如果没有 .option 类名，尝试匹配 A. B. C. D. 模式
        if not options:
            options = self._extract_options_from_text(title)

        # 提取答案
        answer = ""
        answer_el = element.select_one(
            ".answer, .correct-answer, .right-answer, .question-answer, [class*='answer']"
        )
        if answer_el:
            answer = answer_el.get_text(strip=True)

        # 提取解析
        analysis = ""
        analysis_el = element.select_one(
            ".analysis, .explain, .question-analysis, .solution, [class*='analysis']"
        )
        if analysis_el:
            analysis = analysis_el.get_text(strip=True)

        return Question(
            question_id=question_id,
            question_type=q_type,
            title=title,
            options=options,
            answer=answer,
            analysis=analysis,
            raw_html=html_str,
        )

    def parse_from_api(self, data: dict) -> Question:
        question_id = str(data.get("questionId", data.get("id", data.get("question_id", ""))))
        title = data.get("questionTitle", data.get("title", data.get("questionName", "")))
        title = self._clean_html(title)

        q_type = self._detect_type(title)
        api_type = data.get("questionType", data.get("type", ""))
        q_type = self._normalize_type(api_type) or q_type

        options = []
        raw_options = data.get("options", data.get("optionList", data.get("answerList", [])))
        if isinstance(raw_options, list):
            for opt in raw_options:
                if isinstance(opt, dict):
                    text = opt.get("content", opt.get("optionContent", opt.get("text", "")))
                    options.append(self._clean_html(text))
                elif isinstance(opt, str):
                    options.append(self._clean_html(opt))

        answer = ""
        raw_answer = data.get("answer", data.get("correctAnswer", data.get("rightAnswer", "")))
        if isinstance(raw_answer, list):
            answer = ", ".join(str(a) for a in raw_answer)
        elif isinstance(raw_answer, dict):
            answer = raw_answer.get("content", str(raw_answer))
        else:
            answer = str(raw_answer) if raw_answer else ""

        analysis = ""
        raw_analysis = data.get("analysis", data.get("explain", data.get("solution", "")))
        if isinstance(raw_analysis, str):
            analysis = self._clean_html(raw_analysis)
        elif isinstance(raw_analysis, dict):
            analysis = raw_analysis.get("content", "")

        tags = []
        raw_tags = data.get("tags", data.get("knowledgePoints", data.get("knowledgeList", [])))
        if isinstance(raw_tags, list):
            for t in raw_tags:
                if isinstance(t, dict):
                    tags.append(t.get("name", t.get("tagName", "")))
                elif isinstance(t, str):
                    tags.append(t)

        return Question(
            question_id=question_id,
            question_type=q_type,
            title=title,
            options=options,
            answer=answer,
            analysis=analysis,
            tags=tags,
        )

    def _detect_type(self, text: str) -> str:
        for q_type, pattern in TYPE_PATTERNS.items():
            if pattern.search(text):
                return q_type
        # 默认判断逻辑：有 A. B. C. D. 模式的为选择题
        if re.search(r"[A-D][\.\．、]\s*\S", text):
            return "single_choice"
        if re.search(r"(写出|编写|实现|请?用?代码)", text):
            return "programming"
        return "short_answer"

    def _normalize_type(self, raw_type: str) -> Optional[str]:
        if not raw_type:
            return None
        raw_type = str(raw_type).lower()
        mapping = {
            "1": "single_choice",
            "2": "multi_choice",
            "3": "true_false",
            "4": "programming",
            "5": "fill_blank",
            "6": "short_answer",
            "single": "single_choice",
            "single_choice": "single_choice",
            "multi": "multi_choice",
            "multi_choice": "multi_choice",
            "judge": "true_false",
            "true_false": "true_false",
            "fill": "fill_blank",
            "fill_blank": "fill_blank",
            "programming": "programming",
            "code": "programming",
            "short": "short_answer",
            "short_answer": "short_answer",
            "essay": "short_answer",
        }
        return mapping.get(raw_type)

    @staticmethod
    def _clean_html(text: str) -> str:
        if not text:
            return ""
        # 去除常见 HTML 标签
        text = re.sub(r"<br\s*/?>", "\n", text)
        text = re.sub(r"<[^>]+>", "", text)
        text = text.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">")
        text = text.replace("&amp;", "&").replace("&quot;", '"')
        return text.strip()

    @staticmethod
    def _extract_options_from_text(text: str) -> list[str]:
        """从题目文本中提取 A. B. C. D. 选项"""
        # 匹配中文/英文分隔的选项
        parts = re.split(r"\n(?=[A-D][\.\．、])", text)
        if len(parts) <= 1:
            return []
        return [p.strip() for p in parts if re.match(r"[A-D][\.\．、]", p.strip())]
