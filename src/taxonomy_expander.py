"""Continuously suggests new relevant job-title synonyms when new roles appear.
Writes suggestions to out/taxonomy_suggestions.json for human review without
silently loosening the strict career-track filters.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ROLE_PATTERN = re.compile(
    r"\b((?:edge|on[- ]device|embedded|mobile|inference|runtime|firmware|bsp|kernel|linux|"
    r"android|agentic|rag|genai|generative|llm|mlops|llmops|platform|distributed|microservices|"
    r"fastapi|backend|full[- ]?stack|systems?|cloud|devops|ai|ml|sde|software|data)\s+"
    r"(?:ai|ml|software|systems?|platform|inference|runtime|backend|api|infrastructure|"
    r"research|performance|deployment|device|product|applied)?\s*"
    r"(?:engineer|developer|intern|scientist|specialist|architect))\b",
    re.I,
)


def suggest_new_titles(
    jobs: list[dict[str, Any]],
    cfg: dict[str, Any],
    out_path: Path,
) -> list[str]:
    known: set[str] = set()
    for prof in cfg.get("career_profiles", []):
        for t in prof.get("target_titles", []):
            known.add(t.strip().lower())

    candidates: Counter[str] = Counter()
    for job in jobs:
        title = job.get("title", "")
        for m in ROLE_PATTERN.findall(title):
            norm = re.sub(r"\s+", " ", m.strip().lower())
            if norm and norm not in known and len(norm) >= 6:
                candidates[norm] += 1

    suggestions = [t for t, _ in candidates.most_common(25)]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    existing: list[str] = []
    if out_path.exists():
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8")).get("suggested_titles", [])
        except Exception:
            existing = []
    merged = sorted(set(existing) | set(suggestions))
    out_path.write_text(
        json.dumps({"suggested_titles": merged, "last_batch_new": suggestions}, indent=2),
        encoding="utf-8",
    )
    return suggestions
