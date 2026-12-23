"""Opt-in real Neo4j tests with owned, unique fixture scopes.

Set NEO4J_BFS_TEST_URI, NEO4J_BFS_TEST_USER, NEO4J_BFS_TEST_PASSWORD and
NEO4J_BFS_TEST_DATABASE for an isolated test server/database. No production
connection or socket guessing is used when the test target is not configured.
"""
import os
import unittest
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import patch
from neo4j import GraphDatabase
from app.config import settings
from app.rag.graph_search import GraphSearch
from app.rag.neo4j_store import Neo4jStore

_KEYS = ('NEO4J_BFS_TEST_URI', 'NEO4J_BFS_TEST_USER', 'NEO4J_BFS_TEST_PASSWORD', 'NEO4J_BFS_TEST_DATABASE')

@unittest.skipUnless(all(os.getenv(k) for k in _KEYS), 'Isolated Neo4j test target not configured; integration NOT RUN')
class GraphBFSIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = 'bfs-test-' + uuid4().hex
        cls.other_scope = cls.scope + '-other'
        cls.database = os.environ['NEO4J_BFS_TEST_DATABASE']
        cls.driver = GraphDatabase.driver(os.environ['NEO4J_BFS_TEST_URI'], auth=(
            os.environ['NEO4J_BFS_TEST_USER'], os.environ['NEO4J_BFS_TEST_PASSWORD']),
            connection_timeout=2, max_transaction_retry_time=0)
        try:
            cls.driver.verify_connectivity()
            cls._seed()
            # Functional assertions use warm query plans. Record cold compile
            # costs separately; a brand-new server may need >2s to compile.
            with patch.object(settings, 'neo4j_scope', cls.scope), \
                 patch.object(settings, 'neo4j_database', cls.database), \
                 patch.object(Neo4jStore, 'driver', return_value=cls.driver):
                GraphSearch.get_entity_adjacency('loan', limit=20, as_of='2100-01-01', timeout=15)
            GraphSearch.clear()
        except Exception:
            cls.driver.close()
            raise  # Configured integration failures must fail, not skip.

    @classmethod
    def _seed(cls):
        with cls.driver.session(database=cls.database) as session:
            session.run("CREATE (:HRGraphV2:GraphState {scope:$scope, ready:true, generation:'fixture', revision:1, schema_version:3})", scope=cls.scope).consume()
            for number, case in enumerate(('valid', 'quarantined', 'future', 'version', 'scope', 'draft')):
                scope = cls.scope
                did, cid = 'doc-' + case, 'chunk-' + case
                source = 'benefits/' + case + '.md'
                session.run("""
                CREATE (d:HRGraphV2:Document {scope:$scope, document_id:$did, source:$source,
                    status:$dstatus, version:'1', aliases:['season ticket loan'], effective_from:$effective})
                CREATE (c:HRGraphV2:Chunk {scope:$scope, chunk_id:$cid, document_id:$did,
                    source:$source, version:'1', status:'approved', content:'Season Ticket Loan limit is GBP 10.'})
                CREATE (f:HRGraphV2:Fact {scope:$fscope, id:$number, document_id:$did, chunk_id:$cid,
                    source_doc:$source, version:$version, status:'approved', review_status:$review,
                    evidence:'Season Ticket Loan limit is GBP 10.', relation:'HAS_LIMIT', qualifiers:'{}'})
                MERGE (s:HRGraphV2:Entity {scope:$scope, entity_id:'loan'})
                SET s.name='Season Ticket Loan', s.kind='Benefit', s.aliases=['season ticket loan']
                CREATE (t:HRGraphV2:Entity {scope:$scope, entity_id:$cid, name:'GBP 10', kind:'Value'})
                CREATE (d)-[:CONTAINS]->(c)-[:SUPPORTS]->(f)
                CREATE (s)-[:SUBJECT_OF]->(f)-[:OBJECT]->(t)
                """, scope=scope, fscope=cls.other_scope if case=='scope' else scope,
                did=did, cid=cid, source=source, number=number,
                dstatus='draft' if case=='draft' else 'approved',
                effective='2099-01-01' if case=='future' else '',
                version='wrong' if case=='version' else '1',
                review='quarantined' if case=='quarantined' else 'approved').consume()

    @classmethod
    def tearDownClass(cls):
        try:
            assert cls.scope.startswith('bfs-test-') and cls.other_scope == cls.scope + '-other'
            with cls.driver.session(database=cls.database) as session:
                session.run('MATCH (n) WHERE n.scope IN $owned_scopes DETACH DELETE n',
                            owned_scopes=[cls.scope, cls.other_scope]).consume()
        finally:
            cls.driver.close()

    def test_unified_hydration_uses_real_status_scope_date_version_filters(self):
        import numpy as np
        from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
        from app.rag.semantic_linking import SemanticCandidate
        encoder = SimpleNamespace(encode_queries=lambda texts: np.array([[1., 0.] for _ in texts]),
                                  encode_passages=lambda texts: np.array([[1., 0.] for _ in texts]))
        index = SimpleNamespace(fact_vectors=None, fact_records=[])
        candidate = SemanticCandidate('entity', 'loan', 1., self.scope, 'fixture', '', {})
        with patch.object(Neo4jStore, 'driver', return_value=self.driver), \
             patch('app.rag.graph_retrieval.IndexRegistry.load_current', return_value=index), \
             patch('app.rag.graph_retrieval.get_semantic_candidates', return_value=([candidate], {})):
            result = GraphRetrievalCoordinator(scope=self.scope, backend=encoder,
                config=RetrievalConfig(max_elapsed_ms=15000), as_of='2026-11-03').retrieve('Loan limit')
        self.assertEqual([f.source_doc for f in result.selected_facts], ['benefits/valid.md'])
        self.assertEqual(result.selected_facts[0].source_entity_id, 'loan')
        self.assertTrue(result.context)

    def test_unified_real_cypher_duplicate_layer_reaches_second_business_step(self):
        import numpy as np
        from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
        from app.rag.semantic_linking import SemanticCandidate
        from app.rag.citation_registry import stable_fact_key
        with self.driver.session(database=self.database) as session:
            session.run('''
            CREATE (d:HRGraphV2:Document {scope:$scope, document_id:'chain-doc', source:'chain.md', version:'1', status:'approved'})
            CREATE (c:HRGraphV2:Chunk {scope:$scope, chunk_id:'chain-chunk', source:'chain.md', version:'1', status:'approved',
                content:'Benefit requires a procedure. The procedure is managed by the approver.'})
            CREATE (d)-[:CONTAINS]->(c)
            CREATE (a:HRGraphV2:Entity {scope:$scope, entity_id:'chain-benefit', name:'Benefit', kind:'Benefit'})
            CREATE (b:HRGraphV2:Entity {scope:$scope, entity_id:'chain-procedure', name:'Application review', kind:'Procedure'})
            CREATE (z:HRGraphV2:Entity {scope:$scope, entity_id:'chain-approver', name:'Approver', kind:'Role'})
            CREATE (f:HRGraphV2:Fact {scope:$scope, id:100, fact_id:'chain-1', document_id:'chain-doc', chunk_id:'chain-chunk',
                source_doc:'chain.md', version:'1', status:'approved', source_node:'Benefit', target_node:'Procedure',
                relation:'REQUIRES', evidence:'Benefit requires a procedure.', source_entity_id:'chain-benefit', target_entity_id:'chain-procedure'})
            CREATE (g:HRGraphV2:Fact {scope:$scope, id:101, fact_id:'chain-2', document_id:'chain-doc', chunk_id:'chain-chunk',
                source_doc:'chain.md', version:'1', status:'approved', source_node:'Procedure', target_node:'Approver',
                relation:'MANAGED_BY', evidence:'The procedure is managed by the approver.', source_entity_id:'chain-procedure', target_entity_id:'chain-approver'})
            CREATE (c)-[:SUPPORTS]->(f)
            CREATE (c)-[:SUPPORTS]->(g)
            CREATE (a)-[:SUBJECT_OF]->(f)-[:OBJECT]->(b)
            CREATE (b)-[:SUBJECT_OF]->(g)-[:OBJECT]->(z)
            ''', scope=self.scope).consume()
        encoder = SimpleNamespace(encode_queries=lambda texts: np.array([[1., 0.] for _ in texts]),
                                  encode_passages=lambda texts: np.array([[1., 0.] for _ in texts]))
        candidate = SemanticCandidate('entity', 'chain-benefit', 1., self.scope, 'fixture', '', {})
        with patch.object(Neo4jStore, 'driver', return_value=self.driver), \
             patch('app.rag.graph_retrieval.IndexRegistry.load_current', return_value=SimpleNamespace(fact_vectors=None, fact_records=[])), \
             patch('app.rag.graph_retrieval.get_semantic_candidates', return_value=([candidate], {})):
            result = GraphRetrievalCoordinator(scope=self.scope, backend=encoder,
                config=RetrievalConfig(max_seed_entities=1, max_elapsed_ms=15000)).retrieve('Who approves the benefit?')
        first = next(f for f in result.selected_facts if f.fact_id == 'chain-1')
        second = next(f for f in result.selected_facts if f.fact_id == 'chain-2')
        self.assertEqual(second.business_depth, 2)
        self.assertIn(stable_fact_key(first), second.parent_fact_keys)
        self.assertEqual(second.requirement_ids, ['req_1'])

    def setUp(self):
        self.patches = [patch.object(settings, 'neo4j_scope', self.scope),
                        patch.object(settings, 'neo4j_database', self.database),
                        patch.object(Neo4jStore, 'driver', return_value=self.driver)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        GraphSearch.clear()
        self.addCleanup(GraphSearch.clear)

    def test_filters_return_exact_nonempty_fixture_ids(self):
        rows, truncated = GraphSearch.get_entity_adjacency('loan', limit=20, as_of='2026-11-03', timeout=2)
        self.assertEqual([r['fact'].source_doc for r in rows], ['benefits/valid.md'])
        self.assertFalse(truncated)
        self.assertEqual(rows[0]['other_entity_id'], 'chunk-valid')
        self.assertEqual(rows[0]['direction'], 'forward')

    def test_effective_date_changes_results(self):
        rows, _ = GraphSearch.get_entity_adjacency('loan', limit=20, as_of='2100-01-01', timeout=2)
        self.assertEqual({r['fact'].source_doc for r in rows}, {'benefits/valid.md', 'benefits/future.md'})

    def test_limit_and_reverse_direction(self):
        rows, truncated = GraphSearch.get_entity_adjacency('loan', limit=1, as_of='2100-01-01', timeout=2)
        self.assertEqual(len(rows), 1)
        self.assertTrue(truncated)
        reverse, _ = GraphSearch.get_entity_adjacency('chunk-valid', as_of='2026-11-03', timeout=2)
        self.assertEqual(reverse[0]['direction'], 'reverse')
        self.assertEqual(reverse[0]['other_entity_id'], 'loan')

    def test_unknown_seed_is_explicitly_empty(self):
        self.assertEqual(GraphSearch.get_entity_adjacency('missing', timeout=2), ([], False))
