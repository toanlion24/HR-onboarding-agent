import json
import urllib.request
import time

BASE = 'http://127.0.0.1:8060'

def chat(message, history=None):
    payload = {'message': message}
    if history:
        payload['history'] = history
    req = urllib.request.Request(
        BASE + '/api/chat',
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)

turns = [
    "Sau khi vào làm tôi cần chuẩn bị những gì?",
    "Không hiểu ý tôi à?",
    "Ý tôi là ngày đầu tiên ấy"
]

history = []
results = []

for i, msg in enumerate(turns, 1):
    print(f"\n--- Turn {i}: {msg.encode('ascii', 'backslashreplace').decode()} ---")
    res = chat(msg, history)
    answer = res.get('answer', '')
    sources = res.get('sources', [])
    retrieval = res.get('retrieval', {})
    strategy = retrieval.get('strategy')
    intent = retrieval.get('intent')
    mode = retrieval.get('answer_mode')
    res_trace = retrieval.get('dialogue_resolution')

    print(f"Strategy: {strategy} | Intent: {intent} | Mode: {mode} | Sources: {len(sources)}")
    print(f"Dialogue resolution: {res_trace.get('status') if isinstance(res_trace, dict) else res_trace}")
    print(f"Answer:\n{answer.encode('ascii', 'backslashreplace').decode()}")

    results.append({
        'turn': i,
        'message': msg,
        'response': res
    })

    # Update history matching app.js
    history.append({'role': 'user', 'content': msg})
    history.append({'role': 'assistant', 'content': answer})
    history = history[-8:]
    time.sleep(2)

with open('scratch/live_dialogue_results.json', 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("\nSaved full transcript to scratch/live_dialogue_results.json")
