import sqlite3
import os
import json
from typing import List

DEFAULT_DB = os.getenv("DB_PATH", "resumes.db")

def init_db(db_path: str = DEFAULT_DB):
    conn = sqlite3.connect(db_path, check_same_thread=False)
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS resumes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT,
        name TEXT,
        email TEXT,
        phone TEXT,
        skills JSON,
        experience INTEGER,
        education JSON,
        method TEXT,
        score REAL,
        justification TEXT,
        raw_text TEXT,
        session_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    conn.commit()

    existing = {r[1] for r in cur.execute("PRAGMA table_info(resumes)").fetchall()}
    needed = {
        "skills": "ALTER TABLE resumes ADD COLUMN skills JSON",
        "education": "ALTER TABLE resumes ADD COLUMN education JSON",
        "session_id": "ALTER TABLE resumes ADD COLUMN session_id INTEGER",
        "created_at": "ALTER TABLE resumes ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"
    }
    for col, sql in needed.items():
        if col not in existing:
            try:
                cur.execute(sql)
                conn.commit()
            except:
                pass
    return conn


def insert_resume(conn, filename: str, name: str, email: str, phone: str,
                  skills: List[str], experience: int, education: List[str],
                  method: str, score: float, justification: str,
                  raw_text: str, session_id: int):
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO resumes (
        filename, name, email, phone,
        skills, experience, education,
        method, score, justification,
        raw_text, session_id
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        filename, name, email, phone,
        json.dumps(skills), experience, json.dumps(education),
        method, score, justification,
        raw_text[:20000], session_id
    ))
    conn.commit()
    return cur.lastrowid


def all_candidates(conn):
    cur = conn.cursor()
    cur.execute("SELECT id, name, filename FROM resumes ORDER BY id DESC")
    return cur.fetchall()


def get_candidate(conn, candidate_id: int):
    cur = conn.cursor()
    cur.execute("""
    SELECT id, filename, name, email, phone,
        skills, experience, education,
        method, score, justification,
        raw_text, session_id
    FROM resumes WHERE id = ?
    """, (candidate_id,))
    row = cur.fetchone()
    if not row:
        return None
    return row


def clear_all(conn):
    cur = conn.cursor()
    cur.execute("DELETE FROM resumes")
    conn.commit()


def get_top_current_session(conn, limit=5):
    cur = conn.cursor()
    cur.execute("SELECT MAX(session_id) FROM resumes")
    latest = cur.fetchone()[0]
    if not latest:
        return []
    cur.execute("""
    SELECT id, name, filename, score, method
    FROM resumes
    WHERE session_id = ?
    ORDER BY score DESC
    LIMIT ?
    """, (latest, limit))
    return cur.fetchall()
