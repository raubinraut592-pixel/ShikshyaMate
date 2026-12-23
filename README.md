# EduSphere AI — fixed full project

This package includes the refreshed frontend and a matching FastAPI backend. Notes and uploaded PDF metadata are stored in SQLite. PDFs are saved in `data/uploads/`. AI chat uses the Google Gemini API.

## 1. Install (Windows PowerShell)

```powershell
cd edusphere_ai_fixed
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` and replace `put_your_gemini_api_key_here` with your own Google Gemini API key. Keep this file private; never paste the key into `app.js` or `index.html`.

## 2. Run

```powershell
python -m uvicorn main:app --reload
```

Open **http://127.0.0.1:8000** in your browser. Do not open `static/index.html` directly as a file; the page must be served by FastAPI.

## 3. Linux / macOS

```bash
cd edusphere_ai_fixed
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
# Edit .env and add your Gemini API key
python -m uvicorn main:app --reload
```

## 4. Check the backend

Visit **http://127.0.0.1:8000/api/health**. It should return `"status":"ok"`. `"ai_configured"` is `true` only after the API key is loaded. Notes and PDF uploads work without a Gemini key; AI chat requires one.

## Troubleshooting

- If the browser says it cannot reach the server, start the backend in the project folder and keep the terminal window running.
- If AI chat says it is not configured, make sure `.env` is in the same folder as `main.py`, the key is on the `GEMINI_API_KEY=` line, and restart Uvicorn.
- If AI chat reports an invalid key or quota/rate limit, check your Gemini API key and API account billing/usage. A ChatGPT subscription is separate from API billing.
- Only text-based PDFs are supported. Scanned/image-only PDFs need OCR and will show a clear message.
- PDF upload limit: 20 MB.

## Project layout

```text
edusphere_ai_fixed/
├── main.py
├── requirements.txt
├── .env.example
├── README.md
├── data/
│   └── uploads/
└── static/
    ├── index.html
    ├── style.css
    └── app.js
```
