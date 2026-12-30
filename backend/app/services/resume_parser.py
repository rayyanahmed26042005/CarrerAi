"""Resume parsing service supporting PDF, DOCX, LaTeX, and TXT while preserving originals immutably."""
import hashlib
import re
from pathlib import Path
from typing import Any
from pypdf import PdfReader
import docx

from app.config import get_settings


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def save_original_file(filename: str, content: bytes) -> tuple[str, str, str]:
    """Saves an uploaded resume immutably under storage/originals/{sha256}_{safe_name}."""
    settings = get_settings()
    file_hash = compute_sha256(content)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(filename).name)
    ext = Path(safe_name).suffix.lower().lstrip(".") or "bin"
    dest = settings.storage_path / "originals" / f"{file_hash[:16]}_{safe_name}"
    if not dest.exists():
        dest.write_bytes(content)
    return str(dest), file_hash, ext


def extract_text_from_file(file_path: str, file_type: str) -> str:
    ft = file_type.lower().lstrip(".")
    p = Path(file_path)
    if not p.exists():
        return ""
    if ft == "pdf":
        reader = PdfReader(str(p))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()
    if ft == "docx":
        d = docx.Document(str(p))
        parts = [para.text for para in d.paragraphs if para.text.strip()]
        for table in d.tables:
            for row in table.rows:
                row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_txt:
                    parts.append(row_txt)
        return "\n".join(parts).strip()
    if ft in {"tex", "txt", "md"}:
        raw = p.read_text(encoding="utf-8", errors="ignore")
        if ft == "tex":
            # Strip comments and common formatting commands while keeping readable text
            raw = re.sub(r"(?<!\\)%.*$", "", raw, flags=re.MULTILINE)
            raw = re.sub(r"\\(textbf|textit|emph|underline|section\*?|subsection\*?)\{([^}]*)\}", r"\2", raw)
            raw = re.sub(r"\\(begin|end)\{[^}]*\}", "", raw)
            raw = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", raw)
            raw = raw.replace("{", " ").replace("}", " ")
        return re.sub(r"[ \t]+", " ", raw).strip()
    return ""


KNOWN_SKILLS = [
    "Python", "C++", "C", "Java", "Kotlin", "JavaScript", "TypeScript", "SQL", "Bash",
    "PyTorch", "TensorFlow", "TensorFlow Lite", "ONNX", "ONNX Runtime", "TensorRT", "CUDA",
    "OpenCV", "NumPy", "Pandas", "Scikit-learn", "Hugging Face", "LangChain", "LangGraph",
    "FastAPI", "Django", "Flask", "Spring Boot", "Node.js", "React", "Next.js",
    "Android", "Jetpack Compose", "Android NDK", "JNI", "Room", "Gradle",
    "Docker", "Kubernetes", "Git", "Linux", "PostgreSQL", "MySQL", "MongoDB", "Redis",
    "AWS", "GCP", "Google Cloud", "Azure", "REST API", "GraphQL", "gRPC",
    "LLM", "RAG", "Edge AI", "On-Device AI", "Quantization", "Pruning", "Embedded Systems",
    "RTOS", "FreeRTOS", "STM32", "ESP32", "ARM", "Hexagon NPU", "QNN", "Qualcomm AI Engine",
    "OpenMP", "CMake", "GDB", "MQTT", "ROS", "ROS2", "CI/CD", "Microservices",
]


def parse_resume_text(text: str) -> dict[str, Any]:
    """Deterministically extracts candidate skills, emails, links, and section hints without fabricating."""
    lower = text.lower()
    detected_skills: list[str] = []
    for skill in KNOWN_SKILLS:
        pattern = r"(?<![a-zA-Z0-9+#])" + re.escape(skill.lower()) + r"(?![a-zA-Z0-9+#])"
        if re.search(pattern, lower):
            detected_skills.append(skill)

    emails = sorted(set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)))
    urls = sorted(set(re.findall(r"https?://[^\s,)\]]+", text)))

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    summary_hint = ""
    for i, ln in enumerate(lines):
        if re.match(r"^(summary|objective|profile|about)\b", ln.lower()):
            summary_hint = " ".join(lines[i + 1 : i + 4])
            break

    return {
        "detected_skills": detected_skills,
        "emails": emails,
        "urls": urls,
        "summary_hint": summary_hint[:500] if summary_hint else "",
        "line_count": len(lines),
        "char_count": len(text),
    }
