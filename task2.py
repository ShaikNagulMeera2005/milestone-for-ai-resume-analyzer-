"""
Complete AI-Powered Resume Analyzer
Integrates your existing app with LLM capabilities
Run: streamlit run app.py
"""

import streamlit as st
import sqlite3
import hashlib
import json
import os
import time
from datetime import datetime
import io
import pandas as pd

# ---------------------- CONFIG ---------------------- #

st.set_page_config(
    page_title="AI Resume Analyzer",
    page_icon="📄",
    layout="centered"
)

DB_NAME = "resume_app.db"
ADMIN_EMAIL = "admin@site.com"
ADMIN_PASSWORD = "Admin@123"

# ---------------------- LLM INTEGRATION ---------------------- #

class SimpleLLMAnalyzer:
    """Simplified LLM analyzer with OpenAI"""
    
    def __init__(self):
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.client = None
        self.total_cost = 0.0
        
        if self.api_key:
            try:
                from openai import OpenAI
                self.client = OpenAI(api_key=self.api_key)
            except ImportError:
                st.error("OpenAI not installed. Run: pip install openai")
    
    def _make_call(self, prompt: str, max_tokens: int = 2000):
        """Make LLM API call"""
        if not self.client:
            return None
            
        try:
            response = self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are an expert resume analyst. Return only valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=max_tokens
            )
            
            content = response.choices[0].message.content
            tokens = response.usage.total_tokens
            cost = (tokens / 1000) * 0.002  # Approximate cost
            self.total_cost += cost
            
            return self._parse_json(content)
        except Exception as e:
            st.error(f"AI Analysis Error: {str(e)}")
            return None
    
    def _parse_json(self, text: str):
        """Parse JSON from response"""
        try:
            text = text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
            return json.loads(text.strip())
        except:
            return None
    
    def analyze_strengths(self, resume_text: str):
        """Analyze resume strengths"""
        prompt = f"""Analyze this resume and identify 5-7 key STRENGTHS.

Resume:
{resume_text[:3000]}

Return JSON format:
{{
  "strengths": [
    {{
      "point": "Clear strength description",
      "example": "Specific example from resume",
      "confidence": 85,
      "category": "content"
    }}
  ]
}}"""
        return self._make_call(prompt)
    
    def analyze_weaknesses(self, resume_text: str):
        """Analyze resume weaknesses"""
        prompt = f"""Analyze this resume and identify 5-7 areas that NEED IMPROVEMENT.

Resume:
{resume_text[:3000]}

Return JSON format:
{{
  "weaknesses": [
    {{
      "point": "Clear weakness description",
      "example": "Specific location in resume",
      "severity": "moderate",
      "category": "content"
    }}
  ]
}}"""
        return self._make_call(prompt)
    
    def extract_skills(self, resume_text: str):
        """Extract skills from resume"""
        prompt = f"""Extract ALL skills from this resume and categorize them.

Resume:
{resume_text[:3000]}

Return JSON format:
{{
  "technical_skills": ["Python", "React", "SQL"],
  "soft_skills": ["Leadership", "Communication"],
  "certifications": ["AWS Certified"],
  "domain_knowledge": ["Healthcare IT"]
}}"""
        return self._make_call(prompt)

# ---------------------- DATABASE ---------------------- #

def get_connection():
    return sqlite3.connect(DB_NAME, check_same_thread=False)

def create_tables():
    conn = get_connection()
    cur = conn.cursor()
    
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    
    cur.execute("""
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT NOT NULL,
            filename TEXT NOT NULL,
            uploaded_at TEXT NOT NULL,
            num_words INTEGER,
            num_lines INTEGER,
            num_chars INTEGER,
            top_keywords TEXT,
            ai_strengths TEXT,
            ai_weaknesses TEXT,
            ai_skills TEXT,
            ai_cost REAL
        )
    """)
    
    conn.commit()
    conn.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def get_user_by_email(email: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name, email, password_hash FROM users WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return row

def create_user(name: str, email: str, password: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        (name, email, hash_password(password), datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def save_resume_with_ai(user_email, filename, stats, ai_results):
    """Save resume with AI analysis results"""
    conn = get_connection()
    cur = conn.cursor()
    
    ai_strengths = json.dumps(ai_results.get('strengths')) if ai_results.get('strengths') else None
    ai_weaknesses = json.dumps(ai_results.get('weaknesses')) if ai_results.get('weaknesses') else None
    ai_skills = json.dumps(ai_results.get('skills')) if ai_results.get('skills') else None
    
    cur.execute("""
        INSERT INTO resumes 
        (user_email, filename, uploaded_at, num_words, num_lines, num_chars, 
         top_keywords, ai_strengths, ai_weaknesses, ai_skills, ai_cost)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        user_email, filename, datetime.now().isoformat(),
        stats.get("num_words"), stats.get("num_lines"), stats.get("num_chars"),
        ", ".join(stats.get("top_keywords", [])),
        ai_strengths, ai_weaknesses, ai_skills,
        ai_results.get('cost', 0.0)
    ))
    
    conn.commit()
    conn.close()

# ---------------------- RESUME ANALYSIS ---------------------- #

def extract_text_from_resume(uploaded_file, file_ext: str) -> str:
    """Extract text from uploaded file"""
    raw_bytes = uploaded_file.read()
    buffer = io.BytesIO(raw_bytes)
    file_ext = file_ext.lower()
    
    if file_ext == "pdf":
        try:
            from PyPDF2 import PdfReader
            text = ""
            reader = PdfReader(buffer)
            for page in reader.pages:
                text += (page.extract_text() or "") + "\n"
            return text
        except ImportError:
            st.error("PyPDF2 not installed. Run: pip install PyPDF2")
            return ""
    
    elif file_ext == "docx":
        try:
            import docx
            document = docx.Document(buffer)
            return "\n".join([para.text for para in document.paragraphs])
        except ImportError:
            st.error("python-docx not installed. Run: pip install python-docx")
            return ""
    
    elif file_ext == "txt":
        return raw_bytes.decode("utf-8", errors="ignore")
    
    return ""

def analyze_text(text: str) -> dict:
    """Basic text analysis"""
    lines = text.splitlines()
    words = text.split()
    
    keyword_candidates = [
        "Python", "Java", "JavaScript", "C++", "Machine Learning",
        "Data Science", "React", "Node", "Django", "AWS",
        "Experience", "Education", "Projects", "Skills"
    ]
    
    lower_text = text.lower()
    top_keywords = [k for k in keyword_candidates if k.lower() in lower_text]
    
    return {
        "num_chars": len(text),
        "num_lines": len(lines),
        "num_words": len(words),
        "top_keywords": top_keywords[:10]
    }

# ---------------------- SESSION STATE ---------------------- #

def init_session_state():
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if "role" not in st.session_state:
        st.session_state.role = None
    if "user_email" not in st.session_state:
        st.session_state.user_email = None
    if "user_name" not in st.session_state:
        st.session_state.user_name = None

def logout():
    st.session_state.authenticated = False
    st.session_state.role = None
    st.session_state.user_email = None
    st.session_state.user_name = None

# ---------------------- PAGES ---------------------- #

def login_page():
    st.title("📄 AI Resume Analyzer")
    st.markdown("##### Intelligent resume analysis powered by AI")
    
    with st.container():
        st.markdown("### Login / Sign up")
        
        name = st.text_input("Full Name")
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        confirm_password = st.text_input("Confirm Password", type="password")
        
        col1, col2 = st.columns([1, 1])
        
        with col1:
            if st.button("Login / Sign up", use_container_width=True):
                # Admin login
                if email.strip().lower() == ADMIN_EMAIL.lower():
                    if password == ADMIN_PASSWORD:
                        st.success("Logged in as administrator.")
                        st.session_state.authenticated = True
                        st.session_state.role = "admin"
                        st.session_state.user_email = ADMIN_EMAIL
                        st.session_state.user_name = "Administrator"
                        st.rerun()
                    else:
                        st.error("Invalid admin credentials.")
                    return
                
                # Validation
                if not name.strip():
                    st.error("Name is required.")
                    return
                if "@" not in email or "." not in email:
                    st.error("Invalid email.")
                    return
                if len(password) < 8:
                    st.error("Password must be at least 8 characters.")
                    return
                if password != confirm_password:
                    st.error("Passwords don't match.")
                    return
                
                # Login or signup
                user = get_user_by_email(email.strip().lower())
                if user:
                    if hash_password(password) == user[3]:
                        st.success("Login successful.")
                        st.session_state.authenticated = True
                        st.session_state.role = "user"
                        st.session_state.user_email = user[2]
                        st.session_state.user_name = user[1]
                        st.rerun()
                    else:
                        st.error("Incorrect password.")
                else:
                    try:
                        create_user(name.strip(), email.strip().lower(), password)
                        st.success("Account created! You are now logged in.")
                        st.session_state.authenticated = True
                        st.session_state.role = "user"
                        st.session_state.user_email = email.strip().lower()
                        st.session_state.user_name = name.strip()
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("Email already registered.")

def resume_upload_page():
    st.sidebar.markdown(f"**User:** {st.session_state.user_name}")
    if st.sidebar.button("Logout"):
        logout()
        st.rerun()
    
    st.title("📄 Upload & Analyze Your Resume")
    
    st.markdown("""
        Upload your resume in **PDF**, **DOCX**, or **TXT** format.
        Our AI will analyze it and provide detailed insights.
    """)
    
    uploaded_file = st.file_uploader(
        "Choose your resume file",
        type=["pdf", "docx", "txt"]
    )
    
    if uploaded_file:
        file_ext = uploaded_file.name.split(".")[-1].lower()
        file_size_kb = uploaded_file.size / 1024
        
        with st.expander("File details"):
            st.write(f"**Filename:** {uploaded_file.name}")
            st.write(f"**Type:** {file_ext.upper()}")
            st.write(f"**Size:** {file_size_kb:.1f} KB")
        
        if st.button("🤖 Analyze with AI", use_container_width=True, type="primary"):
            # Extract text
            text = extract_text_from_resume(uploaded_file, file_ext)
            
            if not text.strip():
                st.error("Could not extract text. Please upload a valid resume.")
                return
            
            # Basic analysis
            stats = analyze_text(text)
            
            # Display basic stats
            st.subheader("📊 Basic Statistics")
            col1, col2, col3 = st.columns(3)
            col1.metric("Words", stats["num_words"])
            col2.metric("Lines", stats["num_lines"])
            col3.metric("Characters", stats["num_chars"])
            
            if stats["top_keywords"]:
                st.markdown("**Detected Keywords:**")
                st.write(", ".join(stats["top_keywords"]))
            
            # AI Analysis
            api_key = os.getenv("OPENAI_API_KEY")
            
            if not api_key:
                st.warning("⚠️ AI Analysis unavailable - OPENAI_API_KEY not set")
                st.info("""
                    To enable AI analysis:
                    1. Get an API key from https://platform.openai.com/api-keys
                    2. Set environment variable: `export OPENAI_API_KEY=your-key`
                    3. Or create a .env file with: `OPENAI_API_KEY=your-key`
                """)
                ai_results = {}
            else:
                st.markdown("---")
                st.subheader("🤖 AI-Powered Analysis")
                
                analyzer = SimpleLLMAnalyzer()
                ai_results = {}
                
                with st.spinner("AI is analyzing your resume... This may take 15-30 seconds."):
                    # Run analyses
                    ai_results['strengths'] = analyzer.analyze_strengths(text)
                    ai_results['weaknesses'] = analyzer.analyze_weaknesses(text)
                    ai_results['skills'] = analyzer.extract_skills(text)
                    ai_results['cost'] = analyzer.total_cost
                
                # Display AI Results
                tab1, tab2, tab3 = st.tabs(["💪 Strengths", "⚠️ Areas to Improve", "🎯 Skills"])
                
                with tab1:
                    if ai_results.get('strengths'):
                        strengths = ai_results['strengths'].get('strengths', [])
                        for s in strengths:
                            with st.container():
                                st.markdown(f"**✓ {s['point']}**")
                                st.caption(f"Category: {s['category']} | Confidence: {s['confidence']}%")
                                if s.get('example'):
                                    st.info(f"📝 {s['example'][:200]}...")
                                st.markdown("")
                    else:
                        st.info("No strengths analysis available")
                
                with tab2:
                    if ai_results.get('weaknesses'):
                        weaknesses = ai_results['weaknesses'].get('weaknesses', [])
                        severity_emoji = {"minor": "🟡", "moderate": "🟠", "critical": "🔴"}
                        
                        for w in weaknesses:
                            emoji = severity_emoji.get(w.get('severity', 'moderate'), '⚠️')
                            with st.container():
                                st.markdown(f"{emoji} **{w['point']}**")
                                st.caption(f"Severity: {w.get('severity', 'N/A')} | Category: {w['category']}")
                                if w.get('example'):
                                    st.warning(f"📍 {w['example'][:200]}...")
                                st.markdown("")
                    else:
                        st.info("No weaknesses analysis available")
                
                with tab3:
                    if ai_results.get('skills'):
                        skills = ai_results['skills']
                        
                        col_tech, col_soft = st.columns(2)
                        
                        with col_tech:
                            st.markdown("**💻 Technical Skills**")
                            tech_skills = skills.get('technical_skills', [])
                            for skill in tech_skills[:10]:
                                st.markdown(f"- {skill}")
                        
                        with col_soft:
                            st.markdown("**🤝 Soft Skills**")
                            soft_skills = skills.get('soft_skills', [])
                            for skill in soft_skills[:10]:
                                st.markdown(f"- {skill}")
                        
                        if skills.get('certifications'):
                            st.markdown("**🏆 Certifications**")
                            for cert in skills['certifications'][:5]:
                                st.markdown(f"- {cert}")
                    else:
                        st.info("No skills analysis available")
                
                if ai_results.get('cost'):
                    st.caption(f"💰 AI Analysis Cost: ${ai_results['cost']:.4f}")
            
            # Save to database
            save_resume_with_ai(
                st.session_state.user_email,
                uploaded_file.name,
                stats,
                ai_results
            )
            
            st.success("✅ Resume analyzed and saved successfully!")
            
            # Preview
            with st.expander("Preview extracted text (first 1000 characters)"):
                st.text(text[:1000])

def admin_dashboard():
    st.sidebar.markdown("**Role:** Administrator")
    if st.sidebar.button("Logout"):
        logout()
        st.rerun()
    
    st.title("👨‍💼 Admin Dashboard")
    
    conn = get_connection()
    
    tab1, tab2 = st.tabs(["Users", "Resumes"])
    
    with tab1:
        st.subheader("Registered Users")
        users_df = pd.read_sql_query(
            "SELECT id, name, email, created_at FROM users", conn
        )
        if users_df.empty:
            st.info("No users registered yet.")
        else:
            st.dataframe(users_df, use_container_width=True)
    
    with tab2:
        st.subheader("Uploaded Resumes")
        resumes_df = pd.read_sql_query(
            """
            SELECT id, user_email, filename, uploaded_at,
                   num_words, num_lines, ai_cost
            FROM resumes
            ORDER BY uploaded_at DESC
            """,
            conn
        )
        if resumes_df.empty:
            st.info("No resumes uploaded yet.")
        else:
            st.dataframe(resumes_df, use_container_width=True)
            
            # Stats
            total_cost = resumes_df['ai_cost'].sum() if 'ai_cost' in resumes_df.columns else 0
            st.metric("Total AI Cost", f"${total_cost:.2f}")
    
    conn.close()

# ---------------------- MAIN APP ---------------------- #

def main():
    create_tables()
    init_session_state()
    
    with st.sidebar:
        st.markdown("### 📄 AI Resume Analyzer")
        st.caption("Powered by GPT-3.5")
    
    if not st.session_state.authenticated:
        login_page()
    else:
        if st.session_state.role == "admin":
            admin_dashboard()
        else:
            resume_upload_page()

if __name__ == "__main__":
    main()