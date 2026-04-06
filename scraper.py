"""
scraper.py — Main entry point for the AI Agent Analyst system.

Usage:
  python scraper.py crawl          # Crawl job postings only
  python scraper.py analyze        # Analyze existing raw data
  python scraper.py run            # Full pipeline (crawl + analyze)  
  python scraper.py serve          # Start the dashboard server
  python scraper.py all            # Full pipeline + serve
"""
import argparse
import asyncio
import json
import logging
import os
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import RAW_JOBS_FILE, SKILL_MATRIX_FILE, REPORT_FILE, DASHBOARD_PORT
from agents.crawler_agent import crawl_all_sources, save_raw_jobs
from agents.analyzer_agent import analyze_jobs, save_analysis


def cmd_crawl(max_pages: int = 5):
    """Crawl all job sources."""
    print("\n" + "="*60)
    print("  🕷️   AI Agent Analyst — Job Crawler")
    print("="*60)
    jobs = asyncio.run(crawl_all_sources(max_pages=max_pages))
    save_raw_jobs(jobs)
    print(f"\n✅ Crawled {len(jobs)} jobs → {RAW_JOBS_FILE}")
    return jobs


def cmd_analyze():
    """Analyze raw job data."""
    print("\n" + "="*60)
    print("  🧠  AI Agent Analyst — Skill Analyzer")
    print("="*60)
    
    if not os.path.exists(RAW_JOBS_FILE):
        print(f"❌ No raw data found at {RAW_JOBS_FILE}. Run 'crawl' first.")
        sys.exit(1)
    
    with open(RAW_JOBS_FILE, "r", encoding="utf-8") as f:
        jobs = json.load(f)
    
    print(f"📂 Loaded {len(jobs)} jobs from disk")
    result = analyze_jobs(jobs)
    save_analysis(result)
    
    # Print summary
    print("\n" + "="*60)
    print("  📊  SKILL DEMAND MATRIX — TOP 30")
    print("="*60)
    for i, skill in enumerate(result["skill_matrix"][:30], 1):
        bar_len = int(skill["demand_percentage"] / 2)
        bar = "█" * bar_len + "░" * (25 - bar_len)
        print(f"  {i:2}. {skill['skill']:<28} {bar} {skill['demand_percentage']:5.1f}%  [{skill['category']}]")
    
    print("\n" + "="*60)
    print("  📂  BY DOMAIN")
    print("="*60)
    for domain, data in result["domain_analysis"].items():
        top_skills = ", ".join([s["skill"] for s in data["top_skills"][:5]])
        print(f"  {domain:<20} ({data['job_count']:4} jobs) → {top_skills}")
    
    return result


def cmd_serve():
    """Start the dashboard web server."""
    from agents.orchestrator import app
    print("\n" + "="*60)
    print(f"  🌐  Dashboard: http://localhost:{DASHBOARD_PORT}")
    print(f"  📡  API:       http://localhost:{DASHBOARD_PORT}/api")
    print("="*60 + "\n")
    app.run(host="0.0.0.0", port=DASHBOARD_PORT, debug=False, threaded=True)


def cmd_all(max_pages: int = 5):
    """Run full pipeline then serve dashboard."""
    cmd_crawl(max_pages=max_pages)
    cmd_analyze()
    cmd_serve()


def main():
    parser = argparse.ArgumentParser(
        description="AI Agent Analyst — Skill Demand Matrix Builder",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  crawl    Crawl job postings from ITViec, TopCV, TopDev, VietnamWorks
  analyze  Analyze raw data and build skill demand matrix
  run      Crawl + Analyze (no server)
  serve    Start the interactive dashboard server
  all      Crawl + Analyze + Serve (full stack)

Examples:
  python scraper.py crawl --pages 10
  python scraper.py analyze
  python scraper.py serve
  python scraper.py all --pages 5
        """
    )
    parser.add_argument("command", choices=["crawl", "analyze", "run", "serve", "all"])
    parser.add_argument("--pages", type=int, default=5, help="Max pages to crawl per source (default: 5)")
    
    args = parser.parse_args()
    
    if args.command == "crawl":
        cmd_crawl(max_pages=args.pages)
    elif args.command == "analyze":
        cmd_analyze()
    elif args.command == "run":
        cmd_crawl(max_pages=args.pages)
        cmd_analyze()
    elif args.command == "serve":
        cmd_serve()
    elif args.command == "all":
        cmd_all(max_pages=args.pages)


if __name__ == "__main__":
    main()
