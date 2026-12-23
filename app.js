const $ = (id) => document.getElementById(id);
let notes = [];
let activeNote = null;
let toastTimer = null;

function toast(message) {
  const element = $("toast");
  if (!element) return;
  element.textContent = message;
  element.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove("show"), 2600);
}

function setPage(page) {
  document.querySelectorAll(".page").forEach((section) => {
    section.classList.toggle("active", section.id === page);
  });
  document.querySelectorAll(".nav-item").forEach((button) => {
    button.classList.toggle("active", button.dataset.page === page);
  });
  const names = { dashboard: "Overview", chat: "AI Study Assistant", library: "Book Library", notes: "My Notes" };
  $("crumb").textContent = names[page] || "Overview";
  $("sidebar").classList.remove("open");
  if (page === "library") loadBooks();
  if (page === "notes") loadNotes();
  if (page === "dashboard") loadStats();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

document.querySelectorAll("[data-page]").forEach((button) => {
  button.addEventListener("click", () => setPage(button.dataset.page));
});
document.querySelectorAll("[data-go]").forEach((button) => {
  button.addEventListener("click", (event) => {
    event.preventDefault();
    setPage(button.dataset.go);
  });
});
$("mobile-menu").addEventListener("click", () => $("sidebar").classList.toggle("open"));

async function api(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Cannot reach the server. Make sure the Python backend is running.");
  }
  let data = {};
  try { data = await response.json(); } catch {}
  if (!response.ok) {
    const detail = data.detail || data.message || `Request failed (${response.status})`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

async function loadStats() {
  try {
    const stats = await api("/api/stats");
    $("book-count").textContent = stats.books ?? 0;
    $("note-count").textContent = stats.notes ?? 0;
    $("chat-count").textContent = stats.chats ?? 0;
  } catch (error) {
    console.warn("Stats unavailable:", error.message);
  }
}

function addMessage(text, who, sources = []) {
  const box = $("messages");
  box.querySelector(".welcome-message")?.remove();
  const row = document.createElement("div");
  row.className = `message ${who}`;
  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.textContent = who === "user" ? "S" : "✳";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  if (sources.length) {
    const sourceLine = document.createElement("div");
    sourceLine.className = "sources";
    sourceLine.textContent = `Sources: ${sources.join(", ")}`;
    bubble.appendChild(sourceLine);
  }
  row.append(avatar, bubble);
  box.appendChild(row);
  box.scrollTop = box.scrollHeight;
}

function resetChat() {
  $("messages").innerHTML = `<div class="welcome-message">
    <div class="welcome-bot">✳</div><div class="welcome-kicker">SHIKSHYAMATE</div>
    <h2>What are we learning today?</h2>
    <p>Ask about a lesson, homework problem, or any topic you're curious about.</p>
    <div class="suggestions">
      <button type="button">Explain photosynthesis simply</button>
      <button type="button">What is an algorithm?</button>
      <button type="button">Help me solve a maths problem</button>
    </div></div>`;
}
$("clear-chat").addEventListener("click", resetChat);

// Event delegation keeps suggestion buttons working after a new chat reset.
$("messages").addEventListener("click", (event) => {
  const suggestion = event.target.closest(".suggestions button");
  if (!suggestion) return;
  $("question").value = suggestion.textContent;
  $("question").focus();
});

$("question").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    $("chat-form").requestSubmit();
  }
});

$("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = $("question").value.trim();
  if (!question) return;
  const sendButton = $("chat-form").querySelector('button[type="submit"]');
  $("question").value = "";
  sendButton.disabled = true;
  addMessage(question, "user");

  const waiting = document.createElement("div");
  waiting.className = "message";
  waiting.id = "thinking";
  const waitingAvatar = document.createElement("div");
  waitingAvatar.className = "message-avatar";
  waitingAvatar.textContent = "✳";
  const waitingBubble = document.createElement("div");
  waitingBubble.className = "bubble";
  waitingBubble.textContent = "Thinking through your question…";
  waiting.append(waitingAvatar, waitingBubble);
  $("messages").appendChild(waiting);
  $("messages").scrollTop = $("messages").scrollHeight;

  try {
    const result = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        grade: $("grade").value,
        subject: $("subject").value
      })
    });
    waiting.remove();
    addMessage(result.answer || "I couldn't generate an answer. Please try again.", "bot", result.sources || []);
  } catch (error) {
    waiting.remove();
    addMessage(error.message, "bot");
  } finally {
    sendButton.disabled = false;
    $("question").focus();
    loadStats();
  }
});

$("pdf-file").addEventListener("change", () => {
  const file = $("pdf-file").files[0];
  $("file-name").textContent = file ? file.name : "Choose a PDF file";
});

$("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = $("pdf-file").files[0];
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    $("upload-status").textContent = "Please choose a PDF file.";
    return;
  }
  const submit = $("upload-form").querySelector('button[type="submit"]');
  const formData = new FormData();
  formData.append("file", file);
  formData.append("grade", $("book-grade").value);
  formData.append("subject", $("book-subject").value);
  submit.disabled = true;
  submit.textContent = "Uploading…";
  $("upload-status").textContent = "Uploading and extracting text from your PDF…";
  try {
    await api("/api/books", { method: "POST", body: formData });
    $("upload-status").textContent = "Your study material was added successfully.";
    $("upload-form").reset();
    $("file-name").textContent = "Choose a PDF file";
    await loadBooks();
    loadStats();
    toast("PDF added to your library");
  } catch (error) {
    $("upload-status").textContent = error.message;
  } finally {
    submit.disabled = false;
    submit.innerHTML = 'Upload material <span>↑</span>';
  }
});

async function loadBooks() {
  try {
    const books = await api("/api/books");
    $("library-subtitle").textContent = `${books.length} study material${books.length === 1 ? "" : "s"} in your library`;
    const grid = $("books-grid");
    grid.innerHTML = "";
    if (!books.length) {
      grid.innerHTML = '<div class="empty-state">Your bookshelf is ready for its first book. Upload a PDF above to get started.</div>';
      return;
    }
    books.forEach((book) => {
      const card = document.createElement("article");
      card.className = "book-card";
      const cover = document.createElement("div");
      cover.className = "book-cover";
      cover.textContent = "▤";
      const info = document.createElement("div");
      const title = document.createElement("h3");
      title.textContent = book.title || "Untitled PDF";
      const meta = document.createElement("p");
      meta.textContent = `${book.grade || "Grade not set"} · ${book.subject || "Other"}`;
      info.append(title, meta);
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "×";
      remove.title = "Remove book";
      remove.setAttribute("aria-label", `Remove ${book.title || "book"}`);
      remove.addEventListener("click", async () => {
        if (!window.confirm(`Remove "${book.title}" from your library?`)) return;
        try {
          await api(`/api/books/${book.id}`, { method: "DELETE" });
          await loadBooks();
          loadStats();
          toast("Book removed");
        } catch (error) { toast(error.message); }
      });
      card.append(cover, info, remove);
      grid.appendChild(card);
    });
  } catch (error) {
    $("books-grid").innerHTML = `<div class="empty-state">${escapeHTML(error.message)}</div>`;
  }
}

function escapeHTML(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}

async function loadNotes() {
  try {
    notes = await api("/api/notes");
    renderNotes();
    if (activeNote !== null) {
      const selected = notes.find((note) => note.id === activeNote);
      if (selected) fillNote(selected);
      else if (notes.length) fillNote(notes[0]);
      else newNote();
    } else if (notes.length) {
      fillNote(notes[0]);
    } else {
      newNote();
    }
    $("notes-count").textContent = `${notes.length} note${notes.length === 1 ? "" : "s"}`;
  } catch (error) {
    $("notes-list").innerHTML = `<div class="empty-state">${escapeHTML(error.message)}</div>`;
  }
}

function renderNotes() {
  const query = $("note-search").value.trim().toLowerCase();
  const list = $("notes-list");
  list.innerHTML = "";
  const filtered = notes.filter((note) =>
    `${note.title || ""} ${note.content || ""} ${note.subject || ""}`.toLowerCase().includes(query)
  );
  if (!filtered.length) {
    list.innerHTML = '<div class="empty-state">No matching notes yet.</div>';
    return;
  }
  filtered.forEach((note) => {
    const item = document.createElement("div");
    item.className = `note-list-item${note.id === activeNote ? " selected" : ""}`;
    const title = document.createElement("b");
    title.textContent = note.title || "Untitled note";
    const meta = document.createElement("small");
    meta.textContent = note.subject || "General";
    item.append(title, meta);
    item.addEventListener("click", () => fillNote(note));
    list.appendChild(item);
  });
}

function fillNote(note) {
  activeNote = note.id;
  $("note-title").value = note.title || "";
  $("note-content").value = note.content || "";
  $("note-subject").value = note.subject || "General";
  $("editor-label").textContent = "EDIT NOTE";
  $("delete-note").hidden = false;
  $("save-status").textContent = "Saved note";
  renderNotes();
}

function newNote() {
  activeNote = null;
  $("note-title").value = "";
  $("note-content").value = "";
  $("note-subject").value = "General";
  $("editor-label").textContent = "NEW NOTE";
  $("delete-note").hidden = true;
  $("save-status").textContent = "Create a new note";
  renderNotes();
}
$("new-note").addEventListener("click", newNote);
$("note-search").addEventListener("input", renderNotes);

$("save-note").addEventListener("click", async () => {
  const payload = {
    title: $("note-title").value.trim() || "Untitled note",
    content: $("note-content").value,
    subject: $("note-subject").value
  };
  const saveButton = $("save-note");
  saveButton.disabled = true;
  try {
    if (activeNote !== null) {
      await api(`/api/notes/${activeNote}`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
      });
    } else {
      const result = await api("/api/notes", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
      });
      activeNote = result.id;
    }
    await loadNotes();
    await loadStats();
    $("save-status").textContent = "Saved just now";
    toast("Note saved");
  } catch (error) {
    toast(error.message);
    $("save-status").textContent = "Could not save — please try again";
  } finally {
    saveButton.disabled = false;
  }
});

$("delete-note").addEventListener("click", async () => {
  if (activeNote === null) return;
  if (!window.confirm("Delete this note? This cannot be undone.")) return;
  try {
    await api(`/api/notes/${activeNote}`, { method: "DELETE" });
    activeNote = null;
    await loadNotes();
    await loadStats();
    toast("Note deleted");
  } catch (error) { toast(error.message); }
});

loadStats();
