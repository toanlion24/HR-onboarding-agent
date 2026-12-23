import copy
import json
import unittest

from app.rag.neo4j_store import validate_payload
from scripts.restore_english_corpus import SNAPSHOT, SOURCE, file_hashes, prepare


class EnglishRestorationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not SNAPSHOT.exists():raise unittest.SkipTest('Historical backup not installed')
        cls.payload=prepare(json.loads(SNAPSHOT.read_text(encoding='utf-8')))

    def test_english_snapshot_is_complete_and_provenance_valid(self):
        self.assertEqual(len(self.payload['facts']),6728)
        self.assertEqual(len(self.payload['documents']),173)
        self.assertEqual(len(self.payload['chunks']),1532)
        self.assertTrue((SOURCE/'benefits/taking_holiday.md').read_text(encoding='utf-8').startswith('# Taking Holiday'))

    def test_legacy_restore_still_rejects_broken_provenance(self):
        p=copy.deepcopy(self.payload)
        p['facts'][0]['chunk_id']='missing'
        with self.assertRaisesRegex(ValueError,'Invalid fact/provenance'):
            validate_payload(p,check_ontology=False)

    def test_normal_publication_keeps_ontology_checks(self):
        p=copy.deepcopy(self.payload)
        f=p['facts'][0];node=next(n for n in p['entities'] if n['entity_id']==f['source_entity_id'])
        f.update(relation='MANAGED_BY',target_entity_id=node['entity_id'],target_node=node['name'])
        with self.assertRaisesRegex(ValueError,'Ontology violation'):
            validate_payload(p)
