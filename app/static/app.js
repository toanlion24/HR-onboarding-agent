const state = {
  busy: false,
  history: [],
  messages: [],
  restoring: false,
};
const CHAT_STORAGE_KEY = "hr-assistant-chat-v1";

const el = {
  messages: document.getElementById("messages"),
  form: document.getElementById("chatForm"),
  input: document.getElementById("messageInput"),
  status: document.getElementById("status"),
  docCount: document.getElementById("docCount"),
  chunkCount: document.getElementById("chunkCount"),
  nodeCount: document.getElementById("nodeCount"),
  edgeCount: document.getElementById("edgeCount"),
  retrievalMode: document.getElementById("retrievalMode"),
  graphStore: document.getElementById("graphStore"),
  modelName: document.getElementById("modelName"),
  ingestBtn: document.getElementById("ingestBtn"),
  uploadBtn: document.getElementById("uploadBtn"),
  fileInput: document.getElementById("fileInput"),
  newChatBtn: document.getElementById("newChatBtn"),
  answerMode: document.getElementById("answerMode"),
};

function saveChat() {
  try {
    sessionStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify({ history: state.history, messages: state.messages,
      mode: el.answerMode?.value || "graphrag" }));
  } catch (_) {
    // Storage may be disabled. In-memory conversation still works.
  }
}

function restoreChat() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(CHAT_STORAGE_KEY) || "null");
    if (!saved || !Array.isArray(saved.messages) || !Array.isArray(saved.history)) return false;
    if (el.answerMode && ["rag", "graphrag"].includes(saved.mode)) el.answerMode.value = saved.mode;
    state.history = saved.history.filter(t => ["user", "assistant"].includes(t.role) && typeof t.content === "string" && t.content.length)
      .slice(-8).map(t => ({ role: t.role, content: Array.from(t.content).slice(0, 2000).join("") }));
    state.restoring = true;
    state.messages = saved.messages.filter(t => ["user", "assistant"].includes(t.role) && typeof t.text === "string").slice(-40);
    for (const m of state.messages) addMessage(m.role, m.text, m.sources || [], m.retrieval);
    return state.messages.length > 0;
  } catch (_) {
    state.history = [];
    state.messages = [];
    return false;
  } finally {
    state.restoring = false;
  }
}

function addMessage(role, text, sources = [], retrieval = null) {
  const wrapper = document.createElement("div");
  wrapper.className = `message ${role}`;

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  wrapper.appendChild(bubble);

  if (retrieval && ["graph", "rag"].includes(retrieval.strategy)) {
    const badge = document.createElement("div");
    badge.className = "sources";
    badge.style.fontWeight = "bold";
    badge.style.color = "#2563eb";
    const msStr = retrieval.execution_ms ? ` (${retrieval.execution_ms} ms)` : "";
    badge.textContent = `[Strategy: ${retrieval.strategy.toUpperCase()}${msStr}]`;
    wrapper.appendChild(badge);
  }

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
  if (!state.restoring) {
    // Persist visible sources only, never raw model output or debug traces.
    state.messages.push({ role, text, sources: sources.map(s => ({
      title: s.title, source: s.source, citation: s.citation, version: s.version, score: s.score,
    })), retrieval: retrieval ? {
      strategy: retrieval.strategy, used_context: retrieval.used_context, execution_ms: retrieval.execution_ms,
    } : null });
    state.messages = state.messages.slice(-40);
    saveChat();
  }
}

async function refreshStats() {
  try {
    if (el.answerMode?.value === "rag") {
      const health = await readJSON(await fetch("/api/rag/health"));
      el.status.textContent = health.status;
      el.status.className = "status ok";
      el.docCount.textContent = health.document_files;
      el.chunkCount.textContent = health.indexed_chunks;
      if (el.nodeCount) el.nodeCount.textContent = "—";
      if (el.edgeCount) el.edgeCount.textContent = "—";
      el.retrievalMode.textContent = "RAG thuần";
      el.graphStore.textContent = "—";
      el.modelName.textContent = health.llm_model;
      return;
    }
    const health = await readJSON(await fetch("/api/health"));
    el.status.textContent = health.status;
    el.status.className = health.status === "healthy" ? "status ok" : "status warn";

    const stats = await readJSON(await fetch("/api/stats"));
    el.docCount.textContent = stats.document_files;
    el.chunkCount.textContent = stats.approved_chunks ?? stats.indexed_chunks;
    if (el.nodeCount) el.nodeCount.textContent = stats.graph_nodes ?? 0;
    if (el.edgeCount) el.edgeCount.textContent = stats.graph_edges ?? 0;
    el.retrievalMode.textContent = stats.retrieval_strategy || "graph";
    el.graphStore.textContent = stats.graph_store || "neo4j";
    el.modelName.textContent = stats.llm_model;

    if (stats.indexed_chunks === 0) {
      el.status.textContent = "Needs index";
      el.status.className = "status warn";
    } else if (stats.graph_requires_reindex) {
      el.status.textContent = "Graph needs re-index";
      el.status.className = "status warn";
    }
  } catch (error) {
    el.status.textContent = "Offline";
    el.status.className = "status warn";
  }
}

async function readJSON(response) {
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || "Yêu cầu thất bại.");
  return result;
}

async function waitJob(job, button) {
  const deadline = Date.now() + 30 * 60 * 1000;
  while (Date.now() < deadline) {
    const value = await readJSON(await fetch(`/api/jobs/${job.id}`));
    if (value.status === "succeeded" || value.status === "awaiting_approval") return value;
    if (["failed", "interrupted"].includes(value.status)) throw new Error(value.detail || "Xử lý thất bại.");
    if (button && value.progress) button.textContent = `${value.progress.completed}/${value.progress.total}`;
    await new Promise(resolve => setTimeout(resolve, 800));
  }
  throw new Error("Công việc vẫn có thể đang chạy. Kiểm tra trạng thái trước khi gửi lại.");
}

function reviewUpload(job) {
  addMessage("assistant", `${job.result.filename}: ${job.result.chunks} đoạn, đang chờ duyệt. Tài liệu hiện tại chưa bị thay đổi.`);
  const box = document.createElement("div");
  box.className = "message assistant";
  const download = document.createElement("a");
  download.href = `/api/jobs/${job.id}/source`; download.textContent = "Tải toàn bộ tài liệu để kiểm tra";
  box.appendChild(download);
  const preview = document.createElement("pre");
  preview.textContent = job.result.preview; preview.style.whiteSpace = "pre-wrap";
  const details = document.createElement("details");
  const summary = document.createElement("summary"); summary.textContent = "Xem trước (tối đa 5.000 ký tự)";
  details.append(summary, preview); box.appendChild(details);
  const reviewer = document.createElement("input"); reviewer.placeholder = "Tên người duyệt (bắt buộc)";
  const organization = document.createElement("input"); organization.placeholder = "Doanh nghiệp áp dụng";
  const country = document.createElement("input"); country.placeholder = "Mã quốc gia, ví dụ GB hoặc VN"; country.maxLength = 2;
  const approve = document.createElement("button"); approve.textContent = "Duyệt và cập nhật tài liệu";
  approve.onclick = async () => {
    if (reviewer.value.trim().length < 3) { reviewer.focus(); return; }
    approve.disabled = true;
    try {
      const queued = await readJSON(await fetch(`/api/jobs/${job.id}/approve`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({approved_by: reviewer.value.trim(), organization: organization.value.trim(), country: country.value.trim().toUpperCase()})
      }));
      await waitJob(queued, approve);
      approve.textContent = "Đã duyệt";
      addMessage("assistant", "Đã cập nhật tài liệu và graph.");
      await refreshStats();
    } catch (error) { addMessage("assistant", error.message); approve.disabled = false; }
  };
  box.append(reviewer, organization, country, approve); el.messages.appendChild(box);
}

async function ingest() {
  el.ingestBtn.disabled = true;
  el.ingestBtn.textContent = "Indexing...";
  try {
    const response = await fetch(el.answerMode?.value === "rag" ? "/api/rag/reindex" : "/api/ingest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reset: true }),
    });
    if (!response.ok) throw new Error(await response.text());
    const queued = await response.json();
    const result = (await waitJob(queued, el.ingestBtn)).result;
    const relationsMsg = result.graph_relations ? ` & ${result.graph_relations} quan hệ Graph` : "";
    addMessage("assistant", `Đã index ${result.documents} tài liệu thành ${result.chunks} đoạn bằng chứng${relationsMsg}.`);
    for (const warning of result.warnings || []) addMessage("assistant", warning);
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
    const queued = await response.json();
    const result = await waitJob(queued, el.uploadBtn);
    reviewUpload(result);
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
  if (el.answerMode) el.answerMode.disabled = true;

  addMessage("user", message);

  try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, history: state.history, mode: el.answerMode?.value || "graphrag" }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Không kết nối được dịch vụ trả lời.");
      addMessage("assistant", result.answer, result.sources || [], result.retrieval);
      state.history.push({ role: "user", content: Array.from(message).slice(0, 2000).join("") });
      state.history.push({ role: "assistant", content: Array.from(result.answer).slice(0, 2000).join("") });
      state.history = state.history.slice(-8);
      saveChat();
  } catch (error) {
    addMessage("assistant", `Mình chưa trả lời được vì lỗi: ${error.message}`);
  } finally {
    state.busy = false;
    el.input.disabled = false;
    if (el.answerMode) el.answerMode.disabled = false;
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

function showWelcome() {
  addMessage("assistant", "Chào bạn! Mình là trợ lý HR. Bạn muốn tìm hiểu chính sách nào hay đang cần hỗ trợ việc gì?");
}

el.newChatBtn.addEventListener("click", () => {
  if (state.busy) return;
  state.history = [];
  state.messages = [];
  el.messages.replaceChildren();
  try { sessionStorage.removeItem(CHAT_STORAGE_KEY); } catch (_) {}
  showWelcome();
  el.input.focus();
});

if (!restoreChat()) showWelcome();

if (el.answerMode) el.answerMode.addEventListener("change", () => {
  // A different retriever starts a fresh history, including after reload.
  state.history = [];
  state.messages = [];
  el.messages.replaceChildren();
  showWelcome();
  refreshStats();
});

refreshStats();
