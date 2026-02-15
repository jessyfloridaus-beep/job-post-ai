import re
import datetime
import streamlit as st

# Optional PDF support
try:
    import fitz  # PyMuPDF
    PDF_SUPPORTED = True
except:
    PDF_SUPPORTED = False


# -----------------------------
# Utility Functions
# -----------------------------
def clean_text(t: str) -> str:
    t = t.replace("\u200b", " ").replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def extract_pdf_text(file_bytes) -> str:
    if not PDF_SUPPORTED:
        return ""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    full = []
    for page in doc:
        full.append(page.get_text("text"))
    return "\n".join(full)


def normalize_bn_en(s: str) -> str:
    s = s.lower()
    s = s.replace("–", "-").replace("—", "-")
    s = re.sub(r"[^\w\s\-\+\.%,:/]", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def extract_requirements_from_job(job_text: str):
    """
    Very strong rule-based extractor.
    Works offline.
    """
    t = job_text

    # Common Bangla + English keywords
    edu_patterns = [
        r"(শিক্ষাগত যোগ্যতা|শিক্ষাগত যোগ্যতাঃ|education|qualification)\s*[:：]?\s*(.*)",
        r"(স্নাতক|স্নাতকোত্তর|এইচএসসি|এসএসসি|ডিপ্লোমা|মাস্টার্স|honours|bachelor|masters)"
    ]

    exp_patterns = [
        r"(অভিজ্ঞতা|experience)\s*[:：]?\s*(.*)",
        r"(\d+\s*(?:বছর|years?)\s*(?:অভিজ্ঞতা|experience))"
    ]

    location_patterns = [
        r"(কর্মস্থল|চাকরির স্থান|job location|location)\s*[:：]?\s*(.*)",
        r"(ঢাকা|চট্টগ্রাম|সিলেট|রাজশাহী|খুলনা|বরিশাল|রংপুর|ময়মনসিংহ|bangladesh)"
    ]

    # Extract lines
    lines = [x.strip() for x in t.splitlines() if x.strip()]
    edu_lines = []
    exp_lines = []
    loc_lines = []
    keyword_lines = []

    for ln in lines:
        n = normalize_bn_en(ln)

        if re.search(r"(শিক্ষাগত|education|qualification|bachelor|masters|honours|ssc|hsc|diploma)", n):
            edu_lines.append(ln)

        if re.search(r"(অভিজ্ঞতা|experience|years?|বছর)", n):
            exp_lines.append(ln)

        if re.search(r"(কর্মস্থল|চাকরির স্থান|location|ঢাকা|চট্টগ্রাম|khulna|sylhet|rajshahi|rangpur|barishal)", n):
            loc_lines.append(ln)

        # Keywords: skills, computer, MS Office, etc
        if re.search(r"(ms office|excel|word|powerpoint|typing|communication|কম্পিউটার|অফিস|ইংরেজি|english|দক্ষতা|skill)", n):
            keyword_lines.append(ln)

    # fallback: top 10 important words
    words = re.findall(r"[a-zA-Z]{3,}|[\u0980-\u09FF]{2,}", t)
    freq = {}
    for w in words:
        w2 = normalize_bn_en(w)
        if len(w2) < 3:
            continue
        if w2 in ["and", "the", "for", "with", "you", "your", "job", "apply", "post", "date"]:
            continue
        freq[w2] = freq.get(w2, 0) + 1

    top_keywords = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:20]
    top_keywords = [k for k, v in top_keywords]

    return {
        "education": list(dict.fromkeys(edu_lines))[:12],
        "experience": list(dict.fromkeys(exp_lines))[:12],
        "location": list(dict.fromkeys(loc_lines))[:10],
        "skills": list(dict.fromkeys(keyword_lines))[:12],
        "top_keywords": top_keywords
    }


def score_cv_against_job(cv_text: str, job_info: dict):
    """
    Offline scoring.
    Uses multi-factor match.
    """
    cvn = normalize_bn_en(cv_text)

    def count_matches(lines):
        matched = []
        for ln in lines:
            ln_n = normalize_bn_en(ln)
            # Extract important tokens from line
            tokens = re.findall(r"[a-zA-Z]{3,}|[\u0980-\u09FF]{2,}", ln_n)
            tokens = [t for t in tokens if len(t) >= 3]
            if not tokens:
                continue
            hit = 0
            for tk in tokens[:10]:
                if tk in cvn:
                    hit += 1
            if hit >= max(1, len(tokens[:10]) // 3):
                matched.append(ln)
        return matched

    edu_matched = count_matches(job_info["education"])
    exp_matched = count_matches(job_info["experience"])
    loc_matched = count_matches(job_info["location"])
    skill_matched = count_matches(job_info["skills"])

    # Keyword scoring
    keyword_hits = 0
    for kw in job_info["top_keywords"]:
        if kw in cvn:
            keyword_hits += 1

    keyword_score = min(100, int((keyword_hits / max(8, len(job_info["top_keywords"]))) * 100))

    # Weighted scoring
    edu_score = 100 if len(job_info["education"]) == 0 else int((len(edu_matched) / max(1, len(job_info["education"]))) * 100)
    exp_score = 100 if len(job_info["experience"]) == 0 else int((len(exp_matched) / max(1, len(job_info["experience"]))) * 100)
    loc_score = 100 if len(job_info["location"]) == 0 else int((len(loc_matched) / max(1, len(job_info["location"]))) * 100)
    skill_score = 100 if len(job_info["skills"]) == 0 else int((len(skill_matched) / max(1, len(job_info["skills"]))) * 100)

    final_score = int(
        edu_score * 0.25 +
        exp_score * 0.25 +
        skill_score * 0.25 +
        keyword_score * 0.15 +
        loc_score * 0.10
    )

    # Recommendation
    if final_score >= 75:
        rec = "✅ আপনার CV এই জবের জন্য ভালো ম্যাচ করছে। আবেদন করতে পারেন।"
    elif final_score >= 55:
        rec = "⚠️ আংশিক ম্যাচ। আবেদন করতে পারেন, তবে CV উন্নত করলে সম্ভাবনা বাড়বে।"
    else:
        rec = "❌ ম্যাচ কম। আবেদন করার আগে CV ও স্কিল উন্নত করা ভালো।"

    # Mismatches
    edu_miss = [x for x in job_info["education"] if x not in edu_matched]
    exp_miss = [x for x in job_info["experience"] if x not in exp_matched]
    loc_miss = [x for x in job_info["location"] if x not in loc_matched]
    skill_miss = [x for x in job_info["skills"] if x not in skill_matched]

    return {
        "final_score": final_score,
        "scores": {
            "education": edu_score,
            "experience": exp_score,
            "location": loc_score,
            "skills": skill_score,
            "keywords": keyword_score
        },
        "matched": {
            "education": edu_matched,
            "experience": exp_matched,
            "location": loc_matched,
            "skills": skill_matched
        },
        "mismatched": {
            "education": edu_miss,
            "experience": exp_miss,
            "location": loc_miss,
            "skills": skill_miss
        },
        "recommendation": rec
    }


def generate_blogger_html(job_text, source, pub_date, deadline, circular_link):
    job_text = clean_text(job_text)

    html = f"""
<!-- ✅ Offline Job Post HTML (Blogger Optimized) -->

<style>
/* Mobile-first, Blogger safe, no bullet rendering bug */
.jobwrap {{
  font-family: Arial, sans-serif;
  max-width: 860px;
  margin: 0 auto;
  padding: 14px;
  line-height: 1.7;
  color: #0f172a;
}}

.sticky-top-banner {{
  position: sticky;
  top: 0;
  z-index: 99999;
  background: linear-gradient(90deg,#0ea5e9,#2563eb);
  color: #fff;
  padding: 12px 14px;
  border-radius: 16px;
  box-shadow: 0 12px 30px rgba(0,0,0,.18);
  margin-bottom: 14px;
}}

.marquee {{
  white-space: nowrap;
  overflow: hidden;
}}

.marquee span {{
  display: inline-block;
  padding-left: 100%;
  animation: scroll 18s linear infinite;
  font-weight: 700;
  font-size: 15px;
}}

@keyframes scroll {{
  0% {{ transform: translateX(0); }}
  100% {{ transform: translateX(-100%); }}
}}

.card {{
  background: #ffffff;
  border-radius: 18px;
  padding: 16px;
  box-shadow: 0 10px 28px rgba(15,23,42,.08);
  border: 1px solid rgba(2,132,199,.12);
  margin-bottom: 14px;
}}

.h1 {{
  font-size: 20px;
  font-weight: 800;
  margin: 0 0 10px;
}}

.meta {{
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 14px;
}}

.pill {{
  background: rgba(37,99,235,.08);
  border: 1px solid rgba(37,99,235,.16);
  padding: 7px 12px;
  border-radius: 999px;
  font-weight: 700;
}}

.deadline-row {{
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-top: 10px;
}}

.btn {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 12px 14px;
  border-radius: 14px;
  text-decoration: none;
  font-weight: 800;
  border: none;
  cursor: pointer;
  transition: transform .15s ease;
}}

.btn:active {{
  transform: scale(.98);
}}

.btn-apply {{
  background: linear-gradient(90deg,#16a34a,#22c55e);
  color: #fff;
  width: 100%;
  font-size: 16px;
}}

.btn-deadline {{
  background: #0f172a;
  color: #fff;
}}

.btn-countdown {{
  background: linear-gradient(90deg,#f97316,#ef4444);
  color: #fff;
}}

.notice {{
  background: rgba(239,68,68,.08);
  border: 1px solid rgba(239,68,68,.22);
  padding: 12px 14px;
  border-radius: 16px;
  font-weight: 700;
}}

.ul {{
  list-style: disc;
  padding-left: 22px;
  margin: 0;
}}

.ul li {{
  margin: 8px 0;
}}

.wide-banner {{
  width: 100%;
  border-radius: 18px;
  overflow: hidden;
  border: 1px solid rgba(2,132,199,.18);
}}

.wide-banner img {{
  width: 100%;
  display: block;
}}

.sticky-cv {{
  position: fixed;
  right: 12px;
  bottom: 12px;
  z-index: 99999;
}}

.cvfloating {{
  background: linear-gradient(90deg,#2563eb,#0ea5e9);
  color: #fff;
  padding: 12px 14px;
  border-radius: 999px;
  font-weight: 900;
  box-shadow: 0 16px 35px rgba(0,0,0,.18);
  border: none;
}}

@media (max-width: 480px) {{
  .jobwrap {{ padding: 10px; }}
  .h1 {{ font-size: 18px; }}
}}
</style>

<div class="jobwrap">

  <!-- Sticky flowing headline -->
  <div class="sticky-top-banner">
    <div class="marquee">
      <span>
        জরুরি নির্দেশনাঃ বিজ্ঞপ্তি পড়ার সময় অন্য কোনো সাইটে চলে গেলে , ব্যাকে এসে আবার চেষ্টা করুন। ঠিক হয়ে যাবে। 
        ATS friendly and best সিভি , কাভার লেটার বানাতে এখনই আমাদের সাথে যোগাযোগ করুনঃ ০১৮৮৭৩৮৮৮২৩
      </span>
    </div>
  </div>

  <!-- Wide banner (you can replace image later) -->
  <div class="wide-banner card">
    <img src="https://blogger.googleusercontent.com/img/b/R29vZ2xl/AVvXsEiP_banner_placeholder.png" alt="Job Circular Banner">
  </div>

  <!-- Main info -->
  <div class="card">
    <div class="h1">📌 নতুন চাকরির বিজ্ঞপ্তি (আজকের)</div>

    <div class="meta">
      <div class="pill">📰 সোর্স: {source}</div>
      <div class="pill">📅 প্রকাশ: {pub_date}</div>
    </div>

    <div class="deadline-row">
      <button class="btn btn-deadline">⏳ আবেদনের শেষ তারিখ: {deadline}</button>
      <button class="btn btn-countdown" id="countdownBtn">⏱️ কাউন্টডাউন লোড হচ্ছে...</button>
    </div>

    <div style="margin-top:12px;">
      <a class="btn btn-apply" href="{circular_link}" target="_blank" rel="nofollow noopener">
        🔍 মূল সার্কুলার দেখুন (Apply Now)
      </a>
    </div>
  </div>

  <!-- Warning Notice -->
  <div class="notice card">
    এই চাকরির জন্য বিজ্ঞাপনদাতা ব্যাক্তি/প্রতিষ্ঠান আপনার কাছ থেকে কোন অর্থ চাইলে কিংবা নিয়োগ প্রক্রিয়া চলাকালীন কোন প্রকার হয়রানিমূলক (শারীরিক/মানসিক) আচরণ করলে অতিসত্ত্বর আমাদেরকে জানান অথবা জবটি রিপোর্ট করুন। চাকরি পাওয়ার জন্য কোন ব্যাক্তি/প্রতিষ্ঠানকে অর্থ প্রদান করবেন না। চাকরিকালীন কোন প্রকার হয়রানির (শারীরিক/মানসিক) সম্ভাবনা থাকলে সেখানে জয়েন করবেন না।
  </div>

  <!-- Job Circular Text -->
  <div class="card">
    <div class="h1">🧾 চাকরির বিজ্ঞপ্তির বিস্তারিত</div>
    <div style="white-space: pre-wrap; font-size: 15px;">{job_text}</div>
  </div>

  <!-- Join buttons -->
  <div class="card">
    <div class="h1">🚀 নতুন জব সার্কুলার পেতে যুক্ত থাকুন</div>

    <ul class="ul">
      <li><b>Male WhatsApp:</b> <a href="https://chat.whatsapp.com/DsUGcy1ge1F4QRZNM0Ellq?mode=ems_copy_t" target="_blank" rel="nofollow noopener">Join Now</a></li>
      <li><b>Female WhatsApp:</b> <a href="https://chat.whatsapp.com/EuZt0ASZ4At2MgreYFWTCG" target="_blank" rel="nofollow noopener">Join Now</a></li>
      <li><b>Telegram:</b> <a href="https://t.me/jobquestbd" target="_blank" rel="nofollow noopener">Join Now</a></li>
    </ul>

    <div style="margin-top:12px;" class="notice">
      📌 ATS friendly and best সিভি , কাভার লেটার বানাতে এখনই আমাদের সাথে যোগাযোগ করুনঃ ০১৮৮৭৩৮৮৮২৩
    </div>
  </div>

</div>

<!-- Sticky CV Match Button (UI only for Blogger) -->
<div class="sticky-cv">
  <button class="cvfloating" onclick="alert('⚠️ Blogger পোস্টে CV Match ফিচার চালাতে হলে আপনার লোকাল অ্যাপ ব্যবহার করতে হবে।\\n\\nএই পোস্টের CV Match রেজাল্ট পেতে আপনার অফলাইন অ্যাপ চালু করে CV আপলোড করুন।')">
    📄 CV Match %
  </button>
</div>

<script>
/* Countdown */
(function() {{
  const deadlineStr = "{deadline}";
  // You should provide deadline in format: YYYY-MM-DD HH:MM
  const target = new Date(deadlineStr.replace(" ", "T"));

  const btn = document.getElementById("countdownBtn");

  function tick() {{
    const now = new Date();
    const diff = target - now;

    if (isNaN(target.getTime())) {{
      btn.innerHTML = "⚠️ কাউন্টডাউন সেট করা হয়নি";
      return;
    }}

    if (diff <= 0) {{
      btn.innerHTML = "⛔ সময় শেষ";
      return;
    }}

    const totalMinutes = Math.floor(diff / 60000);
    const days = Math.floor(totalMinutes / (60*24));
    const hours = Math.floor((totalMinutes % (60*24)) / 60);
    const mins = totalMinutes % 60;

    btn.innerHTML = "⏱️ " + days + " দিন " + hours + " ঘন্টা " + mins + " মিনিট বাকি";
  }}

  tick();
  setInterval(tick, 1000);
}})();

/* 10 second popup */
setTimeout(function() {{
  alert("📢 New Job Circular Alert\\n\\nনতুন যেকোনো জব সার্কুলার পেতে পারেন আপনার মোবাইলে মেসেজ এর মাধ্যেমে। আমাদের হোয়াটসঅ্যাপ, ফেসবুক এবং টেলিগ্রাম গ্রুপে যুক্ত থাকুন, যেকোনো জবের আপডেট জানুন খুব দ্রুত, সহজেই।");
}}, 10000);
</script>
"""
    return html.strip()


# -----------------------------
# Streamlit UI
# -----------------------------
st.set_page_config(page_title="Offline Job Post AI", layout="wide")

st.title("🧠 Offline Job Post Generator + CV Match (No Internet AI)")

tab1, tab2 = st.tabs(["📝 Job Post Generator", "📄 CV Match Checker"])

with tab1:
    st.subheader("১) চাকরির তথ্য দিন → Blogger HTML তৈরি হবে")

    job_text = st.text_area("এখানে Job Circular Text পেস্ট করুন", height=260)

    col1, col2, col3 = st.columns(3)
    with col1:
        source = st.text_input("Job Source", value="dainik azadi")
    with col2:
        pub_date = st.text_input("Publication Date", value="today")
    with col3:
        circular_link = st.text_input("Main Circular View Link", value="https://prnt.sc/gWczD7IAI_XL")

    deadline = st.text_input("Application Deadline (Format: YYYY-MM-DD HH:MM)", value="2026-02-20 23:59")

    if st.button("✅ Generate Blogger HTML"):
        if not job_text.strip():
            st.error("❌ Job Circular Text খালি রাখা যাবে না।")
        else:
            html = generate_blogger_html(job_text, source, pub_date, deadline, circular_link)
            st.success("✅ HTML Ready! নিচের কোড কপি করে Blogger পোস্টে Paste করুন।")
            st.code(html, language="html")

with tab2:
    st.subheader("২) CV Upload করুন → Real Match Score পাবেন")

    job_text_for_match = st.text_area("Job Circular Text (CV Match এর জন্য)", height=200)

    uploaded = st.file_uploader("Upload CV (.txt or .pdf)", type=["txt", "pdf"])

    if st.button("🔍 Check CV Match"):
        if not job_text_for_match.strip():
            st.error("❌ Job Circular Text দিতে হবে।")
        elif uploaded is None:
            st.error("❌ CV ফাইল আপলোড করুন।")
        else:
            # Read CV
            if uploaded.name.lower().endswith(".txt"):
                cv_text = uploaded.read().decode("utf-8", errors="ignore")
            else:
                if not PDF_SUPPORTED:
                    st.error("❌ PDF সাপোর্ট নেই। PyMuPDF ইনস্টল করুন: pip install pymupdf")
                    st.stop()
                cv_text = extract_pdf_text(uploaded.read())

            job_info = extract_requirements_from_job(job_text_for_match)
            result = score_cv_against_job(cv_text, job_info)

            st.success(f"✅ Final CV Match Score: {result['final_score']}%")
            st.info(result["recommendation"])

            st.write("### 📊 Breakdown")
            st.json(result["scores"])

            with st.expander("✅ Matched Details"):
                st.json(result["matched"])

            with st.expander("❌ Mismatched Details"):
                st.json(result["mismatched"])
