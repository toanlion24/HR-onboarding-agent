"""Explicit document-evidence links, kept distinct from business assertions."""
import json
from .graph_schema import entity


def add_missing_passages(payload):
    from .neo4j_store import entity_properties,fact_identity
    supported={f['chunk_id'] for f in payload['facts']}
    nodes={n['entity_id']:n for n in payload['entities']}
    added=0
    for c in payload['chunks']:
        if c['chunk_id'] in supported:continue
        if not '\n'.join(line for line in c['content'].splitlines() if not line.lstrip().startswith('#')).strip():
            continue
        a=entity(c['title'][:250],'Information');b=entity('Document passage '+str(c['chunk_index']),'Value',c['chunk_id'])
        for n in (a,b):nodes.setdefault(n['id'],entity_properties(n,{}))
        f={k:c.get(k,'') for k in ('document_id','chunk_id','chunk_index','citation','department','version','status','language','country','organization','policy_type','legal_review_status','updated_at')}
        f.update(source_node=a['name'],source_entity_id=a['id'],target_node=b['name'],target_entity_id=b['id'],
                 source_doc=c['source'],relation='INCLUDES',evidence=c['content'],qualifiers='{}',
                 evidence_kind='document_passage',review_status='source_text')
        f['fact_id']=fact_identity(f);payload['facts'].append(f);added+=1
    payload['entities']=list(nodes.values())
    return added
