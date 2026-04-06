"""
Crawler Agent — dùng crawl4ai (headless Patchright) để crawl job postings.
Dùng JS-based extraction sau khi page render xong, bypass Cloudflare + JS SPAs.
"""
import asyncio
import json
import logging
import os
import re
import sys
from datetime import datetime

from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import REQUEST_DELAY, MAX_PAGES, RAW_JOBS_FILE

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("CrawlerAgent")


def make_job(source, title, company="", location="", salary="",
             description="", requirements="", tech_tags=None, url="") -> dict:
    return {
        "id": f"{source}_{abs(hash(url or title))}",
        "title": title.strip(),
        "company": company.strip(),
        "location": location.strip() or "Vietnam",
        "salary": salary.strip(),
        "description": description.strip(),
        "requirements": requirements.strip(),
        "tech_tags": [t.strip() for t in (tech_tags or []) if t and t.strip()],
        "source": source,
        "url": url,
        "crawled_at": datetime.now().isoformat(),
    }


# ─── ITViec ──────────────────────────────────────────────────────────────────
# JS snippet chạy trong browser để extract job cards sau khi render xong
ITVIEC_EXTRACT_JS = """
(function() {
    const cards = document.querySelectorAll('div.job-card');
    const jobs = [];
    cards.forEach(card => {
        const h3 = card.querySelector('h3[data-search--job-selection-target="jobTitle"]');
        if (!h3) return;
        
        const title = h3.innerText.trim();
        const url   = h3.getAttribute('data-url') || '';
        
        // Company: a[href^="/companies/"]
        const companyEl = card.querySelector('a[href*="/companies/"]');
        const company = companyEl ? companyEl.innerText.trim() : '';
        
        // Location: text gần icon location (class chứa "city" hay text sau svg)
        const locationEl = card.querySelector('.city-name, [class*="location"], [class*="address"]');
        const location = locationEl ? locationEl.innerText.trim() : 'Vietnam';
        
        // Salary: div.salary
        const salaryEl = card.querySelector('.salary, [class*="salary"]');
        const salary = salaryEl ? salaryEl.innerText.replace(/\\s+/g,' ').trim() : '';
        
        // Tags: các a href chứa "/it-jobs" hoặc "skill" (bỏ link company, title)
        const tagEls = card.querySelectorAll('a[href*="/it-jobs?"][class*="tag"], a[href*="skill"], span.tag-item');
        const tags = Array.from(tagEls).map(a => a.innerText.trim()).filter(t => t.length > 0);
        
        if (title) jobs.push({ title, url, company, location, salary, tags });
    });
    return JSON.stringify(jobs);
})()
"""


async def crawl_itviec(crawler: AsyncWebCrawler, max_pages: int) -> list[dict]:
    jobs = []
    logger.info("🕷️  Crawling ITViec...")

    for page in range(1, max_pages + 1):
        url = f"https://itviec.com/it-jobs?page={page}"
        config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            page_timeout=35000,
            delay_before_return_html=3.5,
            js_code="window.scrollTo(0, document.body.scrollHeight);",
        )
        try:
            result = await crawler.arun(url=url, config=config)
            if not result.success:
                logger.warning(f"ITViec page {page}: {result.error_message}")
                break

            # BS4 parse từ rendered HTML
            soup = BeautifulSoup(result.html or "", "html.parser")
            cards = soup.find_all("div", class_="job-card")

            if not cards:
                logger.info(f"ITViec: no more cards on page {page}")
                break

            page_jobs = []
            for card in cards:
                h3 = card.find("h3", {"data-search--job-selection-target": "jobTitle"})
                if not h3:
                    continue
                title   = h3.get_text(strip=True)
                job_url = h3.get("data-url", "")

                company_a = card.find("a", href=re.compile(r"/companies/"))
                company   = company_a.get_text(strip=True) if company_a else ""

                # Location: tìm text sau icon pin
                loc_el  = card.find(class_=re.compile(r"city|location|address"))
                location = loc_el.get_text(strip=True) if loc_el else "Vietnam"

                # Salary div.salary
                sal_el  = card.find(class_=re.compile(r"\bsalary\b"))
                salary  = sal_el.get_text(" ", strip=True) if sal_el else ""

                # Tags: a href chứa /it-jobs? với class tag
                tag_links = card.find_all("a", href=re.compile(r"/it-jobs\?"))
                tags = [a.get_text(strip=True) for a in tag_links if a.get_text(strip=True)]
                # Fallback: span.tag-item
                if not tags:
                    tag_spans = card.find_all("span", class_=re.compile(r"tag"))
                    tags = [s.get_text(strip=True) for s in tag_spans]

                if title:
                    page_jobs.append(make_job(
                        source="itviec", title=title, company=company,
                        location=location, salary=salary, tech_tags=tags, url=job_url
                    ))

            jobs.extend(page_jobs)
            logger.info(f"  ✅ ITViec page {page}: +{len(page_jobs)} jobs (total: {len(jobs)})")
            await asyncio.sleep(REQUEST_DELAY)

        except Exception as e:
            logger.error(f"ITViec page {page} error: {e}")
            break

    return jobs


# ─── TopCV ───────────────────────────────────────────────────────────────────
async def crawl_topcv(crawler: AsyncWebCrawler, max_pages: int) -> list[dict]:
    jobs = []
    logger.info("🕷️  Crawling TopCV...")

    for page in range(1, max_pages + 1):
        url = f"https://www.topcv.vn/tim-viec-lam-it?page={page}"
        config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            page_timeout=35000,
            delay_before_return_html=3.5,
        )
        try:
            result = await crawler.arun(url=url, config=config)
            if not result.success:
                break

            soup = BeautifulSoup(result.html or "", "html.parser")

            # h3.title chứa job title; parent div là job card
            h3s = soup.find_all("h3", class_="title")
            if not h3s:
                logger.info(f"TopCV: no jobs on page {page}")
                break

            page_jobs = []
            for h3 in h3s:
                title   = h3.get_text(strip=True)
                # Link job detail: a[href*='.html'] nếu có
                title_a = h3.find("a") or h3.find_parent("a")
                job_url = ""
                if title_a and title_a.name == "a":
                    job_url = title_a.get("href", "")
                elif title_a:
                    parent_a = h3.find_parent("a")
                    job_url = parent_a.get("href", "") if parent_a else ""
                if job_url and not job_url.startswith("http"):
                    job_url = "https://www.topcv.vn" + job_url

                # Card container: đi lên vài cấp để tìm company, salary, tags
                card = h3.parent
                for _ in range(4):
                    if card and len(card.find_all("h3", class_="title")) == 1:
                        break
                    card = card.parent if card else None
                if not card:
                    card = h3.parent

                company_el = card.select_one(".company, a.company-name, .employer")
                salary_el  = card.select_one(".salary, [class*='salary']")
                loc_el     = card.select_one(".address, .location")
                tag_els    = card.select(".label-content, .tag-item, span.tag")

                if title:
                    page_jobs.append(make_job(
                        source="topcv",
                        title=title,
                        company=company_el.get_text(strip=True) if company_el else "",
                        location=loc_el.get_text(strip=True) if loc_el else "Vietnam",
                        salary=salary_el.get_text(strip=True) if salary_el else "",
                        tech_tags=[t.get_text(strip=True) for t in tag_els],
                        url=job_url,
                    ))

            jobs.extend(page_jobs)
            logger.info(f"  ✅ TopCV page {page}: +{len(page_jobs)} jobs (total: {len(jobs)})")
            await asyncio.sleep(REQUEST_DELAY)

        except Exception as e:
            logger.error(f"TopCV p{page}: {e}")
            break

    return jobs


# ─── TopDev ──────────────────────────────────────────────────────────────────
async def crawl_topdev(crawler: AsyncWebCrawler, max_pages: int) -> list[dict]:
    jobs = []
    logger.info("🕷️  Crawling TopDev...")

    for page in range(1, max_pages + 1):
        url = f"https://topdev.vn/viec-lam-it?page={page}"
        config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            page_timeout=40000,
            delay_before_return_html=4.0,
            js_code="window.scrollTo(0, document.body.scrollHeight);",
        )
        try:
            result = await crawler.arun(url=url, config=config)
            if not result.success:
                logger.warning(f"TopDev page {page}: {result.error_message}")
                break

            soup = BeautifulSoup(result.html or "", "html.parser")

            # TopDev có thể dùng nhiều structure khác nhau
            cards = (soup.select("[class*='JobCard']") or
                     soup.select(".job-item") or
                     soup.select("article"))

            if not cards:
                logger.info(f"TopDev: no cards on page {page}, trying markdown...")
                # Fallback: extract từ markdown
                md = result.markdown or ""
                titles = re.findall(r"\*\*([^\*]{10,80}(?:Engineer|Developer|Analyst|Architect|Manager|Designer)[^\*]*)\*\*", md)
                for t in titles[:20]:
                    jobs.append(make_job(source="topdev", title=t, url=url))
                break

            page_jobs = []
            for card in cards:
                # Thử nhiều selector
                title_el = (card.select_one("h3 a, h2 a, .job-name a, [class*='title'] a") or
                            card.select_one("h3, h2, [class*='job-title']"))
                if not title_el:
                    continue
                title   = title_el.get_text(strip=True)
                job_url = title_el.get("href", "") if title_el.name == "a" else ""
                if job_url and not job_url.startswith("http"):
                    job_url = "https://topdev.vn" + job_url

                company_el = card.select_one(".company-name, [class*='company']")
                salary_el  = card.select_one(".salary, [class*='salary'], [class*='remuneration']")
                loc_el     = card.select_one(".location, [class*='location'], [class*='address']")
                tag_els    = card.select(".tag, span.tag, [class*='skill']")

                if title and len(title) > 3:
                    page_jobs.append(make_job(
                        source="topdev",
                        title=title,
                        company=company_el.get_text(strip=True) if company_el else "",
                        location=loc_el.get_text(strip=True) if loc_el else "Vietnam",
                        salary=salary_el.get_text(strip=True) if salary_el else "",
                        tech_tags=[t.get_text(strip=True) for t in tag_els],
                        url=job_url,
                    ))

            jobs.extend(page_jobs)
            logger.info(f"  ✅ TopDev page {page}: +{len(page_jobs)} (total: {len(jobs)})")
            await asyncio.sleep(REQUEST_DELAY)

        except Exception as e:
            logger.error(f"TopDev page {page}: {e}")
            break

    return jobs


# ─── VietnamWorks ─────────────────────────────────────────────────────────────
async def crawl_vietnamworks(crawler: AsyncWebCrawler, max_pages: int) -> list[dict]:
    jobs = []
    logger.info("🕷️  Crawling VietnamWorks...")

    keywords = ["software-engineer", "developer", "data-engineer"]

    for kw in keywords:
        for page in range(1, max_pages // 2 + 2):
            url = f"https://www.vietnamworks.com/viec-lam?q={kw}&page={page}"
            config = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS,
                page_timeout=40000,
                delay_before_return_html=4.0,
            )
            try:
                result = await crawler.arun(url=url, config=config)
                if not result.success:
                    break

                soup = BeautifulSoup(result.html or "", "html.parser")
                cards = soup.select(".job-item, [class*='job-item'], [class*='JobItem']")

                if not cards:
                    break

                page_jobs = []
                for card in cards:
                    title_el = card.select_one("h2 a, h3 a, [class*='job-title'] a")
                    if not title_el:
                        continue
                    title   = title_el.get_text(strip=True)
                    job_url = title_el.get("href", "")
                    if job_url and not job_url.startswith("http"):
                        job_url = "https://www.vietnamworks.com" + job_url

                    company_el = card.select_one(".company-name, [class*='company']")
                    salary_el  = card.select_one("[class*='salary']")
                    loc_el     = card.select_one("[class*='location'], [class*='address']")
                    tag_els    = card.select("[class*='tag'], [class*='skill']")

                    if title:
                        page_jobs.append(make_job(
                            source="vietnamworks",
                            title=title,
                            company=company_el.get_text(strip=True) if company_el else "",
                            location=loc_el.get_text(strip=True) if loc_el else "Vietnam",
                            salary=salary_el.get_text(strip=True) if salary_el else "",
                            tech_tags=[t.get_text(strip=True) for t in tag_els],
                            url=job_url,
                        ))

                jobs.extend(page_jobs)
                logger.info(f"  ✅ VietnamWorks [{kw}] p{page}: +{len(page_jobs)} (total: {len(jobs)})")
                await asyncio.sleep(REQUEST_DELAY)

            except Exception as e:
                logger.error(f"VietnamWorks [{kw}] p{page}: {e}")
                break

    return jobs


# ─── Main ────────────────────────────────────────────────────────────────────
async def crawl_all_sources(max_pages: int = MAX_PAGES) -> list[dict]:
    logger.info("🚀 Khởi động crawl4ai crawler...")

    async with AsyncWebCrawler(headless=True, verbose=False) as crawler:
        all_jobs = []
        source_counts = {}

        for name, coro in [
            ("itviec",       crawl_itviec(crawler, max_pages)),
            ("topcv",        crawl_topcv(crawler, max_pages)),
            ("topdev",       crawl_topdev(crawler, max_pages)),
            ("vietnamworks", crawl_vietnamworks(crawler, max_pages)),
        ]:
            try:
                result = await coro
                all_jobs.extend(result)
                source_counts[name] = len(result)
            except Exception as e:
                logger.error(f"Crawler [{name}] failed: {e}")
                source_counts[name] = 0

    # Deduplicate
    seen, unique = set(), []
    for j in all_jobs:
        key = j.get("url") or j["id"]
        if key not in seen:
            seen.add(key)
            unique.append(j)

    logger.info(f"\n{'='*50}")
    logger.info("📊 Crawl Summary:")
    for src, cnt in source_counts.items():
        logger.info(f"  {src:<20}: {cnt} jobs")
    logger.info(f"  {'Total unique':<20}: {len(unique)} jobs")
    logger.info(f"{'='*50}")

    return unique


def save_raw_jobs(jobs: list[dict], filepath: str = RAW_JOBS_FILE):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)
    logger.info(f"💾 Saved {len(jobs)} jobs → {filepath}")


if __name__ == "__main__":
    jobs = asyncio.run(crawl_all_sources(max_pages=2))
    save_raw_jobs(jobs)
