"""EduSphere AI - FastAPI backend."""
from __future__ import annotations

import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pymupdf  # PyMuPDF
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "edusphere.db"
STATIC_DIR = BASE_DIR / "static"
MAX_PDF_BYTES = 20 * 1024 * 1024

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
load_dotenv(BASE_DIR / ".env", override=False)

app = FastAPI(title="EduSphere AI", version="1.1.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Open and always close a SQLite connection; commit successful writes."""
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    with get_db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            title TEXT NOT NULL,
            grade TEXT NOT NULL,
            subject TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            subject TEXT NOT NULL DEFAULT 'General',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """)


init_db()


@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "database": DB_PATH.exists(),
        "ai_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
    }


def extract_pdf_text(pdf_bytes: bytes) -> str:
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            return "\n".join(page.get_text("text") for page in document).strip()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="This PDF could not be opened. Please try another PDF.") from exc


@app.post("/api/books")
async def upload_book(
    file: UploadFile = File(...),
    grade: str = Form(...),
    subject: str = Form(...),
) -> dict:
    original_name = Path(file.filename or "study-material.pdf").name
    if not original_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please select a PDF file.")
    if not grade.strip() or not subject.strip():
        raise HTTPException(status_code=400, detail="Please choose both a grade and a subject.")

    pdf_bytes = await file.read(MAX_PDF_BYTES + 1)
    await file.close()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="The selected file is empty.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF is too large. The maximum file size is 20 MB.")
    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="The selected file does not appear to be a valid PDF.")

    text = extract_pdf_text(pdf_bytes)
    if not text:
        raise HTTPException(status_code=400, detail="No selectable text was found. Scanned/image-only PDFs are not supported yet.")

    stored_name = f"{uuid.uuid4().hex}.pdf"
    stored_path = UPLOAD_DIR / stored_name
    stored_path.write_bytes(pdf_bytes)
    title = Path(original_name).stem[:200]
    try:
        with get_db() as con:
            cursor = con.execute(
                "INSERT INTO books(filename,title,grade,subject,content) VALUES(?,?,?,?,?)",
                (stored_name, title, grade.strip(), subject.strip(), text),
            )
            book_id = cursor.lastrowid
    except Exception:
        stored_path.unlink(missing_ok=True)
        raise
    return {"id": book_id, "title": title, "grade": grade.strip(), "subject": subject.strip()}


@app.get("/api/books")
def list_books() -> list[dict]:
    with get_db() as con:
        rows = con.execute(
            "SELECT id,title,grade,subject,created_at FROM books ORDER BY id DESC"
        ).fetchall()
    return [dict(row) for row in rows]


@app.delete("/api/books/{book_id}")
def delete_book(book_id: int) -> dict:
    with get_db() as con:
        row = con.execute("SELECT filename FROM books WHERE id=?", (book_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Book not found.")
        con.execute("DELETE FROM books WHERE id=?", (book_id,))
    (UPLOAD_DIR / row["filename"]).unlink(missing_ok=True)
    return {"ok": True}


class NoteIn(BaseModel):
    title: str = Field(default="Untitled note", max_length=100)
    content: str = Field(default="", max_length=200_000)
    subject: str = Field(default="General", max_length=80)


@app.get("/api/notes")
def list_notes() -> list[dict]:
    with get_db() as con:
        rows = con.execute(
            "SELECT id,title,content,subject,updated_at FROM notes ORDER BY updated_at DESC,id DESC"
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/notes")
def create_note(note: NoteIn) -> dict:
    with get_db() as con:
        cursor = con.execute(
            "INSERT INTO notes(title,content,subject) VALUES(?,?,?)",
            (note.title.strip() or "Untitled note", note.content, note.subject.strip() or "General"),
        )
        note_id = cursor.lastrowid
    return {"id": note_id, "ok": True}


@app.put("/api/notes/{note_id}")
def update_note(note_id: int, note: NoteIn) -> dict:
    with get_db() as con:
        cursor = con.execute(
            "UPDATE notes SET title=?,content=?,subject=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (note.title.strip() or "Untitled note", note.content, note.subject.strip() or "General", note_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="This note no longer exists. Refresh your notes and try again.")
    return {"ok": True}


@app.delete("/api/notes/{note_id}")
def delete_note(note_id: int) -> dict:
    with get_db() as con:
        cursor = con.execute("DELETE FROM notes WHERE id=?", (note_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Note not found.")
    return {"ok": True}


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    grade: str = Field(default="Any grade", max_length=40)
    subject: str = Field(default="All subjects", max_length=80)


def split_chunks(text: str, size: int = 1200, overlap: int = 180) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    parts: list[str] = []
    start = 0
    while start < len(clean):
        parts.append(clean[start : start + size])
        start += size - overlap
    return parts


def find_relevant_passages(question: str, grade: str, subject: str, limit: int = 5) -> list[tuple[int, str, str, str, str]]:
    terms = {word.lower() for word in re.findall(r"[A-Za-z0-9']+", question) if len(word) > 2}
    if not terms:
        return []
    with get_db() as con:
        books = con.execute("SELECT title,grade,subject,content FROM books").fetchall()
    scored: list[tuple[int, str, str, str, str]] = []
    for book in books:
        if grade != "Any grade" and book["grade"].casefold() != grade.casefold():
            continue
        if subject != "All subjects" and book["subject"].casefold() != subject.casefold():
            continue
        for part in split_chunks(book["content"]):
            words = {word.lower() for word in re.findall(r"[A-Za-z0-9']+", part)}
            score = len(terms & words)
            if score:
                scored.append((score, book["title"], book["grade"], book["subject"], part))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[:limit]


@app.post("/api/chat")
def chat(payload: AskIn) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "put_your_gemini_api_key_here":
        raise HTTPException(
            status_code=503,
            detail="AI is not configured. Add your Gemini API key to the .env file in the edusphere_ai folder, save it, and restart the server.",
        )

    passages = find_relevant_passages(payload.question, payload.grade, payload.subject)
    textbook_context = "\\n\\n".join(
        f"[Textbook: {title} | {grade} | {subject}]\\n{passage}"
        for _, title, grade, subject, passage in passages
    ) or "No matching textbook passages were found."

    system_prompt = (
        "You are EduSphere AI, a patient educational tutor. Explain at the student's selected grade level. "
        "Use textbook extracts when relevant and never claim a source says something it does not. "
        "If extracts do not answer the question, say that and clearly label any general-knowledge explanation. "
        "For mathematics, show steps and check the result. Be clear, encouraging, and age-appropriate."
    )
    user_prompt = (
        f"Student grade: {payload.grade}\\nSubject: {payload.subject}\\n\\n"
        f"Textbook extracts:\\n{textbook_context}\\n\\nQuestion: {payload.question}"
    )

    try:
        try:
            from google import genai
            from google.genai import types
            from google.genai.errors import APIError
        except ImportError as exc:
            raise HTTPException(
                status_code=503,
                detail="The Google GenAI Python package is missing. Run: pip install -r requirements.txt",
            ) from exc

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.4,
            ),
        )
        answer = (response.text or "").strip()
        if not answer:
            raise HTTPException(status_code=502, detail="The AI returned an empty answer. Please try again.")

    except HTTPException:
        raise
    except APIError as exc:
        if getattr(exc, "code", None) == 429:
            raise HTTPException(
                status_code=429,
                detail="The Gemini service is temporarily rate-limited or your API account has no available quota.",
            ) from exc
        if getattr(exc, "code", None) in (400, 401, 403):
            raise HTTPException(
                status_code=503,
                detail="The Gemini API key was rejected or is not authorized. Check the key in your .env file.",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail="The Gemini API returned an error. Please try again.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to Gemini. Check your internet connection and try again.",
        ) from exc

    with get_db() as con:
        con.execute("INSERT INTO chats(question,answer) VALUES(?,?)", (payload.question, answer))
    sources = list(dict.fromkeys(item[1] for item in passages))
    return {"answer": answer, "sources": sources}


@app.get("/api/stats")
def stats() -> dict:
    with get_db() as con:
        books = con.execute("SELECT COUNT(*) AS n FROM books").fetchone()["n"]
        notes = con.execute("SELECT COUNT(*) AS n FROM notes").fetchone()["n"]
        chats = con.execute("SELECT COUNT(*) AS n FROM chats").fetchone()["n"]
    return {"books": books, "notes": notes, "chats": chats}
