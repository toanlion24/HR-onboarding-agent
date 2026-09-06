const state = {
  busy: false,
};

const el = {
  messages: document.getElementById("messages"),
  form: document.getElementById("chatForm"),
  input: document.getElementById("messageInput"),
  status: document.getElementById("status"),
  docCount: document.getElementById("docCount"),
  chunkCount: document.getElementById("chunkCount"),
  retrievalMode: document.getElementById("retrievalMode"),
  vectorStore: document.getElementById("vectorStore"),
  modelName: document.getElementById("modelName"),
  ingestBtn: document.getElementById("ingestBtn"),
  uploadBtn: document.getElementById("uploadBtn"),
  fileInput: document.getElementById("fileInput"),
};

function addMessage(role, text, sources = []) {
  const wrapper = document.createElement("div");
  wrapper.className = `message ${role}`;

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  wrapper.appendChild(bubble);

  if (sources.length) {
    const sourceBox = document.createElement("div");
    sourceBox.className = "sources";
    sourceBox.textContent = `Sources: ${sources
      .map((source, index) => {
        const citation = source.citation ? `, ${source.citation}` : "";
        const version = source.version ? `, v${source.version}` : "";
        const score =
          typeof source.score === "number" ? `, score ${source.score}` : "";
        return `[${index + 1}] ${source.title} (${source.source}${citation}${version}${score})`;
      })
      .join(", ")}`;
    wrapper.appendChild(sourceBox);
  }

  el.messages.appendChild(wrapper);
  el.messages.scrollTop = el.messages.scrollHeight;
}

async function refreshStats() {
  try {
    const health = await fetch("/api/health").then((res) => res.json());
    el.status.textContent = health.status;
    el.status.className = health.status === "healthy" ? "status ok" : "status warn";

    const stats = await fetch("/api/stats").then((res) => res.json());
    el.docCount.textContent = stats.document_files;
    el.chunkCount.textContent = stats.approved_chunks ?? stats.indexed_chunks;
    el.retrievalMode.textContent = stats.retrieval_strategy || "vector";
    el.vectorStore.textContent = stats.vector_store || "sqlite";
    el.modelName.textContent = stats.llm_model;

    if (stats.indexed_chunks === 0) {
      el.status.textContent = "Needs index";
      el.status.className = "status warn";
    }
  } catch (error) {
    el.status.textContent = "Offline";
    el.status.className = "status warn";
  }
}

async function ingest() {
  el.ingestBtn.disabled = true;
  el.ingestBtn.textContent = "Indexing...";
  try {
    const response = await fetch("/api/ingest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reset: true }),
    });
    if (!response.ok) throw new Error(await response.text());
    const result = await response.json();
    addMessage("assistant", `Đã index ${result.documents} tài liệu thành ${result.chunks} đoạn vector.`);
    await refreshStats();
  } catch (error) {
    addMessage("assistant", `Không index được tài liệu: ${error.message}`);
  } finally {
    el.ingestBtn.disabled = false;
    el.ingestBtn.textContent = "Re-index documents";
  }
}

async function upload() {
  const file = el.fileInput.files[0];
  if (!file) {
    addMessage("assistant", "Hãy chọn một file .md, .txt, .pdf, .csv, .xlsx hoặc .xls trước.");
    return;
  }
  const formData = new FormData();
  formData.append("file", file);
  el.uploadBtn.disabled = true;
  el.uploadBtn.textContent = "Uploading...";
  try {
    const response = await fetch("/api/upload", { method: "POST", body: formData });
    if (!response.ok) throw new Error(await response.text());
    const result = await response.json();
    addMessage("assistant", `Đã upload và index lại vector knowledge base. Tổng chunks: ${result.ingest.chunks}.`);
    el.fileInput.value = "";
    await refreshStats();
  } catch (error) {
    addMessage("assistant", `Upload lỗi: ${error.message}`);
  } finally {
    el.uploadBtn.disabled = false;
    el.uploadBtn.textContent = "Upload & index";
  }
}

async function sendMessage(message) {
  if (state.busy) return;
  state.busy = true;
  el.input.disabled = true;
  addMessage("user", message);
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    if (!response.ok) throw new Error(await response.text());
    const result = await response.json();
    addMessage("assistant", result.answer, result.sources || []);
  } catch (error) {
    addMessage("assistant", `Mình chưa trả lời được vì lỗi: ${error.message}`);
  } finally {
    state.busy = false;
    el.input.disabled = false;
    el.input.focus();
  }
}

el.form.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = el.input.value.trim();
  if (!message) return;
  el.input.value = "";
  sendMessage(message);
});

el.ingestBtn.addEventListener("click", ingest);
el.uploadBtn.addEventListener("click", upload);

addMessage(
  "assistant",
  "Chào bạn. Mình là HR Vector RAG Assistant. Hỏi thử: \"Nhân viên mới ngày đầu cần làm gì?\" hoặc \"Chính sách nghỉ phép thế nào?\""
);
refreshStats().then(async () => {
  if (el.chunkCount.textContent === "0") {
    await ingest();
  }
});
