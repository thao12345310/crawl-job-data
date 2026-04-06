"""
Config: AI Agent Analyst - Skill Demand Matrix
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ─── API Keys ───────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# ─── Crawling Config ─────────────────────────────────────────────────────────
REQUEST_DELAY = 2.0          # seconds between requests (respectful crawling)
MAX_PAGES = 10               # max pages to crawl per source
REQUEST_TIMEOUT = 30         # seconds

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}

# ─── Job Sources ─────────────────────────────────────────────────────────────
JOB_SOURCES = {
    "itviec": {
        "name": "ITViec",
        "base_url": "https://itviec.com",
        "search_url": "https://itviec.com/it-jobs",
        "enabled": True,
    },
    "topcv": {
        "name": "TopCV",
        "base_url": "https://www.topcv.vn",
        "search_url": "https://www.topcv.vn/tim-viec-lam-it",
        "enabled": True,
    },
    "topdev": {
        "name": "TopDev",
        "base_url": "https://topdev.vn",
        "search_url": "https://topdev.vn/viec-lam-it",
        "enabled": True,
    },
    "vietnamworks": {
        "name": "VietnamWorks",
        "base_url": "https://www.vietnamworks.com",
        "search_url": "https://www.vietnamworks.com/viec-lam?q=it+software",
        "enabled": True,
    },
}

# ─── Skill Taxonomy ──────────────────────────────────────────────────────────
# Hierarchical skill taxonomy used for classification
SKILL_TAXONOMY = {
    "Programming Languages": [
        "Python", "JavaScript", "TypeScript", "Java", "C++", "C#", "Go", "Rust",
        "PHP", "Ruby", "Swift", "Kotlin", "R", "Scala", "Dart", "C", "Perl",
        "MATLAB", "Bash", "Shell", "SQL", "PL/SQL", "T-SQL",
    ],
    "Frontend": [
        "React", "Vue.js", "Angular", "Next.js", "Nuxt.js", "Svelte",
        "HTML", "CSS", "SCSS", "SASS", "Tailwind CSS", "Bootstrap",
        "Redux", "Vuex", "MobX", "Webpack", "Vite", "jQuery",
        "React Native", "Flutter", "Ionic",
    ],
    "Backend": [
        "Node.js", "Django", "Flask", "FastAPI", "Spring Boot", "Spring",
        "Laravel", "Express.js", "NestJS", "ASP.NET", ".NET Core",
        "Ruby on Rails", "Gin", "Echo", "Fiber", "Actix",
    ],
    "Database": [
        "MySQL", "PostgreSQL", "MongoDB", "Redis", "Elasticsearch",
        "SQLite", "Oracle", "SQL Server", "Cassandra", "DynamoDB",
        "Firebase", "Supabase", "Neo4j", "InfluxDB", "CouchDB",
    ],
    "Cloud & DevOps": [
        "AWS", "GCP", "Azure", "Docker", "Kubernetes", "Terraform",
        "CI/CD", "Jenkins", "GitHub Actions", "GitLab CI", "Ansible",
        "Linux", "Nginx", "Apache", "Helm", "ArgoCD", "Prometheus", "Grafana",
    ],
    "AI & Machine Learning": [
        "Machine Learning", "Deep Learning", "TensorFlow", "PyTorch", "Keras",
        "Scikit-learn", "NLP", "Computer Vision", "LLM", "RAG", "MLOps",
        "Hugging Face", "OpenAI", "LangChain", "Vector Database",
        "Data Science", "Data Analysis", "Pandas", "NumPy",
    ],
    "Mobile": [
        "Android", "iOS", "React Native", "Flutter", "Swift", "Kotlin",
        "Objective-C", "Xamarin",
    ],
    "Soft Skills": [
        "Agile", "Scrum", "Kanban", "Communication", "Teamwork",
        "Problem Solving", "Leadership", "Project Management",
        "English", "Japanese", "Korean",
    ],
    "Architecture & Design": [
        "Microservices", "REST API", "GraphQL", "gRPC", "WebSocket",
        "System Design", "Design Patterns", "Domain Driven Design", "DDD",
        "Event Driven", "Message Queue", "RabbitMQ", "Kafka",
    ],
    "Security": [
        "Cybersecurity", "Penetration Testing", "OWASP", "SSL/TLS",
        "OAuth", "JWT", "Authentication", "Authorization",
    ],
    "Testing": [
        "Unit Testing", "Integration Testing", "E2E Testing", "Jest",
        "Pytest", "Selenium", "Cypress", "Playwright", "JUnit",
        "TDD", "BDD", "QA", "Quality Assurance",
    ],
    "Tools & Platforms": [
        "Git", "GitHub", "GitLab", "Bitbucket", "Jira", "Confluence",
        "VSCode", "IntelliJ", "Postman", "Figma", "Notion",
    ],
}

# ─── Flatten skill list for fast lookup ─────────────────────────────────────
ALL_SKILLS = []
SKILL_TO_CATEGORY = {}
for category, skills in SKILL_TAXONOMY.items():
    for skill in skills:
        ALL_SKILLS.append(skill)
        SKILL_TO_CATEGORY[skill.lower()] = category

# ─── Output Paths ────────────────────────────────────────────────────────────
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
RAW_DIR = os.path.join(DATA_DIR, "raw")
PROCESSED_DIR = os.path.join(DATA_DIR, "processed")

RAW_JOBS_FILE = os.path.join(RAW_DIR, "jobs_raw.json")
SKILL_MATRIX_FILE = os.path.join(PROCESSED_DIR, "skill_matrix.json")
REPORT_FILE = os.path.join(PROCESSED_DIR, "analysis_report.json")

# ─── Server ──────────────────────────────────────────────────────────────────
DASHBOARD_PORT = 5050
