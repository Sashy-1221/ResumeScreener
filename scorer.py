import os
import traceback
import hashlib
import json
from typing import Tuple, Dict

try:
    from groq import Groq
    _HAS_GROQ = True
except Exception:
    _HAS_GROQ = False

# Local fallback
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

# Simple in-memory cache
_SCORE_CACHE: Dict[str, Tuple[float, str]] = {}


def _cache_key(resume_text: str, job_text: str) -> str:
    """Generate cache key from resume and job text"""
    combined = f"{resume_text[:1000]}||{job_text[:500]}"
    return hashlib.md5(combined.encode()).hexdigest()


class GroqScorer:
    def __init__(self, api_key: str = None, model: str = "llama-3.3-70b-versatile"):
        self.api_key = api_key
        self.model = model
        self.client = None
        if self.api_key and _HAS_GROQ:
            try:
                self.client = Groq(api_key=self.api_key)
            except Exception as e:
                print(f"[GroqScorer] failed to init Groq client: {e}")
                self.client = None

    def available(self) -> bool:
        return bool(self.client)

    def score(self, resume_text: str, job_text: str):
        """
        Use Groq chat completions API to score and justify.
        Returns: (score: float, justification: str)
        """
        # Check cache first
        cache_key = _cache_key(resume_text, job_text)
        if cache_key in _SCORE_CACHE:
            return _SCORE_CACHE[cache_key]

        # Truncate texts to speed up processing
        resume_short = resume_text[:3000]  # First 3000 chars
        job_short = job_text[:1500]  # First 1500 chars

        prompt = (
            "Rate this resume against the job (1-10 scale). Be concise.\n\n"
            f"Job:\n{job_short}\n\n"
            f"Resume:\n{resume_short}\n\n"
            "Format: Score: X\nJustification: Brief reason (max 2 sentences)"
        )

        if not self.available():
            raise RuntimeError("Groq client not available")

        try:
            chat_completion = self.client.chat.completions.create(
                messages=[
                    {"role": "system", "content": "You are a fast, concise recruiter. Rate quickly."},
                    {"role": "user", "content": prompt}
                ],
                model=self.model,
                temperature=0.3,  # Lower temperature for faster, more consistent results
                max_completion_tokens=150  # Reduced from 512
            )

            text = ""
            if getattr(chat_completion, "choices", None):
                try:
                    text = chat_completion.choices[0].message.content
                except Exception:
                    try:
                        text = chat_completion["choices"][0]["message"]["content"]
                    except Exception:
                        text = str(chat_completion)
            else:
                text = str(chat_completion)

            score, justification = _parse_score_and_justification(text)

            # Cache the result
            _SCORE_CACHE[cache_key] = (score, justification)

            return score, justification

        except Exception as e:
            print("[GroqScorer] request failed:", e)
            traceback.print_exc()
            raise


def _parse_score_and_justification(text: str):
    """Parse text for Score and Justification lines."""
    score = None
    justification = ""

    lines = text.strip().split('\n')
    for line in lines:
        line_lower = line.strip().lower()
        if line_lower.startswith("score"):
            parts = line.split(":", 1)
            if len(parts) > 1:
                try:
                    score = float(parts[1].strip())
                except:
                    pass
        elif line_lower.startswith("justification"):
            parts = line.split(":", 1)
            if len(parts) > 1:
                justification = parts[1].strip()

    if score is None:
        import re
        m = re.search(r"(\d+(\.\d+)?)", text)
        if m:
            score = float(m.group(1))

    if score is None:
        score = 5.0

    score = max(1.0, min(10.0, float(score)))

    if not justification:
        justification = text.strip()[:300]

    return score, justification


class LocalFallbackScorer:
    def __init__(self, model_name="sentence-transformers/all-MiniLM-L6-v2"):
        self.model = SentenceTransformer(model_name)

    def score(self, resume_text: str, job_text: str):
        # Check cache
        cache_key = _cache_key(resume_text, job_text)
        if cache_key in _SCORE_CACHE:
            return _SCORE_CACHE[cache_key]

        try:
            # Truncate for faster processing
            resume_short = resume_text[:2000]
            job_short = job_text[:1000]

            emb = self.model.encode([resume_short, job_short], show_progress_bar=False)
            sim = float(cosine_similarity([emb[0]], [emb[1]])[0][0])
        except Exception:
            sim = 0.5

        score = round((sim * 9.0) + 1.0, 2)

        # Quick keyword overlap
        def top_overlap(a, b, k=5):
            wa = set([w.lower() for w in a.split() if len(w) > 3])
            wb = set([w.lower() for w in b.split() if len(w) > 3])
            ov = sorted(list(wa.intersection(wb)))
            return ov[:k]

        ov = top_overlap(resume_text, job_text)
        justification = f"Match: {sim:.2f}. Keywords: {', '.join(ov[:5]) if ov else 'minimal overlap'}."

        result = (score, justification)
        _SCORE_CACHE[cache_key] = result

        return result


class Scorer:
    def __init__(self, groq_api_key: str = None, groq_model: str = "llama-3.3-70b-versatile"):
        self.groq = GroqScorer(groq_api_key, model=groq_model) if groq_api_key else GroqScorer(None)
        self.local = LocalFallbackScorer()

    def score(self, resume_text: str, job_text: str):
        # Try Groq if available
        if self.groq.available():
            try:
                s, j = self.groq.score(resume_text, job_text)
                return "groq", s, j
            except Exception as e:
                print("[Scorer] Groq error, falling back to local:", e)

        s, j = self.local.score(resume_text, job_text)
        return "local", s, j
