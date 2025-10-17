import os
import uuid
import shutil
import time
import json
from typing import List
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from parser import (
    load_resume, extract_name, extract_emails,
    extract_phones, extract_skills,
    extract_years_experience, extract_education
)
from scorer import Scorer
from db import (
    init_db, insert_resume, all_candidates,
    get_candidate, clear_all, get_top_current_session
)

load_dotenv()

DB_PATH = os.getenv("DB_PATH", "resumes.db")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

app = FastAPI(title="Resume Screener API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

conn = init_db(DB_PATH)
scorer = Scorer(GROQ_API_KEY if GROQ_API_KEY else None)

CURRENT_SESSION_ID = None

@app.get("/clear_all")
def api_clear_all():
    global CURRENT_SESSION_ID

    # Clear database
    clear_all(conn)
    CURRENT_SESSION_ID = None

    resumes_folder = "resumes"
    if os.path.exists(resumes_folder):
        try:
            # Remove the entire folder and contents
            shutil.rmtree(resumes_folder)
            # Recreate empty resumes folder
            os.makedirs(resumes_folder, exist_ok=True)

            return {"cleared": True, "message": "Database and resume files cleared successfully"}
        except Exception as e:
            return {"cleared": True, "message": f"Database cleared but error deleting files: {str(e)}"}

    return {"cleared": True, "message": "Database cleared, no resume folder found"}


@app.get("/all_candidates")
def all_candidates_endpoint():
    rows = all_candidates(conn)
    if not rows:
        return {"candidates": []}

    out = []
    for r in rows:
        cid = r[0]
        rec = get_candidate(conn, cid)
        if not rec:
            continue
        (
            _id, filename, name, email, phone,
            skills, experience, education,
            method, score, justification,
            raw_text, session_id
        ) = rec

        try:
            skills_list = json.loads(skills) if skills else []
        except:
            skills_list = []

        try:
            education_list = json.loads(education) if education else []
        except:
            education_list = []

        out.append({
            "id": cid,
            "filename": filename,
            "name": name or "Unknown",
            "email": email,
            "phone": phone,
            "skills": skills_list,
            "experience": experience,
            "education": education_list,
            "method": method,
            "score": score,
            "justification": justification
        })
    return {"candidates": out}


@app.get("/shortlist")
def shortlist(top_n: int = 5):
    global CURRENT_SESSION_ID

    if not CURRENT_SESSION_ID:
        rows = all_candidates(conn)
        if not rows:
            return {"candidates": []}
        # fallback to latest session
        CURRENT_SESSION_ID = rows[-1][0]

    rows = get_top_current_session(conn, limit=top_n)
    return {
        "candidates": [
            {
                "id": r[0],
                "name": r[1],
                "filename": r[2],
                "score": r[3],
                "method": r[4]
            }
            for r in rows
        ]
    }


@app.get("/candidate/{candidate_id}")
def get_candidate_endpoint(candidate_id: int):
    rec = get_candidate(conn, candidate_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Candidate not found")

    (
        _id, filename, name, email, phone,
        skills, experience, education,
        method, score, justification,
        raw_text, session_id
    ) = rec

    try:
        skills_list = json.loads(skills) if skills else []
    except:
        skills_list = []

    try:
        education_list = json.loads(education) if education else []
    except:
        education_list = []

    return {
        "id": candidate_id,
        "filename": filename,
        "name": name or "Unknown",
        "email": email,
        "phone": phone,
        "skills": skills_list,
        "experience": experience,
        "education": education_list,
        "method": method,
        "score": score,
        "justification": justification
    }


@app.post("/upload_and_process")
async def upload_and_process(
    files: List[UploadFile] = File(...),
    job_description: str = Form(...)
):
    global CURRENT_SESSION_ID

    if not job_description.strip():
        raise HTTPException(status_code=400, detail="job_description is required")

    CURRENT_SESSION_ID = int(time.time() * 1000)
    os.makedirs("resumes", exist_ok=True)
    results = []

    for file in files:
        ext = os.path.splitext(file.filename)[1]
        safe_name = f"{uuid.uuid4().hex}{ext}"
        path = os.path.join("resumes", safe_name)

        with open(path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        text = load_resume(path)
        name = extract_name(text, path)
        emails = extract_emails(text, path)
        phones = extract_phones(text, path)
        skills = extract_skills(text, path)
        experience = extract_years_experience(text, path)
        education = extract_education(text, path)

        # Score resume against JD
        method, score, justification = scorer.score(text, job_description)

        resume_id = insert_resume(
            conn,
            file.filename,
            name,
            emails[0] if emails else "",
            phones[0] if phones else "",
            json.dumps(skills),
            experience,
            json.dumps(education),
            method,
            score,
            justification,
            text,
            CURRENT_SESSION_ID
        )
        results.append({"id": resume_id, "filename": file.filename})

    return {"count": len(results), "results": results}
