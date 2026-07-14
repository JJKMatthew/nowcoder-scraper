import re
import logging
from typing import Optional
from urllib.parse import urlparse, parse_qs

from bs4 import BeautifulSoup

from scraper.client import HttpClient
from scraper.models import Paper, Question
from scraper.parser import QuestionParser

logger = logging.getLogger(__name__)

URL_PATTERNS = [
    re.compile(r"nowcoder\.com/exam/(?:test|complete)\?(?:.*&)?paperId=(\d+)"),
    re.compile(r"nowcoder\.com/exam/intelligentTest/question\?paperId=(\d+)"),
    re.compile(r"nowcoder\.com/paper/(\d+)"),
    re.compile(r"nowcoder\.com/test/question/(\d+)"),
    re.compile(r"nowcoder\.com/exam/company\?(?:.*&)?paperId=(\d+)"),
    re.compile(r"nowcoder\.com/exam/test/\d+/detail\?.*(?:&?)pid=(\d+)"),
]


def extract_paper_id(url: str) -> Optional[str]:
    for pattern in URL_PATTERNS:
        m = pattern.search(url)
        if m:
            return m.group(1)

    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    for key in ("paperId", "paper_id", "id", "pid"):
        if key in params:
            return params[key][0]

    return None


def extract_test_id(url: str) -> Optional[str]:
    m = re.search(r"nowcoder\.com/exam/test/(\d+)", url)
    if m:
        return m.group(1)
    return None


class PaperScraper:
    GATEWAY_API = "https://gw-c.nowcoder.com/api/sparta/test/detail"

    def __init__(self, client: HttpClient):
        self.client = client
        self.parser = QuestionParser()

    def scrape(self, url: str) -> Paper:
        paper_id = extract_paper_id(url)
        if not paper_id:
            raise ValueError(f"无法从 URL 中提取试卷 ID: {url}")
        test_id = extract_test_id(url)

        paper = Paper(paper_id=paper_id, url=url)

        data = self._try_gateway_api(paper_id, test_id)
        if data:
            paper = self._parse_gateway_response(paper, data)
        else:
            self._scrape_from_html(paper)

        logger.info(f"爬取完成: {paper.title} | {len(paper.questions)} 道题")
        return paper

    def _try_gateway_api(self, paper_id: str, test_id: Optional[str]) -> Optional[dict]:
        if not test_id:
            return None
        try:
            resp = self.client.post(
                self.GATEWAY_API,
                json={"paperId": int(paper_id), "testId": int(test_id)},
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("code") == 0 and "data" in data:
                    return data["data"]
        except Exception as e:
            logger.warning(f"Gateway API 失败: {e}")
        return None

    def _parse_gateway_response(self, paper: Paper, data: dict) -> Paper:
        summary = data.get("paperSummary", {})
        paper.title = summary.get("paperName", "")
        paper.total_questions = summary.get("questionCount", 0)
        paper.duration_minutes = summary.get("duration", 0)

        company_text = summary.get("companyExtraText", "")
        m = re.search(r"(\S+?)校招", paper.title)
        if m:
            paper.company = m.group(1)
        elif not paper.company:
            paper.company = ""

        for q_data in data.get("paperQuestionDetails", []):
            try:
                q = self.parser.parse_from_api(self._normalize_question(q_data))
                paper.questions.append(q)
            except Exception as e:
                logger.warning(f"解析题目失败: {e}")

        return paper

    def _normalize_question(self, q: dict) -> dict:
        options = []
        for opt in (q.get("chooseAnswer") or []):
            options.append({
                "content": opt.get("content", ""),
                "position": opt.get("position", 0),
            })
        return {
            "questionId": q.get("id"),
            "type": q.get("type"),
            "title": q.get("content", q.get("title", "")),
            "options": options,
            "answer": "",
            "analysis": "",
        }

    def _scrape_from_html(self, paper: Paper) -> None:
        resp = self.client.get(paper.url)
        soup = BeautifulSoup(resp.text, "lxml")

        for script in soup.find_all("script"):
            script_text = script.string or ""
            if "window.__INITIAL_STATE__" in script_text:
                import json as _json
                m = re.search(r"window\.__INITIAL_STATE__\s*=\s*({.*?});", script_text, re.DOTALL)
                if m:
                    try:
                        state = _json.loads(m.group(1))
                        paper_info = state.get("paperDetail", state.get("paperInfo", {}))
                        paper.title = paper_info.get("paperName", paper_info.get("title", ""))
                        paper.company = paper_info.get("companyName", "")
                        paper.total_questions = paper_info.get("questionCount", 0)
                        paper.duration_minutes = paper_info.get("limitTime", 0)

                        questions_data = state.get("questionList", state.get("questions", []))
                        for qd in questions_data:
                            q = self.parser.parse_from_api(qd)
                            paper.questions.append(q)
                        return
                    except Exception:
                        pass

        title_el = soup.select_one(".paper-title, .exam-title, h1, .test-title")
        if title_el:
            paper.title = title_el.get_text(strip=True)

        company_el = soup.select_one(".company-name, .paper-company")
        if company_el:
            paper.company = company_el.get_text(strip=True)

        question_blocks = soup.select(
            ".question-item, .subject-item, .exam-question, [class*='question']"
        )
        if not question_blocks:
            question_blocks = soup.select(".test-paper .item, .paper-content > div")

        for block in question_blocks:
            try:
                q = self.parser.parse_from_html(block)
                if q and q.title.strip():
                    paper.questions.append(q)
            except Exception as e:
                logger.warning(f"HTML 题目解析失败: {e}")

        paper.total_questions = len(paper.questions)
