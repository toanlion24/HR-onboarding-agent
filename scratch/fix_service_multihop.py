with open('app/rag/service.py', 'r', encoding='utf-8') as f:
    text = f.read()

is_crlf = '\r\n' in text
lines = text.splitlines()

new_lines = []
skip_until_def = False
for line in lines:
    if line.strip().startswith('def _answer_multihop('):
        new_lines.append(line)
        new_lines.append('        start_time = datetime.now()')
        new_lines.append('        history = bounded_history(history)')
        new_lines.append('        intent = navigation_intent(question)')
        new_lines.append('        if social_intent(question) or intent == "capabilities":')
        new_lines.append('            response, metrics = complete(self.client,')
        new_lines.append('                fallback_client=getattr(self, "fallback_client", None),')
        new_lines.append('                fallback_model=settings.llm_fallback_model, model=settings.llm_model,')
        new_lines.append('                messages=[{"role":"system","content":CONVERSATION_PROMPT}, *history,')
        new_lines.append('                          {"role":"user","content":question}],')
        new_lines.append('                **generation_options(settings.llm_base_url, settings.llm_model, .5, settings.llm_reasoning_effort))')
        new_lines.append('            return {"answer":response.choices[0].message.content or "", "sources":[],')
        new_lines.append('                    "retrieval":{"strategy":"conversation","intent":intent or "small_talk",')
        new_lines.append('                        "used_context":False,"graph_facts":[],"best_score":0,"answer_mode":"conversational",')
        new_lines.append('                        "execution_ms":round((datetime.now()-start_time).total_seconds()*1000,2), **metrics}}')
        new_lines.append('        search_question = contextual_query(question, history)')
        new_lines.append('        if intent:')
        new_lines.append('            return self._navigation_response(intent, start_time)')
        new_lines.append('        guidance = query_guidance(question)')
        new_lines.append('        if guidance and guidance[0] == "clarification" and search_question != question:')
        new_lines.append('            guidance = query_guidance(search_question)')
        new_lines.append('        if guidance:')
        new_lines.append('            kind, text = guidance')
        new_lines.append('            return {"answer":text,"sources":[],"retrieval":{"strategy":"graph","intent":kind,')
        new_lines.append('                "used_context":False,"best_score":0,"graph_facts":[],')
        new_lines.append('                "execution_ms":round((datetime.now()-start_time).total_seconds()*1000,2)}}')
        new_lines.append('        resolution_trace = None')
        new_lines.append('        if needs_resolution(question, history):')
        new_lines.append('            plan_turn, resolution_trace = self._resolve_turn(question, history)')
        new_lines.append('            if plan_turn and plan_turn.get("action") != "search":')
        new_lines.append('                return self._resolution_response(plan_turn, resolution_trace, start_time)')
        new_lines.append('            if plan_turn:')
        new_lines.append('                search_question = question + "\\nSearch concepts: " + plan_turn.get("query", "")')
        new_lines.append('        try:')
        new_lines.append('            init_state = Neo4jStore.state()')
        new_lines.append('            if not init_state or not isinstance(init_state, dict) or not init_state.get("generation"):')
        new_lines.append('                raise RuntimeError("Graph state is unavailable or missing generation")')
        new_lines.append('        except Exception as exc:')
        new_lines.append('            return {')
        new_lines.append('                "answer": "Hệ thống tri thức hiện tại chưa sẵn sàng hoặc đang bảo trì. Vui lòng thử lại sau hoặc liên hệ HR.",')
        new_lines.append('                "sources": [],')
        new_lines.append('                "retrieval": {')
        new_lines.append('                    "strategy": "graph",')
        new_lines.append('                    "intent": "service_unavailable",')
        new_lines.append('                    "error": f"GraphState unavailable: {exc}",')
        new_lines.append('                    "used_context": False,')
        new_lines.append('                    "best_score": 0.0,')
        new_lines.append('                    "graph_facts": [],')
        new_lines.append('                    "multihop_trace": {')
        new_lines.append('                        "generation": None,')
        new_lines.append('                        "revision": None,')
        new_lines.append('                        "search_calls": 0,')
        new_lines.append('                        "stop_reason": "state_unavailable",')
        new_lines.append('                    }')
        new_lines.append('                }')
        new_lines.append('            }')
        new_lines.append('        return self._unified_graph_answer(question, history, search_question, start_time, resolution_trace)')
        skip_until_def = True
        continue
    if skip_until_def:
        if line.strip().startswith('def list_nodes(') or line.strip().startswith('def _legacy_multihop_unused('):
            skip_until_def = False
            new_lines.append(line)
        continue
    new_lines.append(line)

sep = '\r\n' if is_crlf else '\n'
updated_text = sep.join(new_lines) + sep

with open('app/rag/service.py', 'w', encoding='utf-8') as f:
    f.write(updated_text)

print('SUCCESS')
