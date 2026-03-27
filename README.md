<div align="center">

<img src="https://img.shields.io/badge/AIUSIO-Alternance%20AI%20Engine-F04E45?style=for-the-badge&logoColor=white" />

# AIUSIO
### AI-powered alternance application engine for French students

**Upload your CV once. Get matched offers. AI adapts everything. You review & approve. Done.**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Groq](https://img.shields.io/badge/Groq-Llama%203.3%2070B-F55036?style=flat-square)](https://groq.com)
[![Playwright](https://img.shields.io/badge/Playwright-Chromium-45ba4b?style=flat-square&logo=playwright&logoColor=white)](https://playwright.dev)
[![License](https://img.shields.io/badge/License-MIT-gold?style=flat-square)](LICENSE)

[Features](#-features) · [Demo](#-demo) · [Quick Start](#-quick-start) · [Architecture](#-architecture) · [Roadmap](#-roadmap)

</div>

---

## 🎯 The problem

French alternance students apply to **30–50 companies per season**. Each application requires:
- Finding relevant offers across multiple job boards
- Rewriting the CV to match each offer's ATS keywords
- Writing a personalised *lettre de motivation*
- Manually filling and submitting forms

That's **2–3 hours per application**. AIUSIO reduces it to **minutes**.

---

## ✨ Features

| Feature | Description |
|---|---|
| 📄 **Smart CV Parsing** | Upload PDF or DOCX — AI extracts structured data instantly |
| 🔍 **Multi-platform Job Scraping** | Scrapes LinkedIn, Indeed & Glassdoor simultaneously |
| 🤖 **ATS Optimisation** | AI rewrites your CV with each offer's exact keywords |
| ✉️ **Cover Letter Generation** | Personalised *lettre de motivation* in French, 3 tones |
| ✅ **Human-in-the-loop** | You review and approve every application before submission |
| 🚀 **Auto Submission** | Playwright fills and submits forms automatically |
| 👤 **Contact Finder** | Finds the hiring manager or tech lead for each company |
| 📊 **Application Dashboard** | Track every application and its status in real time |

---

## 🏗 Architecture

```
aiusio/
├── backend/                    ← FastAPI Python API
│   ├── api/
│   │   ├── cv.py               ← POST /cv/upload
│   │   ├── offers.py           ← POST /offers/match
│   │   ├── applications.py     ← adapt / approve / submit
│   │   └── contacts.py         ← GET /contacts/find
│   ├── services/
│   │   ├── ai_adapter.py       ← Groq/Llama: CV rewriting, cover letters
│   │   ├── offer_matcher.py    ← JobSpy scraping + TF-IDF scoring
│   │   └── submitter.py        ← Playwright browser automation
│   ├── core/
│   │   └── cv_parser.py        ← PDF/DOCX text extraction
│   └── db/
│       └── database.py         ← SQLModel: User, CV, Application
└── aiusio.html                 ← Single-file frontend (vanilla JS)
```

---

## 🔄 Application Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Upload CV  │────▶│ Match Offers│────▶│  AI Adapts  │────▶│   Review &  │
│  PDF/DOCX   │     │  LinkedIn   │     │  CV + LM    │     │   Approve   │
│             │     │  Indeed     │     │  per offer  │     │             │
└─────────────┘     │  Glassdoor  │     └─────────────┘     └──────┬──────┘
                    └─────────────┘                                 │
                                                                    ▼
                                                          ┌─────────────────┐
                                                          │  Auto-Submit    │
                                                          │  via Playwright │
                                                          └─────────────────┘
```

---

## ⚡ Quick Start

### Prerequisites
- Python 3.10+
- A free [Groq API key](https://console.groq.com) (Llama 3.3 70B)
- A free [France Travail API](https://francetravail.io) credential (optional)

### 1. Clone & configure

```bash
git clone https://github.com/YOUR_USERNAME/aiusio.git
cd aiusio
```

### 2. Backend setup

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

Create your `.env` file:

```env
GROQ_API_KEY=gsk_...
FRANCE_TRAVAIL_CLIENT_ID=...
FRANCE_TRAVAIL_CLIENT_SECRET=...
DATABASE_URL=sqlite+aiosqlite:///./alternia.db
SECRET_KEY=your-secret-key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

Start the API:

```bash
uvicorn main:app --reload --port 8000
```

### 3. Frontend

```bash
# From the project root
python -m http.server 3000
```

Open [http://localhost:3000/aiusio.html](http://localhost:3000/aiusio.html)

API docs: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🤖 AI Stack

AIUSIO uses **Llama 3.3 70B** via [Groq](https://groq.com) for all AI tasks:

- **CV enrichment** — semantic extraction beyond regex parsing
- **ATS rewriting** — keyword-optimised CV adaptation per offer
- **Cover letter generation** — personalised French *lettre de motivation*
- **ATS scoring** — before/after compatibility score (0–100)

Groq's free tier supports **14,400 requests/day** — more than enough for real usage.
Swapping to another OpenAI-compatible provider (OpenAI, Mistral, Anthropic) requires changing 2 lines in `ai_adapter.py`.

---

## 🔌 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/cv/upload` | Upload and parse CV |
| `GET` | `/cv/{id}` | Retrieve parsed CV |
| `POST` | `/offers/match` | Scrape and score job offers |
| `POST` | `/applications/adapt` | AI-adapt CV + generate cover letters |
| `POST` | `/applications/approve` | Approve or reject applications |
| `POST` | `/applications/submit` | Auto-submit approved applications |
| `GET` | `/applications/` | List all applications |
| `GET` | `/contacts/find` | Find hiring manager for a company |

Full interactive docs at `/docs` (Swagger UI).

---

## 🛠 Tech Stack

**Backend**
- [FastAPI](https://fastapi.tiangolo.com) — async Python API framework
- [SQLModel](https://sqlmodel.tiangolo.com) — type-safe ORM (SQLite / PostgreSQL)
- [Groq](https://groq.com) + Llama 3.3 70B — AI inference
- [python-jobspy](https://github.com/Bunsly/JobSpy) — multi-platform job scraping
- [Playwright](https://playwright.dev/python/) — browser automation for form submission
- [pdfplumber](https://github.com/jsvine/pdfplumber) + [python-docx](https://python-docx.readthedocs.io) — CV parsing
- [httpx](https://www.python-httpx.org) — async HTTP client

**Frontend**
- Vanilla HTML/CSS/JS — zero build step, runs anywhere
- Cormorant Garamond + Jost — typography
- Single-file architecture

---

## 🗺 Roadmap

- [x] CV upload & AI parsing
- [x] Multi-platform job scraping (LinkedIn, Indeed, Glassdoor)
- [x] ATS-optimised CV rewriting
- [x] French cover letter generation
- [x] Human review & approval flow
- [x] Playwright auto-submission
- [x] Contact finder (hiring manager / tech lead)
- [ ] JWT authentication
- [ ] React frontend
- [ ] Email notifications on company replies
- [ ] HelloWork + APEC + Welcome to the Jungle sources
- [ ] CV PDF export after adaptation
- [ ] Chrome extension

---

## 🤝 Contributing

Contributions are welcome. Please open an issue first to discuss what you'd like to change.

```bash
git checkout -b feature/your-feature
git commit -m "feat: your feature description"
git push origin feature/your-feature
```

---

## 📄 License

MIT — see [LICENSE](LICENSE) for details.

---

<div align="center">

Built with ❤️ for French students navigating the alternance system.

**If this project helped you, consider giving it a ⭐**

</div>
