# ⚡ VoltIQ — AI-Powered Virtual Energy Audit

> Hackday build — VoltIQ runs 3 parallel AI agents to deliver a full commercial energy audit in under 60 seconds.

---

## What it does

VoltIQ analyzes a commercial facility and returns:

- **ECM Screener** — identifies Energy Conservation Measures ranked by payback period
- **DOE/ASHRAE Benchmarker** — compares your facility's EUI against industry medians
- **Utility Analyst** — maps available rebate programs and demand charge savings

All 3 agents run in parallel via `asyncio.gather()` for fast results.

---

## Stack

- **Backend:** Python + Flask
- **AI:** Anthropic Claude (`claude-sonnet-4-6`) via TokenRouter
- **Charts:** Chart.js
- **Modes:** Demo (pre-filled Meridian Corporate Center, 52k sqft, Charlotte NC) + Real Facility

---

## Setup

### 1. Install dependencies
```bash
pip install flask anthropic python-dotenv
```

### 2. Configure environment
```bash
cp .env.example .env
```
Edit `.env` and add your TokenRouter key:
```
TOKENROUTER_API_KEY=your-key-here
TOKENROUTER_BASE_URL=https://api.tokenrouter.com
```

### 3. Run
```bash
python app.py
```
Open [http://localhost:5000](http://localhost:5000)

---

## File structure

```
project/
├── app.py                  # Flask app + 3 async AI agents
├── .env                    # Your keys (never committed)
├── .env.example            # Template — safe to commit
├── .gitignore
├── README.md
└── templates/
    └── index.html          # Full UI + Chart.js report
```

---

## Export to PDF

After generating a report, click **Export PDF** (bottom-right) or press `Ctrl+P` → Save as PDF.
