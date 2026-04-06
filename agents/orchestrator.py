"""
Orchestrator — coordinates all agents and exposes a REST API + serves the dashboard.
Run: python orchestrator.py
"""
import asyncio
import json
import logging
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    RAW_JOBS_FILE, SKILL_MATRIX_FILE, REPORT_FILE,
    DASHBOARD_PORT, PROCESSED_DIR, RAW_DIR
)
from agents.crawler_agent import crawl_all_sources, save_raw_jobs
from agents.analyzer_agent import analyze_jobs, save_analysis, generate_curriculum_gaps

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("Orchestrator")

app = Flask(__name__, static_folder=None)
CORS(app)

# ─── In-memory state ──────────────────────────────────────────────────────────
pipeline_state = {
    "status": "idle",          # idle | crawling | analyzing | done | error
    "started_at": None,
    "finished_at": None,
    "progress": {"step": "", "percent": 0},
    "last_report": None,
    "error": None,
}


# ─── Pipeline ────────────────────────────────────────────────────────────────
async def run_pipeline(max_pages: int = 5):
    """Full pipeline: crawl → analyze → save."""
    global pipeline_state
    
    try:
        pipeline_state.update({"status": "crawling", "started_at": datetime.now().isoformat(), "error": None})
        pipeline_state["progress"] = {"step": "Crawling job postings...", "percent": 10}
        
        # Step 1: Crawl
        logger.info("🚀 Pipeline started")
        jobs = await crawl_all_sources(max_pages=max_pages)
        save_raw_jobs(jobs)
        
        pipeline_state["progress"] = {"step": "Analyzing skills...", "percent": 60}
        pipeline_state["status"] = "analyzing"
        
        # Step 2: Analyze
        result = analyze_jobs(jobs)
        save_analysis(result)
        
        pipeline_state["progress"] = {"step": "Done!", "percent": 100}
        pipeline_state["status"] = "done"
        pipeline_state["finished_at"] = datetime.now().isoformat()
        pipeline_state["last_report"] = {
            "total_jobs": result["metadata"]["total_jobs"],
            "total_skills": result["metadata"]["total_unique_skills"],
            "sources": result["metadata"]["sources"],
            "top_10_skills": [s["skill"] for s in result["skill_matrix"][:10]],
        }
        logger.info("✅ Pipeline complete!")
        
    except Exception as e:
        logger.error(f"Pipeline error: {e}", exc_info=True)
        pipeline_state["status"] = "error"
        pipeline_state["error"] = str(e)


def run_pipeline_sync(max_pages: int = 5):
    """Run async pipeline in a thread."""
    asyncio.run(run_pipeline(max_pages=max_pages))


# ─── API Endpoints ────────────────────────────────────────────────────────────

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "timestamp": datetime.now().isoformat()})


@app.route("/api/pipeline/start", methods=["POST"])
def start_pipeline():
    if pipeline_state["status"] in ("crawling", "analyzing"):
        return jsonify({"error": "Pipeline already running"}), 409
    
    data = request.get_json(silent=True) or {}
    max_pages = int(data.get("max_pages", 5))
    
    thread = threading.Thread(target=run_pipeline_sync, args=(max_pages,), daemon=True)
    thread.start()
    
    return jsonify({"message": "Pipeline started", "max_pages": max_pages})


@app.route("/api/pipeline/status", methods=["GET"])
def pipeline_status():
    return jsonify(pipeline_state)


@app.route("/api/skill-matrix", methods=["GET"])
def get_skill_matrix():
    """Returns the full skill demand matrix."""
    if not os.path.exists(SKILL_MATRIX_FILE):
        return jsonify({"error": "No data yet. Run the pipeline first."}), 404
    
    with open(SKILL_MATRIX_FILE, "r", encoding="utf-8") as f:
        matrix = json.load(f)
    
    # Optional filters
    category = request.args.get("category")
    limit = int(request.args.get("limit", 50))
    
    if category:
        matrix = [s for s in matrix if s.get("category", "").lower() == category.lower()]
    
    return jsonify(matrix[:limit])


@app.route("/api/report", methods=["GET"])
def get_report():
    """Returns the full analysis report."""
    if not os.path.exists(REPORT_FILE):
        return jsonify({"error": "No report yet. Run the pipeline first."}), 404
    
    with open(REPORT_FILE, "r", encoding="utf-8") as f:
        report = json.load(f)
    
    return jsonify(report)


@app.route("/api/curriculum-gap", methods=["POST"])
def curriculum_gap():
    """
    POST body: { "curriculum_skills": ["Python", "Java", ...] }
    Returns gap analysis between curriculum and industry demand.
    """
    if not os.path.exists(SKILL_MATRIX_FILE):
        return jsonify({"error": "No skill matrix yet. Run the pipeline first."}), 404
    
    data = request.get_json(silent=True) or {}
    curriculum_skills = data.get("curriculum_skills", [])
    
    if not curriculum_skills:
        return jsonify({"error": "Provide curriculum_skills list in request body"}), 400
    
    with open(SKILL_MATRIX_FILE, "r", encoding="utf-8") as f:
        skill_matrix = json.load(f)
    
    gap_report = generate_curriculum_gaps(skill_matrix, curriculum_skills)
    return jsonify(gap_report)


@app.route("/api/trending", methods=["GET"])
def get_trending():
    """Returns high-demand trending skills (>30% job coverage)."""
    if not os.path.exists(REPORT_FILE):
        return jsonify({"error": "No data yet."}), 404
    
    with open(REPORT_FILE, "r", encoding="utf-8") as f:
        report = json.load(f)
    
    return jsonify({
        "trending": report.get("trending_skills", []),
        "emerging": report.get("emerging_skills", []),
    })


@app.route("/api/domains", methods=["GET"])
def get_domains():
    """Returns skill breakdown by job domain."""
    if not os.path.exists(REPORT_FILE):
        return jsonify({"error": "No data yet."}), 404
    
    with open(REPORT_FILE, "r", encoding="utf-8") as f:
        report = json.load(f)
    
    return jsonify(report.get("domain_analysis", {}))


@app.route("/api/jobs/raw", methods=["GET"])
def get_raw_jobs():
    """Returns raw crawled jobs."""
    if not os.path.exists(RAW_JOBS_FILE):
        return jsonify([])
    
    with open(RAW_JOBS_FILE, "r", encoding="utf-8") as f:
        jobs = json.load(f)
    
    limit = int(request.args.get("limit", 100))
    return jsonify(jobs[:limit])


# ─── Dashboard Static Files ───────────────────────────────────────────────────
DASHBOARD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboard")


@app.route("/", methods=["GET"])
@app.route("/<path:filename>", methods=["GET"])
def serve_dashboard(filename="index.html"):
    return send_from_directory(DASHBOARD_DIR, filename)


# ─── Entry Point ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    logger.info(f"🌐 Dashboard: http://localhost:{DASHBOARD_PORT}")
    logger.info(f"📡 API Base:  http://localhost:{DASHBOARD_PORT}/api")
    app.run(host="0.0.0.0", port=DASHBOARD_PORT, debug=False, threaded=True)
