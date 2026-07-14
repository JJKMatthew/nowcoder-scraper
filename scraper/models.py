from dataclasses import dataclass, field, asdict
from typing import Optional
import json


@dataclass
class Question:
    question_id: str
    question_type: str          # single_choice / multi_choice / true_false / fill_blank / programming / short_answer
    title: str                  # 题目正文（已清洗 HTML 标签）
    options: list[str] = field(default_factory=list)
    answer: str = ""            # 正确答案
    analysis: str = ""          # 解析
    tags: list[str] = field(default_factory=list)  # 知识点标签（爬取时为空，分析后填充）
    raw_html: str = ""          # 保留原始 HTML 以防需要回退


@dataclass
class Paper:
    paper_id: str
    url: str
    title: str = ""
    company: str = ""
    total_questions: int = 0
    duration_minutes: int = 0
    questions: list[Question] = field(default_factory=list)

    def to_json(self, path: str) -> None:
        data = asdict(self)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, path: str) -> "Paper":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        questions = [Question(**q) for q in data.pop("questions", [])]
        return cls(**data, questions=questions)
