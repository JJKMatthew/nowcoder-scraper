import time
import random
import logging
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


class HttpClient:
    def __init__(self, cookies: dict[str, str], delay: float = 2.0, max_retries: int = 3):
        self.delay = delay
        self._last_request_time = 0.0

        self.session = requests.Session()
        self.session.cookies.update(cookies)
        self.session.headers.update({
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "Referer": "https://www.nowcoder.com/",
            "Connection": "keep-alive",
            "Cache-Control": "max-age=0",
        })

        retry_strategy = Retry(
            total=max_retries,
            backoff_factor=1.0,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def _rate_limit(self) -> None:
        elapsed = time.time() - self._last_request_time
        if elapsed < self.delay:
            jitter = random.uniform(0, self.delay * 0.5)
            sleep_time = self.delay - elapsed + jitter
            time.sleep(sleep_time)
        self._last_request_time = time.time()

    def get(self, url: str, params: Optional[dict] = None) -> requests.Response:
        self._rate_limit()
        self.session.headers["User-Agent"] = random.choice(USER_AGENTS)
        logger.info(f"GET {url}")
        resp = self.session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        return resp

    def post(self, url: str, data: Optional[dict] = None, json: Optional[dict] = None) -> requests.Response:
        self._rate_limit()
        self.session.headers["User-Agent"] = random.choice(USER_AGENTS)
        logger.info(f"POST {url}")
        resp = self.session.post(url, data=data, json=json, timeout=30)
        resp.raise_for_status()
        return resp
