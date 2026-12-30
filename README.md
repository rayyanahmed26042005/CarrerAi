# CareerPilot AI (`CarrerAi`)

Automated job-search assistant tailored around your **real** resumes (`EdgeProfile.tex` and `Ai_and_backend.tex`), GitHub projects, and strict Hyderabad / Remote preferences — scheduled daily at **8:00 PM IST** (`30 14 * * *` UTC) via GitHub Actions.

## Platform & Compliance Policy
- **ONLY 8 allowed platforms:** `Naukri`, `Indeed`, `Internshala`, `LinkedIn`, `Wellfound`, `Glassdoor`, `Angel.co`, `Idealist`.
- **Disabled / removed:** `Remotive`, `Greenhouse`, `Lever`, `Arbeitnow`.
- **No unauthorized bots** scrape or auto-apply on login-gated portals. Job alerts are parsed from your own Gmail inbox via OAuth.
- **Priority Edge AI web-search fallback:** When priority companies (`NVIDIA`, `Qualcomm`, `Apple`, `Samsung`, `MediaTek`, `ARM`, `AMD`, `Intel`, `Google`, etc.) have no alert posts, CareerPilot uses sanctioned **Tavily** (`TAVILY_API_KEY`) or **SerpAPI** (`SERPAPI_KEY`) search APIs — never scraping search-engine anti-bot pages.

## Filtering & 6-Track Taxonomy
- **Location:** **Hyderabad / Telangana (no relocation)** or **Remote** (rejects other Indian cities & region-locked foreign remote).
- **Level:** **Fresher / 0 yrs / Intern / 2027 batch**.
- **Salary:** `>= 6 LPA` when listed (keeps undisclosed & paid intern stipends).
- **6 Tracks (with synonym expansion via `src/taxonomy_expander.py`):**
  1. `Edge AI` (`EdgeProfile.tex`)
  2. `Embedded / Systems` (`EdgeProfile.tex`)
  3. `AI / ML` (`Ai_and_backend.tex`)
  4. `Backend` (`Ai_and_backend.tex`)
  5. `SDE` (`Ai_and_backend.tex`)
  6. `AI Infrastructure` (`EdgeProfile.tex`)

## GitHub Actions Secrets Required
Add these under **Repo → Settings → Secrets and variables → Actions** (never commit `.env` or `templates/*.tex`):
- `SUPABASE_URL`
- `SUPABASE_PUBLISHABLE_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `DATABASE_URL`
- `DIRECT_URL`
- `TELEGRAM_BOT_KEY`
- `TELEGRAM_CHAT_ID`
- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `REFRESH_TOKEN`
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `TAVILY_API_KEY` *(recommended for live priority Edge AI web-search fallback)*
- `SERPAPI_KEY` *(optional alternative to Tavily)*

## Local Verification
```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.pipeline --dry-run --report-xlsx out/careerpilot_latest.xlsx
```

## Notes
- Original resumes (`EdgeProfile.tex`, `Ai_and_backend.tex`) stay untouched in the private Supabase Storage bucket `careerpilot-resumes/originals/`.
- Tailored single-column ATS resumes (`PDF`, `DOCX`, `LaTeX`) use only verified skills/projects and label ATS delta explicitly as an **internal compatibility estimate** (never an employer ATS score).
- `supabase/schema.sql` is provided for brand-new deployments only; `src/db.py` auto-detects and preserves the existing 37-table `CarrerAi` schema.
