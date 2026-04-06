"""
Analyzer Agent — extracts skills from job postings and builds the skill demand matrix.
Uses rule-based NLP (fast, no API key needed) + optional Gemini AI enhancement.
"""
import json
import re
import logging
from collections import Counter, defaultdict
from datetime import datetime
from typing import Optional

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    SKILL_TAXONOMY, SKILL_TO_CATEGORY, ALL_SKILLS,
    GEMINI_API_KEY, RAW_JOBS_FILE, SKILL_MATRIX_FILE, REPORT_FILE
)

logger = logging.getLogger("AnalyzerAgent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


# ─── Skill Extraction ─────────────────────────────────────────────────────────

# Pre-compile skill patterns for performance
SKILL_PATTERNS = {}
for skill in ALL_SKILLS:
    # Match whole words, case-insensitive
    pattern = r"(?<![a-zA-Z0-9\.\#\+])" + re.escape(skill) + r"(?![a-zA-Z0-9\.\#\+])"
    SKILL_PATTERNS[skill] = re.compile(pattern, re.IGNORECASE)

# Special aliases mapping
SKILL_ALIASES = {
    "js": "JavaScript",
    "ts": "TypeScript",
    "py": "Python",
    "k8s": "Kubernetes",
    "ml": "Machine Learning",
    "dl": "Deep Learning",
    "cv": "Computer Vision",
    "be": "Backend",
    "fe": "Frontend",
    "db": "Database",
    "llm": "LLM",
    "rag": "RAG",
    "ci/cd": "CI/CD",
    "nodejs": "Node.js",
    "reactjs": "React",
    "vuejs": "Vue.js",
    "angularjs": "Angular",
    "nextjs": "Next.js",
    ".net": "ASP.NET",
    "springboot": "Spring Boot",
    "fastapi": "FastAPI",
}


def extract_skills_from_text(text: str) -> list[str]:
    """Extracts skills from raw text using pattern matching + alias resolution."""
    if not text:
        return []
    
    found_skills = set()
    text_lower = text.lower()
    
    # Check aliases first
    for alias, canonical in SKILL_ALIASES.items():
        if re.search(r"\b" + re.escape(alias) + r"\b", text_lower):
            found_skills.add(canonical)
    
    # Match each skill pattern
    for skill, pattern in SKILL_PATTERNS.items():
        if pattern.search(text):
            found_skills.add(skill)
    
    return sorted(found_skills)


def extract_experience_level(text: str) -> str:
    """Extracts seniority level from job title or description."""
    text_lower = text.lower()
    
    if any(kw in text_lower for kw in ["senior", "lead", "principal", "staff", "sr.", "sr "]):
        return "Senior"
    elif any(kw in text_lower for kw in ["junior", "fresher", "entry", "intern", "jr.", "jr "]):
        return "Junior/Entry"
    elif any(kw in text_lower for kw in ["middle", "mid-level", "mid level", "associate"]):
        return "Mid-level"
    elif any(kw in text_lower for kw in ["manager", "director", "head of", "vp ", "cto"]):
        return "Management"
    else:
        return "Unknown"


def extract_job_domain(title: str) -> str:
    """Classifies job into a broad domain."""
    title_lower = title.lower()

    domains = {
        "Frontend": ["front-end", "frontend", "ui", "ux", "react", "vue", "angular"],
        "Backend": ["back-end", "backend", "server", "api", "java", "python", "node.js", "php"],
        "Full Stack": ["full stack", "fullstack", "full-stack"],
        "Mobile": ["mobile", "android", "ios", "react native", "flutter"],
        "DevOps/Cloud": ["devops", "cloud", "sre", "infrastructure", "platform", "sysadmin"],
        "Data/AI": ["data", "machine learning", "ai", "analyst", "scientist", "engineer data", "mlops"],
        "Security": ["security", "cybersecurity", "pentest", "soc"],
        "QA/Testing": ["qa", "quality", "test", "automation", "tester"],
        "Management": ["manager", "lead", "director", "head", "scrum master", "product"],
    }
    
    for domain, keywords in domains.items():
        if any(kw in title_lower for kw in keywords):
            return domain
    
    return "General IT"


def analyze_jobs(jobs: list[dict]) -> dict:
    """
    Main analysis function. Builds skill demand matrix from job postings.
    Returns structured analysis result.
    """
    logger.info(f"🧠 Analyzing {len(jobs)} job postings...")
    
    # Initialize counters
    all_extracted_skills = []
    skill_co_occurrences = defaultdict(Counter)   # skill -> {co_skill: count}
    domain_skill_map = defaultdict(Counter)        # domain -> {skill: count}
    level_skill_map = defaultdict(Counter)         # level -> {skill: count}
    source_skill_map = defaultdict(Counter)        # source -> {skill: count}
    salary_ranges = []
    domains = Counter()
    levels = Counter()
    
    enriched_jobs = []
    
    for job in jobs:
        # Aggregate text fields for skill extraction
        text_blob = " ".join([
            job.get("title", ""),
            job.get("description", ""),
            job.get("requirements", ""),
            " ".join(job.get("tech_tags", [])),
        ])
        
        # Extract skills
        extracted = extract_skills_from_text(text_blob)
        # Also include pre-tagged skills
        tagged = [t for t in job.get("tech_tags", []) if any(
            s.lower() == t.lower() for s in ALL_SKILLS
        )]
        
        all_job_skills = list(set(extracted + tagged))
        
        # Enrich job metadata
        domain = extract_job_domain(job.get("title", ""))
        level = job.get("experience_level", "") or extract_experience_level(
            job.get("title", "") + " " + job.get("description", "")
        )
        source = job.get("source", "unknown")
        
        enriched_job = {**job, "extracted_skills": all_job_skills, "domain": domain, "level": level}
        enriched_jobs.append(enriched_job)
        
        # Update counters
        all_extracted_skills.extend(all_job_skills)
        domains[domain] += 1
        levels[level] += 1
        
        for skill in all_job_skills:
            domain_skill_map[domain][skill] += 1
            level_skill_map[level][skill] += 1
            source_skill_map[source][skill] += 1
            
            # Co-occurrence
            for other_skill in all_job_skills:
                if other_skill != skill:
                    skill_co_occurrences[skill][other_skill] += 1
    
    # Global skill frequency
    skill_freq = Counter(all_extracted_skills)
    total_jobs = len(jobs)
    
    # Build skill matrix
    skill_matrix = []
    for skill, count in skill_freq.most_common():
        category = SKILL_TO_CATEGORY.get(skill.lower(), "Other")
        demand_pct = round(count / total_jobs * 100, 1) if total_jobs > 0 else 0
        top_co = skill_co_occurrences[skill].most_common(5)
        
        skill_matrix.append({
            "skill": skill,
            "category": category,
            "count": count,
            "demand_percentage": demand_pct,
            "top_co_occurring": [{"skill": s, "count": c} for s, c in top_co],
        })
    
    # Top skills by category
    category_rankings = {}
    for cat in SKILL_TAXONOMY.keys():
        cat_skills = [(s["skill"], s["count"]) for s in skill_matrix if s["category"] == cat]
        category_rankings[cat] = sorted(cat_skills, key=lambda x: x[1], reverse=True)[:10]
    
    # Domain analysis
    domain_analysis = {}
    for domain, skill_counter in domain_skill_map.items():
        top = skill_counter.most_common(15)
        domain_analysis[domain] = {
            "job_count": domains[domain],
            "top_skills": [{"skill": s, "count": c} for s, c in top],
        }
    
    # Level analysis
    level_analysis = {}
    for level, skill_counter in level_skill_map.items():
        top = skill_counter.most_common(15)
        level_analysis[level] = {
            "job_count": levels[level],
            "top_skills": [{"skill": s, "count": c} for s, c in top],
        }
    
    # Trend signals: skills appearing in > 30% of jobs = "high demand"
    trending_skills = [s for s in skill_matrix if s["demand_percentage"] >= 30]
    emerging_skills = [s for s in skill_matrix if 5 <= s["demand_percentage"] < 30]
    
    # Source diversity
    source_stats = {
        src: {
            "job_count": sum(1 for j in jobs if j.get("source") == src),
            "top_skills": [{"skill": s, "count": c} for s, c in source_skill_map[src].most_common(10)],
        }
        for src in source_skill_map
    }
    
    result = {
        "metadata": {
            "analyzed_at": datetime.now().isoformat(),
            "total_jobs": total_jobs,
            "total_unique_skills": len(skill_freq),
            "sources": list(source_skill_map.keys()),
        },
        "skill_matrix": skill_matrix,
        "category_rankings": category_rankings,
        "domain_analysis": domain_analysis,
        "level_analysis": level_analysis,
        "trending_skills": trending_skills,
        "emerging_skills": emerging_skills[:20],
        "source_stats": source_stats,
        "enriched_jobs": enriched_jobs,
    }
    
    logger.info(f"✅ Analysis complete: {len(skill_matrix)} unique skills detected")
    logger.info(f"   Top 10 skills: {[s['skill'] for s in skill_matrix[:10]]}")
    
    return result


def generate_curriculum_gaps(skill_matrix: list[dict], curriculum_skills: list[str]) -> dict:
    """
    Compares industry skill matrix against a provided curriculum to find gaps.
    
    Args:
        skill_matrix: Output from analyze_jobs()
        curriculum_skills: List of skills currently taught in curriculum
    
    Returns:
        Gap analysis report
    """
    curriculum_lower = {s.lower() for s in curriculum_skills}
    
    missing_high_demand = []
    missing_emerging = []
    covered_skills = []
    
    for skill_item in skill_matrix:
        skill = skill_item["skill"]
        demand = skill_item["demand_percentage"]
        
        if skill.lower() in curriculum_lower:
            covered_skills.append(skill_item)
        elif demand >= 20:
            missing_high_demand.append(skill_item)
        elif demand >= 5:
            missing_emerging.append(skill_item)
    
    coverage_pct = len(covered_skills) / len(skill_matrix) * 100 if skill_matrix else 0
    
    return {
        "curriculum_coverage_percentage": round(coverage_pct, 1),
        "missing_high_demand_skills": missing_high_demand[:20],
        "missing_emerging_skills": missing_emerging[:20],
        "well_covered_skills": covered_skills[:20],
        "recommendation": _generate_recommendation(missing_high_demand, coverage_pct),
    }


def _generate_recommendation(missing_high_demand: list, coverage_pct: float) -> str:
    top_missing = [s["skill"] for s in missing_high_demand[:5]]
    urgency = "CRITICAL" if coverage_pct < 50 else "MODERATE" if coverage_pct < 70 else "LOW"
    
    return (
        f"[{urgency}] Curriculum gap level: {100 - coverage_pct:.1f}% of industry skills uncovered. "
        f"Immediate action needed for: {', '.join(top_missing)}. "
        f"Recommend updating curriculum within 3 months for high-demand skills."
    )


def save_analysis(result: dict, skill_matrix_path: str = SKILL_MATRIX_FILE, report_path: str = REPORT_FILE):
    """Saves analysis results to disk."""
    os.makedirs(os.path.dirname(skill_matrix_path), exist_ok=True)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    
    # Save full skill matrix
    with open(skill_matrix_path, "w", encoding="utf-8") as f:
        json.dump(result["skill_matrix"], f, ensure_ascii=False, indent=2)
    
    # Save full report (exclude enriched_jobs to keep size manageable)
    report = {k: v for k, v in result.items() if k != "enriched_jobs"}
    report["enriched_jobs_count"] = len(result.get("enriched_jobs", []))
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    logger.info(f"💾 Skill matrix → {skill_matrix_path}")
    logger.info(f"💾 Full report  → {report_path}")


if __name__ == "__main__":
    # Standalone test
    with open(RAW_JOBS_FILE, "r", encoding="utf-8") as f:
        jobs = json.load(f)
    
    result = analyze_jobs(jobs)
    save_analysis(result)
    
    print("\n📊 Top 20 In-Demand Skills:")
    for i, skill in enumerate(result["skill_matrix"][:20], 1):
        bar = "█" * int(skill["demand_percentage"] / 2)
        print(f"  {i:2}. {skill['skill']:<25} {bar} {skill['demand_percentage']}%")
