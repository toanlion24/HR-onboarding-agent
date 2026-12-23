import os, sys
os.environ['NEO4J_URI'] = 'bolt://127.0.0.1:7688'
sys.path.insert(0, '.')

from app.rag.service import HRKnowledgeBase
from app.rag.conversation import RESOLUTION_PROMPT, parse_resolution
from app.rag.llm_gateway import complete
from app.rag.llm_options import generation_options
from app.config import settings

kb = HRKnowledgeBase()
history = [
    {'role': 'user', 'content': 'Sau khi vào làm tôi cần chuẩn bị những gì?'},
    {'role': 'assistant', 'content': 'Theo handbook...'},
    {'role': 'user', 'content': 'Không hiểu ý tôi à?'},
    {'role': 'assistant', 'content': 'Theo handbook...'}
]
question = 'Ý tôi là ngày đầu tiên ấy'
resp, _ = complete(kb.client, model=settings.llm_model, messages=[{'role': 'system', 'content': RESOLUTION_PROMPT}, *history, {'role': 'user', 'content': question}], **generation_options(settings.llm_base_url, settings.llm_model, 0, settings.llm_reasoning_effort))
content = resp.choices[0].message.content
print("Content:", content.encode('ascii', 'backslashreplace').decode())
try:
    plan = parse_resolution(content, question, history)
    print("Plan:", str(plan).encode('ascii', 'backslashreplace').decode())
except Exception as e:
    print("Error:", type(e).__name__, str(e))
