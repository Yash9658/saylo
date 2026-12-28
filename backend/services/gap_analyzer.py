"""
Deterministic Resume ↔ Job Description gap analyzer.

Zero external dependencies and zero fabricated skills: matches canonical
engineering/product terms plus explicit JD requirement list items, computes
overlap ratio, and returns grounded follow-up probes for missing requirements.
"""

from __future__ import annotations

import re
from typing import Any, Optional

# (canonical display name, alias patterns matched with boundary checks)
SKILL_TAXONOMY: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Python", ("python",)),
    ("TypeScript", ("typescript",)),
    ("JavaScript", ("javascript", "ecmascript")),
    ("Java", ("java",)),
    ("C++", ("c++", "cpp")),
    ("SQL", ("sql",)),
    ("FastAPI", ("fastapi",)),
    ("Django", ("django",)),
    ("Flask", ("flask",)),
    ("Node.js", ("node.js", "nodejs", "node js")),
    ("Express", ("express.js", "expressjs")),
    ("React", ("react", "react.js", "reactjs")),
    ("Next.js", ("next.js", "nextjs")),
    ("Tailwind CSS", ("tailwind", "tailwindcss")),
    ("PostgreSQL", ("postgresql", "postgres")),
    ("MySQL", ("mysql",)),
    ("MongoDB", ("mongodb",)),
    ("Redis", ("redis",)),
    ("Prisma", ("prisma",)),
    ("SQLAlchemy", ("sqlalchemy",)),
    ("Docker", ("docker", "dockerfile")),
    ("Kubernetes", ("kubernetes", "k8s")),
    ("AWS", ("aws", "amazon web services")),
    ("GCP", ("gcp", "google cloud")),
    ("Azure", ("azure",)),
    ("Terraform", ("terraform",)),
    ("CI/CD", ("ci/cd", "continuous integration", "github actions")),
    ("Kafka", ("kafka",)),
    ("Spark", ("apache spark", "pyspark")),
    ("Airflow", ("airflow",)),
    ("PyTorch", ("pytorch",)),
    ("TensorFlow", ("tensorflow",)),
    ("Scikit-learn", ("scikit-learn", "sklearn")),
    ("Pandas", ("pandas",)),
    ("NumPy", ("numpy",)),
    ("LangChain", ("langchain",)),
    ("LangGraph", ("langgraph",)),
    ("RAG", ("rag", "retrieval-augmented generation", "retrieval augmented generation")),
    ("LLMs", ("llm", "llms", "large language model", "large language models")),
    ("Embeddings", ("embeddings", "vector search", "semantic search")),
    ("ChromaDB", ("chromadb", "chroma db")),
    ("REST API", ("rest api", "restful", "rest apis")),
    ("GraphQL", ("graphql",)),
    ("gRPC", ("grpc",)),
    ("WebSockets", ("websocket", "websockets", "socket.io")),
    ("Microservices", ("microservices", "microservice")),
    ("System Design", ("system design", "distributed systems")),
    ("Caching", ("caching", "rate limiting")),
    ("OAuth", ("oauth", "oauth2", "oidc")),
    ("JWT", ("jwt", "jwks")),
    ("RBAC", ("rbac", "role-based access")),
    ("Stripe", ("stripe",)),
    ("Webhooks", ("webhook", "webhooks")),
    ("Testing", ("unit testing", "integration testing", "pytest", "vitest", "jest")),
    ("Observability", ("prometheus", "grafana", "opentelemetry", "langsmith", "observability")),
    ("A/B Testing", ("a/b testing", "experimentation")),
    ("Stakeholder Management", ("stakeholder management", "cross-functional")),
    ("Product Strategy", ("product strategy", "roadmapping", "product roadmap")),
    ("Agile", ("agile", "scrum")),
)

_COMPILED_TAXONOMY: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = tuple(
    (
        canonical,
        tuple(
            re.compile(
                rf"(?<![A-Za-z0-9+#])(?<!\.[A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9+#]|\.[A-Za-z0-9])",
                re.IGNORECASE,
            )
            for alias in aliases
        ),
    )
    for canonical, aliases in SKILL_TAXONOMY
)

_REQUIREMENT_LINE_RE = re.compile(
    r"^(?:required|requirements|must have|qualifications|skills|tech stack|stack|tools|preferred)\s*:\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)

_STOP_TERMS = {"and", "or", "with", "experience", "strong", "knowledge", "plus", "etc", "proficiency", "good"}


def extract_canonical_skills(text: Optional[str]) -> list[str]:
    """Return canonical skills found in text with boundary-safe case-insensitive matching."""
    if not text or not text.strip():
        return []
    found: list[str] = []
    for canonical, patterns in _COMPILED_TAXONOMY:
        if any(pattern.search(text) for pattern in patterns):
            found.append(canonical)
    return found


def _extract_explicit_jd_terms(jd_text: str, existing_lower: set[str]) -> list[str]:
    """Pull short explicit skills from labeled JD lines that aren't already in the taxonomy."""
    extras: list[str] = []
    seen = set(existing_lower)
    for match in _REQUIREMENT_LINE_RE.finditer(jd_text):
        body = match.group(1)
        for raw in re.split(r"[,/|;]+", body):
            term = raw.strip(" .-*")
            lower = term.lower()
            if (
                not term
                or lower in seen
                or lower in _STOP_TERMS
                or len(term) < 2
                or len(term) > 36
                or len(term.split()) > 4
            ):
                continue
            seen.add(lower)
            extras.append(term)
    return extras


def build_probe_questions(missing_skills: list[str], max_questions: int = 3) -> list[str]:
    """Build concise, neutral interview probes grounded strictly in missing JD skills."""
    probes: list[str] = []
    for skill in missing_skills[:max_questions]:
        probes.append(
            f"The role lists {skill} as relevant—can you share any direct experience with {skill} "
            f"or how you would ramp up on it quickly?"
        )
    return probes


def analyze_resume_jd_gap(
    resume_text: Optional[str],
    job_description: Optional[str],
) -> Optional[dict[str, Any]]:
    """
    Compare resume skills against job description requirements.
    Returns None when neither a usable job description nor any JD requirements exist.
    """
    jd = (job_description or "").strip()
    if not jd:
        return None

    resume = (resume_text or "").strip()
    jd_skills = extract_canonical_skills(jd)
    jd_lower = {skill.lower() for skill in jd_skills}
    for extra in _extract_explicit_jd_terms(jd, jd_lower):
        jd_skills.append(extra)
        jd_lower.add(extra.lower())

    if not jd_skills:
        return None

    resume_skills = extract_canonical_skills(resume)
    resume_lower = {skill.lower() for skill in resume_skills}

    matched: list[str] = []
    missing: list[str] = []
    for skill in jd_skills:
        skill_lower = skill.lower()
        # Direct canonical match or exact word-boundary check in raw resume text for extra JD terms.
        if skill_lower in resume_lower or (
            resume and re.search(
                rf"(?<![A-Za-z0-9+#]){re.escape(skill)}(?![A-Za-z0-9+#]|\.[A-Za-z0-9])",
                resume,
                re.IGNORECASE,
            )
        ):
            matched.append(skill)
        else:
            missing.append(skill)

    match_ratio = round(len(matched) / len(jd_skills), 4) if jd_skills else None
    return {
        "jdSkills": jd_skills,
        "resumeSkills": resume_skills,
        "matchedSkills": matched,
        "missingSkills": missing,
        "matchRatio": match_ratio,
        "probeQuestions": build_probe_questions(missing),
    }
