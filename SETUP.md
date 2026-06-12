# Free API Setup Guide — Using Groq

This project runs **entirely on free APIs**. You only need Python 3.10+ and internet.

---

## APIs Used — All Free

| API | Purpose | Key Needed? | Free Limit |
|-----|---------|------------|------------|
| **Groq** | LLM (query expansion + why_match) | ✅ Yes (free) | ~14,400 req/day |
| **Semantic Scholar** | Research paper search | Optional (free key = faster) | 1 req/s free |
| **OpenAlex** | Professor affiliations & h-index | ❌ No key needed | ~10 req/s |

---

## Step 1 — Get Your FREE Groq API Key (2 minutes)

Groq runs LLaMA 3.3 70B for free — it's faster than most paid APIs.

1. Go to **https://console.groq.com**
2. Click **"Sign Up"** — use Google, GitHub, or email (all free)
3. After login, click **"API Keys"** in the left sidebar
4. Click **"Create API Key"**, give it any name (e.g. `phd-tool`)
5. Copy the key — it starts with **`gsk_`**, e.g. `gsk_abc123xyz...`

> **Free limits:** 14,400 requests/day, 30 requests/minute — more than enough for this project.

---

## Step 2 — Install & Run

```bash
# 1. Unzip the project
unzip phd_shortlist_builder.zip
cd phd_shortlist_builder

# 2. Install the only dependency
pip install requests

# 3. Set your Groq key
# Mac / Linux:
export GROQ_API_KEY=gsk_YOUR_KEY_HERE

# Windows Command Prompt:
set GROQ_API_KEY=gsk_YOUR_KEY_HERE

# Windows PowerShell:
$env:GROQ_API_KEY="gsk_YOUR_KEY_HERE"

# 4. Run — single command, end to end
python run.py --profile sample_profiles/student_001.json --output sample_output/
```

**Expected output:**
```
10:05:11 [INFO] Stage 1: Parsing profile & expanding queries
10:05:11 [INFO] Using Groq free API (llama-3.3-70b-versatile) for profile parsing
10:05:13 [INFO] Stage 2: Searching Semantic Scholar for relevant papers
...
============================================================
PhD Shortlist Complete — student_001
Total recommendations : 87
Wall-clock time       : 280.3s
  reach  : 22
  target : 35
  safety : 30
Output : sample_output/student_001.json
============================================================
```

---

## Step 3 — Optional: Free Semantic Scholar Key (makes it 10× faster)

Without this key the pipeline still fully works — it just waits 1 second between
each paper search call. With the free key: 10 calls/second.

1. Go to **https://www.semanticscholar.org/product/api**
2. Click **"Get API Key"** — fill in a short form (name, email, use-case)
3. Key arrives by email within minutes
4. Set it:
   ```bash
   export S2_API_KEY=your_s2_key_here
   ```

---

## Step 4 — Use Your Own Student Profile

Edit `sample_profiles/student_001.json` or create a new file with this structure:

```json
{
  "student_id": "student_002",
  "name": "Your Name",
  "research_interests": [
    "machine learning for drug discovery",
    "protein structure prediction",
    "graph neural networks in biology"
  ],
  "target_countries": ["USA", "UK", "Canada", "Germany"],
  "target_intake": { "semester": "Fall", "year": 2025 },
  "skills": ["Python", "PyTorch", "RDKit", "..."],
  "citizenship": "India",
  "education": [...],
  "intro_call_summary": "..."
}
```

Then run:
```bash
python run.py --profile sample_profiles/student_002.json
```

---

## Zero-Key Mode (No LLM, fully offline after install)

Works without any keys — just calls the free public Semantic Scholar and OpenAlex APIs.
The `why_match` blurbs use smart templates instead of LLM text.

```bash
python run.py --profile sample_profiles/student_001.json
```

---

## Troubleshooting

| Error | Fix |
|-------|-----|
| `ModuleNotFoundError: requests` | Run `pip install requests` |
| `401 Unauthorized` from Groq | Key is wrong or not set — check `echo $GROQ_API_KEY` |
| `429 Too Many Requests` from Groq | Hit the 30 req/min limit — pipeline auto-retries |
| `Rate limited by S2` messages | Normal without S2 key — just slower, auto-retries |
| Fewer than 50 recommendations | Broaden `target_countries` or `research_interests` in profile |

---

## Total Cost

| Service | Cost |
|---------|------|
| Groq API (LLaMA 3.3 70B free tier) | **$0** |
| Semantic Scholar API | **$0** |
| OpenAlex API | **$0** |
| **Total** | **$0** |
