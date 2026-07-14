#!/usr/bin/env python3
import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Optional

import yaml
from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

from scraper import HttpClient, PaperScraper
from scraper.models import Paper, Question
from analyzer.reporter import generate_report

console = Console()

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(console=console, rich_tracebacks=True)],
)
logger = logging.getLogger("nowcoder-scraper")


def load_config(config_path: str = "config.yaml") -> dict:
    if not os.path.exists(config_path):
        console.print(f"[red]配置文件不存在: {config_path}[/red]")
        console.print("请创建 config.yaml 并填入 Cookie 和目标 URL")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def parse_cookies(cookie_str: str) -> dict:
    """解析 Cookie 字符串或 YAML 字典为 dict"""
    if isinstance(cookie_str, dict):
        return cookie_str
    if not cookie_str or not cookie_str.strip():
        return {}
    cookies = {}
    for item in cookie_str.split(";"):
        item = item.strip()
        if "=" in item:
            key, value = item.split("=", 1)
            cookies[key.strip()] = value.strip()
    return cookies


def cmd_scrape(args, config: dict):
    cookies = parse_cookies(config.get("cookies", ""))
    if not cookies:
        console.print("[red]错误: 未配置 Cookie，请在 config.yaml 中填写[/red]")
        console.print("获取方式: 浏览器 F12 → Application → Cookies → 复制所有")
        sys.exit(1)

    delay = config.get("request_delay", 2.0)
    max_retries = config.get("max_retries", 3)

    client = HttpClient(cookies=cookies, delay=delay, max_retries=max_retries)
    scraper = PaperScraper(client)

    urls = []
    if args.url:
        urls = [args.url]
    elif args.all:
        urls = config.get("papers", [])
        if not urls:
            console.print("[red]错误: config.yaml 中 papers 列表为空[/red]")
            sys.exit(1)

    output_dir = config.get("output", {}).get("raw_dir", "output/raw")
    os.makedirs(output_dir, exist_ok=True)

    for url in urls:
        console.print(f"\n[bold cyan]正在爬取: {url}[/bold cyan]")
        try:
            paper = scraper.scrape(url)
            filename = f"{paper.paper_id}_{paper.title or 'unknown'}.json"
            filename = "".join(c for c in filename if c.isalnum() or c in "._-")
            filepath = os.path.join(output_dir, filename)
            paper.to_json(filepath)
            console.print(f"[green]✓ 已保存: {filepath}[/green]")

            # 打印简要统计
            table = Table(title=f"试卷: {paper.title or paper.paper_id}")
            table.add_column("题型", style="cyan")
            table.add_column("数量", style="magenta")
            from collections import Counter
            type_counts = Counter(q.question_type for q in paper.questions)
            type_names = {
                "single_choice": "单选题", "multi_choice": "多选题",
                "true_false": "判断题", "fill_blank": "填空题",
                "programming": "编程题", "short_answer": "问答题",
            }
            for t, c in type_counts.most_common():
                table.add_row(type_names.get(t, t), str(c))
            table.add_row("[bold]总计[/bold]", f"[bold]{len(paper.questions)}[/bold]")
            console.print(table)

        except Exception as e:
            console.print(f"[red]爬取失败: {e}[/red]")
            logger.exception("爬取异常")


def cmd_analyze(args, config: dict):
    raw_dir = config.get("output", {}).get("raw_dir", "output/raw")
    if not os.path.isdir(raw_dir):
        console.print(f"[red]原始数据目录不存在: {raw_dir}[/red]")
        console.print("请先运行 scrape 命令爬取试卷数据")
        sys.exit(1)

    json_files = sorted(Path(raw_dir).glob("*.json"))
    if not json_files:
        console.print(f"[red]目录 {raw_dir} 中没有 JSON 文件[/red]")
        sys.exit(1)

    console.print(f"[bold]加载试卷数据...[/bold]")
    papers = []
    for fp in json_files:
        try:
            paper = Paper.from_json(str(fp))
            papers.append(paper)
            console.print(f"  ✓ {fp.name} — {len(paper.questions)} 题")
        except Exception as e:
            console.print(f"[yellow]  跳过 {fp.name}: {e}[/yellow]")

    if not papers:
        console.print("[red]没有可分析的试卷[/red]")
        sys.exit(1)

    console.print(f"\n[bold]开始分析 {len(papers)} 套试卷...[/bold]")
    report_dir = config.get("output", {}).get("report_dir", "output/reports")
    os.makedirs(report_dir, exist_ok=True)

    from datetime import datetime
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(report_dir, f"analysis_report_{timestamp}.md")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("[cyan]分析中...[/cyan]", total=None)
        report = generate_report(papers, report_path)
        progress.remove_task(task)

    console.print(f"[green]✓ 报告已生成: {report_path}[/green]")

    # 打印报告摘要
    console.print(f"\n[bold]报告摘要:[/bold]")
    console.print(report[:2000])


def cmd_run(args, config: dict):
    """先爬取后分析"""
    cmd_scrape(args, config)

    # 模拟 --all 行为
    args.all = True
    cmd_analyze(args, config)


def main():
    parser = argparse.ArgumentParser(
        description="牛客网真题爬虫 + 知识点分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py scrape --url "https://www.nowcoder.com/exam/test?paperId=12345"
  python main.py scrape --all
  python main.py analyze
  python main.py run --all
        """,
    )

    parser.add_argument("-c", "--config", default="config.yaml", help="配置文件路径 (默认: config.yaml)")

    sub = parser.add_subparsers(dest="command", help="子命令")

    p_scrape = sub.add_parser("scrape", help="爬取试卷")
    p_scrape.add_argument("--url", help="单个试卷 URL")
    p_scrape.add_argument("--all", action="store_true", help="爬取配置文件中所有试卷")
    p_scrape.set_defaults(func=cmd_scrape)

    p_analyze = sub.add_parser("analyze", help="分析已爬取的试卷并生成报告")
    p_analyze.set_defaults(func=cmd_analyze)

    p_run = sub.add_parser("run", help="一键爬取+分析")
    p_run.add_argument("--url", help="单个试卷 URL")
    p_run.add_argument("--all", action="store_true", help="爬取+分析配置文件中所有试卷")
    p_run.set_defaults(func=cmd_run)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(0)

    config = load_config(args.config)
    args.func(args, config)


if __name__ == "__main__":
    main()
