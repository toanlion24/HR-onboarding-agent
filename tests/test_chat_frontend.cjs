const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../app/static/app.js'), 'utf8');

function browser(storage) {
  const nodes = new Map();
  const requests = [];
  function element() {
    return { children: [], style: {}, listeners: {}, value: '',
      appendChild(child) { this.children.push(child); },
      replaceChildren() { this.children = []; },
      addEventListener(event, fn) { this.listeners[event] = fn; }, focus() {} };
  }
  const context = vm.createContext({
    document: { getElementById(id) { if (!nodes.has(id)) nodes.set(id, element()); return nodes.get(id); },
      createElement: element },
    sessionStorage: { getItem(key) { return storage.get(key) ?? null; },
      setItem(key, value) { storage.set(key, value); }, removeItem(key) { storage.delete(key); } },
    fetch: async (url, options = {}) => {
      if (url === '/api/health') return { ok: true, json: async () => ({ status: 'healthy' }) };
      if (url === '/api/stats') return { ok: true, json: async () => ({ indexed_chunks: 10 }) };
      requests.push(JSON.parse(options.body));
      return { ok: true, json: async () => ({ answer: 'A conversational reply', sources: [],
        retrieval: { strategy: 'conversation', used_context: false,
          answer_trace: { model_answer_before_checks: 'UNVERIFIED_OUTPUT_NOT_FOR_STORAGE' } } }) };
    },
  });
  vm.runInContext(source, context);
  return { context, nodes, requests };
}

test('history and transcript survive reload and are sent on the next request', async () => {
  const storage = new Map();
  const first = browser(storage);
  await vm.runInContext('sendMessage("hello")', first.context);
  assert.equal(first.requests[0].history.length, 0);
  const second = browser(storage);
  assert.equal(second.nodes.get('messages').children.length, 3);
  await vm.runInContext('sendMessage("thanks")', second.context);
  assert.equal(second.requests[0].history.length, 2);
  assert.equal(second.requests[0].history[0].content, 'hello');
  assert.ok(!storage.get('hr-assistant-chat-v1').includes('UNVERIFIED_OUTPUT_NOT_FOR_STORAGE'));
});

test('new conversation clears model history and resets visible messages', async () => {
  const page = browser(new Map());
  await vm.runInContext('sendMessage("hello")', page.context);
  page.nodes.get('newChatBtn').listeners.click();
  assert.equal(page.nodes.get('messages').children.length, 1);
  await vm.runInContext('sendMessage("new question")', page.context);
  assert.equal(page.requests[1].history.length, 0);
});

test('changing retrieval mode clears history and sends the selected mode', async () => {
  const storage = new Map();
  const page = browser(storage);
  await vm.runInContext('sendMessage("first question")', page.context);
  const select = page.nodes.get('answerMode');
  select.value = 'rag';
  select.listeners.change();
  await vm.runInContext('sendMessage("same question with RAG")', page.context);
  assert.equal(page.requests[1].mode, 'rag');
  assert.equal(page.requests[1].history.length, 0);
  assert.equal(JSON.parse(storage.get('hr-assistant-chat-v1')).mode, 'rag');
  const reloaded = browser(storage);
  assert.equal(reloaded.nodes.get('answerMode').value, 'rag');
});
