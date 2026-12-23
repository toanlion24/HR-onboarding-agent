import re, json

raw = '''```json
{
  "action": "search",
  ="query": "first day onboarding checklist",
  "reply": ""
}
```'''

raw = re.sub(r'^```(?:json)?\s*|\s*```$', '', raw.strip())
match = re.search(r'\{.*\}', raw, re.DOTALL)
cleaned = match.group(0) if match else raw
cleaned = re.sub(r'([,{\s])\s*=\s*"', r'\1"', cleaned)
val = json.loads(cleaned)
print("Parsed successfully:", val)
