import os
from typing import List
from resume_parser import resumeparse
import fitz  # PyMuPDF
import re


def _load_text(path: str) -> str:
    ext = path.lower().rsplit(".", 1)[-1]
    if ext == "pdf":
        try:
            doc = fitz.open(path)
            text = ""
            for page in doc:
                text += page.get_text()
                if len(text) > 20000:
                    break
            doc.close()
            return text
        except:
            pass
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read(20000)
    except:
        return ""


def parse_resume(path: str) -> dict:
    """Use resume-parser to extract fields."""
    try:
        data = resumeparse.read_file(path)
        return data or {}
    except:
        return {}


def extract_name(text: str, path: str = "") -> str:
    return parse_resume(path).get("name", "Unknown Candidate")


def extract_emails(text: str, path: str = "") -> List[str]:
    em = parse_resume(path).get("email", "")
    return [em] if em else []


def extract_phones(text: str, path: str = "") -> List[str]:
    ph = parse_resume(path).get("mobile_number", "")
    return [ph] if ph else []


def extract_skills(text: str, path: str = "") -> List[str]:
    skills = parse_resume(path).get("skills", [])
    return skills or []


def extract_years_experience(text: str, path: str = "") -> int:
    yrs = parse_resume(path).get("total_experience", "")
    try:
        return int(float(yrs))
    except:
        return 0


def extract_education(text: str, path: str = "") -> List[str]:
    deg = parse_resume(path).get("degree", [])
    if isinstance(deg, str):
        return [deg]
    return deg or []


def load_resume(path: str) -> str:
    return _load_text(path)
