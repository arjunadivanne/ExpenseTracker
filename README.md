# SpendWise UPI — Smart Expense Tracker

A full-stack Smart Expense Tracker built for **Indian UPI and bank statements** so you, your friends, and your family can track personal spending privately or share **Household / Group** spaces.

- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS + Recharts + TanStack Query
- **Backend:** FastAPI + `pandas` + `openpyxl`/`xlrd` + `pdfplumber` + optional `google-genai`
- **Database & Auth:** Supabase (PostgreSQL with Row Level Security + Supabase Auth)

---

## Key Features
- **Multi-format uploads:** CSV, Excel (`.xlsx`/`.xls`), and digital text-based PDFs (HDFC, SBI, ICICI, PhonePe, Paytm, Google Pay) with live preview & manual column mapping fallback.
- **Deduplication & transfer detection:** Overlapping statements skip duplicates automatically while preserving genuine same-day identical small payments (e.g., two ₹20 teas).
- **Hybrid categorization:** Learned user/household rules → ~100 curated Indian merchant rules → optional Gemini AI fallback (deduplicated merchant strings only, zero PII).
- **Explainable anomaly detection:** Flags category spikes (Median/MAD Z-score), possible duplicates (48h), subscription price jumps (>15%), new large merchants, and global outliers—each with a plain-English reason and one-click *Looks normal* dismissal.
- **Next-month spending forecast:** Separates recurring bills/SIPs from variable spending, uses EWMA / weighted avg / run-rate based on history depth, provides a low–high confidence band, and lets you toggle anomaly exclusion.
- **Friends & Family sharing:** Keep personal spending private under Postgres RLS while sharing Household spaces via 8-character invite codes.

---

## Local Setup

### 1. Create a Supabase Project & Run Schema
1. Create a free project at https://supabase.com.
2. Open **SQL Editor → New Query**, paste [`supabase/migrations/001_initial_schema.sql`](supabase/migrations/001_initial_schema.sql), and click **Run**.
3. Copy your **Project URL** and **anon/publishable key** from **Settings → API**.

### 2. Backend Setup (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend/.env with your SUPABASE_URL and SUPABASE_ANON_KEY
# (Optional: add GEMINI_API_KEY to enable AI fallback for unknown UPI handles)

# Generate anonymized sample statements in samples/
python scripts/generate_samples.py

# Run tests
pytest -v

# Start API server (http://localhost:8000)
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup (React + Vite)
> Requires Node.js 20 LTS or 22 LTS (`winget install OpenJS.NodeJS.LTS`).

```powershell
cd frontend
npm install
Copy-Item .env.example .env
# Edit frontend/.env with your VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY

npm run dev
# Opens at http://localhost:5173
```

---

## Testing with Sample Statements
After signing up and logging in, go to **Upload Statement** and try uploading the generated files inside `samples/`:
1. `hdfc_bank_sample.csv` — 3 months of spending with anomalies (Swiggy spike, Netflix duplicate, Airtel price jump, Sharma Electronics large new spend).
2. `sbi_bank_sample.csv` — overlapping Zerodha row (verifies deduplication) + two identical ₹20 Chai Point payments on the same day.
3. `icici_bank_sample.xlsx` — Excel statement format.
4. `phonepe_sample.pdf` & `gpay_sample.pdf` — digital UPI PDFs.
