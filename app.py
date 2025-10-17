import streamlit as st
import os
import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

BACKEND_HOST = os.getenv("BACKEND_HOST", "localhost")
BACKEND_PORT = os.getenv("BACKEND_PORT", "8000")
BASE_URL = f"http://{BACKEND_HOST}:{BACKEND_PORT}"

st.set_page_config(page_title="Smart Resume Screener", layout="wide")
st.title("🔎 Smart Resume Screener — Dashboard")

# Session state defaults
if "last_topk" not in st.session_state:
    st.session_state.last_topk = []
if "show_details" not in st.session_state:
    st.session_state.show_details = {}
if "show_contact" not in st.session_state:
    st.session_state.show_contact = {}

# Sidebar
st.sidebar.header("Backend Settings")
host = st.sidebar.text_input("Host", BACKEND_HOST)
port = st.sidebar.text_input("Port", BACKEND_PORT)
BASE_URL = f"http://{host}:{port}"
st.sidebar.markdown(f"Start backend with: uvicorn backend_api:app --reload --host 0.0.0.0 --port {port}")

# 1) Job Description
st.header("1) Job Description")
job_desc = st.text_area("Paste job description here", height=200)
if os.path.exists("job_description.txt") and st.sidebar.button("Load job_description.txt"):
    job_desc = open("job_description.txt", "r", encoding="utf-8").read()
    st.success("Loaded job_description.txt")

# 2) Upload Resumes
st.header("2) Upload Resumes")
uploaded = st.file_uploader("Upload resumes (PDF/TXT)", type=["pdf", "txt"], accept_multiple_files=True)
if st.button("Process Uploaded Resumes"):
    if not job_desc.strip():
        st.error("Provide a job description.")
    elif not uploaded:
        st.error("Upload at least one resume.")
    else:
        files = [("files", (u.name, u.getbuffer(), u.type or "application/octet-stream")) for u in uploaded]
        data = {"job_description": job_desc}
        with st.spinner("Uploading and processing..."):
            try:
                resp = requests.post(f"{BASE_URL}/upload_and_process", files=files, data=data, timeout=120)
                resp.raise_for_status()
                count = resp.json().get("count", 0)
                st.success(f"Processed {count} resumes.")
            except Exception as e:
                st.error(f"Processing failed: {e}")

st.markdown("---")

# 3) Controls
st.header("Controls")
if st.button("🗑️ Clear All Past Resumes"):
    try:
        requests.get(f"{BASE_URL}/clear_all", timeout=10)
        st.success("All resumes cleared.")
        st.session_state.last_topk = []
        st.session_state.show_details = {}
        st.session_state.show_contact = {}
    except Exception as e:
        st.error(f"Clear failed: {e}")

st.markdown("---")

# 4) Shortlist Top K
st.header("Shortlisted Candidates (Top K)")
top_k = st.number_input("Top K", min_value=1, max_value=50, value=5)
if st.button("Fetch Top K"):
    try:
        resp = requests.get(f"{BASE_URL}/shortlist", params={"top_n": top_k}, timeout=10)
        resp.raise_for_status()
        st.session_state.last_topk = resp.json().get("candidates", [])
        st.session_state.show_details = {}
        st.session_state.show_contact = {}
    except Exception as e:
        st.error(f"Fetch failed: {e}")

for idx, cand in enumerate(st.session_state.last_topk):
    cid = cand["id"]
    st.session_state.show_details.setdefault(cid, False)
    st.session_state.show_contact.setdefault(cid, False)

    st.markdown("---")
    c1, c2 = st.columns([3, 1])
    with c1:
        st.markdown(f"### {idx + 1}. {cand.get('name', 'Unknown')}")
        st.caption(cand.get("filename", ""))
    with c2:
        st.metric("Score", f"{cand.get('score', 0):.1f}/10")

    if st.button("📋 Show Details", key=f"det{cid}"):
        st.session_state.show_details[cid] = not st.session_state.show_details[cid]
    if st.button("📞 Contact Info", key=f"con{cid}"):
        st.session_state.show_contact[cid] = not st.session_state.show_contact[cid]

    if st.session_state.show_details[cid]:
        try:
            d = requests.get(f"{BASE_URL}/candidate/{cid}", timeout=10).json()
            with st.expander("Parsed Resume Details", expanded=True):
                st.write("**Skills:**", d.get("skills", []) or ["—"])
                exp = d.get("experience", 0)
                st.write("**Experience:**", f"{exp} years" if exp else "—")
                st.write("**Education:**", d.get("education", []) or ["—"])
                st.write("**Justification:**")
                st.info(d.get("justification", "—"))
        except Exception as e:
            st.error(f"Error fetching details: {e}")

    if st.session_state.show_contact[cid]:
        try:
            d = requests.get(f"{BASE_URL}/candidate/{cid}", timeout=10).json()
            with st.expander("Contact Information", expanded=True):
                st.write("**Email:**", d.get("email", "—"))
                st.write("**Phone:**", d.get("phone", "—"))
        except Exception as e:
            st.error(f"Error fetching contact: {e}")

st.markdown("---")
