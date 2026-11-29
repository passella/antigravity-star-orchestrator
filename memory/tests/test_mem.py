#!/usr/bin/env python3
import contextlib
import importlib.util
import io
from importlib.machinery import SourceFileLoader
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
if os.path.isfile(os.path.join(os.path.dirname(__file__), "mem")):
    MEM_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "mem"))
else:
    MEM_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "mem"))
loader = SourceFileLoader('mem_engine', MEM_PATH)
spec = importlib.util.spec_from_loader('mem_engine', loader)
if spec is None or spec.loader is None:
    raise ImportError(f'Cannot load mem module from {MEM_PATH}')
mem_engine = importlib.util.module_from_spec(spec)
sys.modules['mem_engine'] = mem_engine
spec.loader.exec_module(mem_engine)
DomainPolicy = mem_engine.DomainPolicy
DomainValidationError = mem_engine.DomainValidationError
ResourceNotFoundError = mem_engine.ResourceNotFoundError
SqliteMemoryRepository = mem_engine.SqliteMemoryRepository
MarkdownWikiAdapter = mem_engine.MarkdownWikiAdapter
MemoryEngineController = mem_engine.MemoryEngineController
UtcClockAdapter = mem_engine.UtcClockAdapter
build_parser = mem_engine.build_parser
DEFAULT_CORE_TEMPLATE = mem_engine.DEFAULT_CORE_TEMPLATE

class TestDomainPolicyUnit(unittest.TestCase):

    def test_validate_namespace_exceptions(self):
        invalid_namespaces = ['', 'Global', 'invalid@namespace', 'proj', 'proj:', 'proj:bad/slash', 'has space', '-startdash']
        for ns in invalid_namespaces:
            with self.assertRaises(DomainValidationError):
                DomainPolicy.validate_namespace(ns)

    def test_validate_relation_exceptions_and_boundaries(self):
        invalid_relations = [
            '',
            '   ',
            '-LEAD',
            '_LEAD',
            'RELATES\nNAMESPACE: EVIL',
            'RELATES\rEVIL',
            'RELATES\x00EVIL',
            'RELATES\x1bEVIL',
            'REL->EVIL',
            'REL"EVIL',
            'REL EVIL',
            'A' * 65,
        ]
        for rel in invalid_relations:
            with self.assertRaises(DomainValidationError, msg=f'Expected relation rejection for {rel!r}'):
                DomainPolicy.validate_relation(rel)

        self.assertEqual(DomainPolicy.validate_relation('a'), 'A')
        self.assertEqual(DomainPolicy.validate_relation('relates_to'), 'RELATES_TO')
        self.assertEqual(DomainPolicy.validate_relation('  depends_on  '), 'DEPENDS_ON')
        self.assertEqual(DomainPolicy.validate_relation('A:B-C_1'), 'A:B-C_1')
        self.assertEqual(DomainPolicy.validate_relation('a' * 64), 'A' * 64)

    def test_validate_kind_exceptions(self):
        invalid_kinds = ['', 'unknown', 'FACT', 'note', 'task']
        for kind in invalid_kinds:
            with self.assertRaises(DomainValidationError):
                DomainPolicy.validate_kind(kind)

    def test_validate_confidence_exceptions(self):
        invalid_confidences = [-0.1, -1.0, 1.01, 2.5]
        for conf in invalid_confidences:
            with self.assertRaises(DomainValidationError):
                DomainPolicy.validate_confidence(conf)

    def test_parse_ttl_exceptions(self):
        with self.assertRaises(DomainValidationError):
            DomainPolicy.parse_ttl('invalid', 'fact', is_verify=False)
        with self.assertRaises(DomainValidationError):
            DomainPolicy.parse_ttl('-5', 'fact', is_verify=False)

    def test_falsy_and_guards(self):
        query, syns = DomainPolicy.build_fts_query('', {})
        self.assertEqual(query, '')
        self.assertEqual(syns, [])
        query2, words = DomainPolicy.build_error_fts_query('')
        self.assertEqual(query2, '')
        self.assertEqual(words, [])
        missing, present = DomainPolicy.check_agents_registered('some content', '/nonexistent/agents/path')
        self.assertEqual(missing, [])
        self.assertEqual(present, [])

    def test_limits_and_boundaries(self):
        DomainPolicy.validate_confidence(0.0)
        DomainPolicy.validate_confidence(1.0)
        DomainPolicy.validate_confidence(0.5)
        ttl_zero, _ = DomainPolicy.parse_ttl('0', 'fact', is_verify=False)
        self.assertIsNone(ttl_zero)
        ttl_one, _ = DomainPolicy.parse_ttl('1', 'fact', is_verify=False)
        self.assertEqual(ttl_one, 1)
        ttl_def, _ = DomainPolicy.parse_ttl(None, 'fact', is_verify=False)
        self.assertEqual(ttl_def, 30)
        ttl_learn, _ = DomainPolicy.parse_ttl(None, 'learning', is_verify=False)
        self.assertIsNone(ttl_learn)
        ok_parity, errors = DomainPolicy.check_structural_parity('a\nb', 'a', 'a\nb')
        self.assertFalse(ok_parity)
        self.assertTrue(len(errors) > 0)
        ok_hdr, hdr_errors = DomainPolicy.check_structural_parity('## H1', '## H2', '## H1')
        self.assertFalse(ok_hdr)
        self.assertTrue(len(hdr_errors) > 0)

    def test_parse_topic_ref_exceptions_and_malformed(self):
        malformed_refs = [
            '',
            'no-colon',
            ':topic',
            'ns:',
            'ns:   ',
            'proj:',
            'proj:demo-repo',
            'proj:demo-repo:',
            'proj:demo-repo:   ',
            'proj::topic',
            'InvalidNs:topic',
            'proj:bad/slash:topic',
            ' global:topic',
            'global:bad\ntopic',
            'proj:demo-repo:bad\rtopic',
            'global:bad\x00topic',
            'global:bad\x1btopic',
            'global:bad\u2028topic',
            'proj:demo-repo:bad\ttopic',
        ]
        for ref in malformed_refs:
            with self.assertRaises(DomainValidationError, msg=f'Expected rejection for {ref!r}'):
                DomainPolicy.parse_topic_ref(ref, label='Test')

    def test_parse_topic_ref_happy_path_and_boundaries(self):
        valid_cases = [
            ('global:user-profile', ('global', 'user-profile')),
            ('backend:api-v2', ('backend', 'api-v2')),
            ('proj:demo-repo:arch-overview', ('proj:demo-repo', 'arch-overview')),
            ('proj:my.app_v2-1:runtime-rules', ('proj:my.app_v2-1', 'runtime-rules')),
            ('backend:ns:subtopic:v1', ('backend', 'ns:subtopic:v1')),
            ('proj:demo-repo:cve:2026:0001', ('proj:demo-repo', 'cve:2026:0001')),
            ('global:a', ('global', 'a')),
            ('proj:x:y', ('proj:x', 'y')),
        ]
        for raw, expected in valid_cases:
            self.assertEqual(DomainPolicy.parse_topic_ref(raw, label='Test'), expected)

    def test_happy_path_validation_and_parsing(self):
        valid_namespaces = ['global', 'git', 'default', 'dev-base', 'proj:my-app', 'proj:foo.bar_123']
        for ns in valid_namespaces:
            DomainPolicy.validate_namespace(ns)
        for kind in ('fact', 'learning', 'behavior', 'decision', 'invariant', 'playbook'):
            DomainPolicy.validate_kind(kind)
        summary = DomainPolicy.make_summary('Line 1\nLine 2\nLine 3', 'tag1,tag2')
        self.assertEqual(summary, 'Line 1')
        fts_q, syns = DomainPolicy.build_fts_query('hexagonal architecture', {'hexagonal': ['ports and adapters']})
        self.assertIn('hexagonal', fts_q)
        self.assertIn('ports and adapters', syns)
        err_q, words = DomainPolicy.build_error_fts_query('NullPointerException at com.example.service.UserService.find')
        self.assertIn('nullpointerexception', words)
        ok, errs = DomainPolicy.check_structural_parity('line1\n## Sec\nline3', 'line1\n## Sec\nline3', 'line1\n## Sec\nline3')
        self.assertTrue(ok)
        self.assertEqual(errs, [])
        core_with_proj = 'line1\n## Sec\nline3\n- **proj:test**: description\n- **`proj:another`**: description'
        ok_proj, errs_proj = DomainPolicy.check_structural_parity(core_with_proj, 'line1\n## Sec\nline3', 'line1\n## Sec\nline3')
        self.assertTrue(ok_proj)
        self.assertEqual(errs_proj, [])
        agent_ref = 'agents/' + 'agent-git'
        core_with_agents = f'line1\n## 🧭 3. Semantic Directory\nline3\n- **`global`**: desc\n- **`git`** ({agent_ref}/AGENT.md): desc'
        tpl_clean = 'line1\n## 🧭 3. Semantic Directory\nline3\n- **`global`**: desc'
        ok_agents, errs_agents = DomainPolicy.check_structural_parity(core_with_agents, tpl_clean, tpl_clean)
        self.assertTrue(ok_agents)
        self.assertEqual(errs_agents, [])

class TestMarkdownWikiAdapterUnit(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_exceptions_and_malformed(self):
        bad_file = os.path.join(self.test_dir, 'bad.md')
        with open(bad_file, 'w', encoding='utf-8') as f:
            f.write('---\nnamespace: InvalidNamespaceWithCapital\ntopic: test\n---\nbody\n')
        docs, warnings = MarkdownWikiAdapter.read_wiki_directory(self.test_dir)
        self.assertEqual(len(docs), 0)
        self.assertEqual(len(warnings), 1)

    def test_falsy_and_empty(self):
        docs, warnings = MarkdownWikiAdapter.read_wiki_directory(self.test_dir)
        self.assertEqual(docs, [])
        self.assertEqual(warnings, [])
        non_md = os.path.join(self.test_dir, 'note.txt')
        with open(non_md, 'w', encoding='utf-8') as f:
            f.write('just text')
        docs2, warnings2 = MarkdownWikiAdapter.read_wiki_directory(self.test_dir)
        self.assertEqual(docs2, [])
        self.assertEqual(warnings2, [])

    def test_limits_and_boundaries(self):
        empty_body = os.path.join(self.test_dir, 'empty_body.md')
        with open(empty_body, 'w', encoding='utf-8') as f:
            f.write('---\nnamespace: global\nkind: fact\ntopic: empty\n---\n')
        docs, warnings = MarkdownWikiAdapter.read_wiki_directory(self.test_dir)
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0].body, '')

    def test_happy_path_export_and_import(self):
        record = mem_engine.MemoryRecord(id=1, namespace='global', kind='fact', topic='wiki-test', content='Markdown body content with [[git:commit-rule]]', tags='wiki,test', access_count=5, ttl_days=30, created_at='2026-01-01T00:00:00Z', updated_at='2026-01-02T00:00:00Z', version=1, source='manual', confidence=1.0)
        edge = mem_engine.SemanticEdge(relation='RELATES_TO', namespace='git', topic='commit-rule', direction='outgoing')
        export_items = [(record, [edge], [])]
        count, index_path = MarkdownWikiAdapter.export_wiki(wiki_dir=self.test_dir, items=export_items, is_full_export=True, now_iso='2026-01-02T00:00:00Z')
        self.assertEqual(count, 1)
        self.assertTrue(os.path.exists(index_path))
        docs, warnings = MarkdownWikiAdapter.read_wiki_directory(self.test_dir)
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0].namespace, 'global')
        self.assertEqual(docs[0].topic, 'wiki-test')
        self.assertIn('RELATES_TO -> git:commit-rule', docs[0].links)

class TestSqliteRepositoryComponent(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, 'test_archival.db')
        self.repo = SqliteMemoryRepository(self.db_path)
        self.clock = UtcClockAdapter()

    def tearDown(self):
        self.repo.close()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_exceptions_and_integrity_failure(self):
        bad_db_path = os.path.join(self.test_dir, 'corrupted.db')
        with open(bad_db_path, 'wb') as f:
            f.write(b'not a valid sqlite database header at all')
        bad_repo = SqliteMemoryRepository(bad_db_path)
        with self.assertRaises(sqlite3.Error):
            bad_repo.check_integrity()
        bad_repo.close()

    def test_falsy_and_nonexistent(self):
        with self.assertRaises(ResourceNotFoundError):
            self.repo.get_by_topic('global', 'nonexistent-topic')
        deleted = self.repo.delete_record('global', 'nonexistent-topic', hard=False)
        self.assertFalse(deleted)
        restored = self.repo.restore_record('global', 'nonexistent-topic', '2026-01-01T00:00:00Z')
        self.assertFalse(restored)
        done = self.repo.complete_task(999999, '2026-01-01T00:00:00Z')
        self.assertFalse(done)
        results = self.repo.search_fts('completely_unmatched_term_xyz_12345', None, limit=5)
        self.assertEqual(len(results), 0)

    def test_limits_and_boundaries(self):
        ts = self.clock.now_iso()
        self.repo.upsert('global', 'fact', 'bva-test', 'Initial content', 'bva', 1, ts, confidence=0.0)
        rec, _ = self.repo.get_by_topic('global', 'bva-test')
        self.assertIsNotNone(rec)
        self.assertEqual(rec.confidence, 0.0)
        self.assertEqual(rec.version, 1)
        self.repo.upsert('global', 'fact', 'bva-test', 'Updated content', 'bva', 1, ts, confidence=1.0)
        rec2, _ = self.repo.get_by_topic('global', 'bva-test')
        self.assertEqual(rec2.version, 2)
        self.assertEqual(rec2.confidence, 1.0)
        stale_status = DomainPolicy.check_stale(rec2.updated_at, rec2.ttl_days, self.clock)
        self.assertIsNone(stale_status)
        old_ts = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        stale_old = DomainPolicy.check_stale(old_ts, 1, self.clock)
        self.assertIsNotNone(stale_old)

    def test_happy_path_lifecycle_and_gc(self):
        ts = self.clock.now_iso()
        self.repo.upsert('global', 'fact', 'topic-a', 'Alpha content', 'test', 30, ts)
        self.repo.upsert('global', 'fact', 'topic-b', 'Beta content', 'test', 30, ts)
        rec_a, _ = self.repo.get_by_topic('global', 'topic-a')
        rec_b, _ = self.repo.get_by_topic('global', 'topic-b')
        self.assertIsNotNone(rec_a)
        self.assertIsNotNone(rec_b)
        self.repo.link_topics('global', 'topic-a', 'RELATES_TO', 'global', 'topic-b', ts)
        rec_a_fetched, edges = self.repo.get_by_topic('global', 'topic-a')
        self.assertEqual(len(edges), 1)
        self.assertEqual(edges[0].topic, 'topic-b')
        task_id = self.repo.defer_task('global', 'on-boot', 'run verification', ts)
        self.assertGreater(task_id, 0)
        due_tasks = self.repo.list_due_tasks(['global'])
        self.assertEqual(len(due_tasks), 1)
        completed = self.repo.complete_task(task_id, ts)
        self.assertTrue(completed)
        self.assertEqual(len(self.repo.list_due_tasks(['global'])), 0)
        ok, msg = self.repo.check_integrity()
        self.assertTrue(ok)
        self.assertEqual(msg, 'ok')
        del_ok = self.repo.delete_record('global', 'topic-b', hard=False, ts=ts)
        self.assertTrue(del_ok)
        purged_rec, purged_hist, purged_edges, freelist_rec = self.repo.purge_garbage(days=None, force=True, ts=ts)
        self.assertGreaterEqual(freelist_rec, 0)
        self.assertEqual(purged_rec, 1)
        with self.assertRaises(ResourceNotFoundError):
            self.repo.get_by_topic('global', 'topic-b')

    def test_incremental_vacuum_and_freelist_reclaim(self):
        ts = self.clock.now_iso()
        for i in range(150):
            self.repo.upsert('default', 'fact', f'vac-topic-{i}', 'X' * 2000, 'vacuum', 30, ts)
        for i in range(120):
            self.repo.delete_record('default', f'vac-topic-{i}', hard=False, ts=ts)
        purged_rec, purged_hist, purged_edges, freelist_rec = self.repo.purge_garbage(days=None, force=False, ts=ts)
        self.assertEqual(purged_rec, 120)
        self.assertGreater(freelist_rec, 0)
        purged_rec2, _, _, freelist_rec2 = self.repo.purge_garbage(days=None, force=True, ts=ts)
        self.assertEqual(purged_rec2, 0)
        self.assertGreaterEqual(freelist_rec2, 0)

class TestControllerAndCliIntegration(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, 'archival.db')
        self.core_path = os.path.join(self.test_dir, 'CORE.md')
        self.core_template_path = os.path.join(self.test_dir, 'CORE.template.md')
        self.lock_path = os.path.join(self.test_dir, '.core.lock')
        self.agents_dir = os.path.join(self.test_dir, 'agents')
        os.makedirs(self.agents_dir, exist_ok=True)
        agent_dir = os.path.join(self.agents_dir, 'agent-test')
        os.makedirs(agent_dir, exist_ok=True)
        with open(os.path.join(agent_dir, 'AGENT.md'), 'w', encoding='utf-8') as f:
            f.write('# Agent Test\n')
        self.repo = SqliteMemoryRepository(self.db_path)
        self.clock = UtcClockAdapter()
        self.controller = MemoryEngineController(repo=self.repo, clock=self.clock, mem_dir=self.test_dir, db_path=self.db_path, core_path=self.core_path, core_template_path=self.core_template_path, lock_path=self.lock_path)

    def tearDown(self):
        self.repo.close()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_exceptions_missing_core_and_corrupt_db(self):
        parser = build_parser(self.controller)
        args_check = parser.parse_args(['check-core', '--skip-agents-check', '--skip-db-check'])
        with self.assertRaises(ResourceNotFoundError):
            args_check.func(args_check)
        with open(self.core_path, 'w', encoding='utf-8') as f:
            f.write('# Dummy\n')
        with open(self.db_path, 'wb') as f:
            f.write(b'not sqlite')
        args_corrupt = parser.parse_args(['check-core', '--skip-agents-check'])
        with self.assertRaises(sqlite3.Error):
            args_corrupt.func(args_corrupt)

    def test_falsy_and_guards_cli(self):
        with open(self.core_path, 'w', encoding='utf-8') as f:
            f.write('# Dummy\n')
        parser = build_parser(self.controller)
        args_gc = parser.parse_args(['gc', '--json'])
        args_gc.func(args_gc)
        args_due = parser.parse_args(['due', '--json'])
        args_due.func(args_due)

    def test_limits_bva_59_60_61_lines(self):
        parser = build_parser(self.controller)
        for line_count, expected_status, should_exit in [(59, 'OK', False), (60, 'OK', False), (61, 'EXCEEDED', True)]:
            lines = [f'line {i + 1}\n' for i in range(line_count)]
            with open(self.core_path, 'w', encoding='utf-8') as f:
                f.writelines(lines)
            args = parser.parse_args(['check-core', '--json', '--skip-agents-check', '--skip-db-check'])
            if should_exit:
                with self.assertRaises(SystemExit) as cm:
                    args.func(args)
                self.assertEqual(cm.exception.code, 1)
            else:
                args.func(args)

    def test_happy_path_cli_operations(self):
        parser = build_parser(self.controller)
        args_init = parser.parse_args(['init', '--user', 'Tester', '--lang', 'pt-BR', '--workspace', '~/test'])
        args_init.func(args_init)
        self.assertTrue(os.path.exists(self.core_path))
        args_upsert = parser.parse_args(['upsert', 'global', 'fact', 'cli-test', 'CLI content', 'cli'])
        args_upsert.func(args_upsert)
        args_search = parser.parse_args(['search', 'CLI content', '--json'])
        args_search.func(args_search)
        args_stats = parser.parse_args(['stats', '--json'])
        args_stats.func(args_stats)
        args_backup = parser.parse_args(['backup', '--json'])
        args_backup.func(args_backup)
        args_gc = parser.parse_args(['gc', '--force', '--json'])
        args_gc.func(args_gc)


class TestLinkCompoundNamespaceAndGraphIntegration(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, 'isolated_link_test.db')
        self.core_path = os.path.join(self.test_dir, 'CORE.md')
        self.core_template_path = os.path.join(self.test_dir, 'CORE.template.md')
        self.lock_path = os.path.join(self.test_dir, '.core.lock')
        self.repo = SqliteMemoryRepository(self.db_path)
        self.clock = UtcClockAdapter()
        self.controller = MemoryEngineController(
            repo=self.repo,
            clock=self.clock,
            mem_dir=self.test_dir,
            db_path=self.db_path,
            core_path=self.core_path,
            core_template_path=self.core_template_path,
            lock_path=self.lock_path,
        )
        self.parser = build_parser(self.controller)
        ts = self.clock.now_iso()
        self.repo.upsert('proj:demo-repo', 'fact', 'arch-stack', 'Architecture overview', 'arch', None, ts)
        self.repo.upsert('proj:demo-repo', 'invariant', 'runtime-rules', 'Runtime invariants', 'runtime', None, ts)
        self.repo.upsert('backend', 'invariant', 'api-invariants', 'API invariants', 'api', None, ts)
        self.repo.upsert('backend', 'fact', 'topic:with:colons', 'Colon topic content', 'colons', None, ts)

    def tearDown(self):
        self.repo.close()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _run_cli(self, argv):
        args = self.parser.parse_args(argv)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            args.func(args)
        return buf.getvalue()

    def test_link_exceptions_malformed_and_missing_records(self):
        malformed_pairs = [
            ('', 'RELATES_TO', 'backend:api-invariants'),
            (':topic', 'RELATES_TO', 'backend:api-invariants'),
            ('backend:', 'RELATES_TO', 'backend:api-invariants'),
            ('no-colon', 'RELATES_TO', 'backend:api-invariants'),
            ('proj:demo-repo', 'RELATES_TO', 'backend:api-invariants'),
            ('proj:demo-repo:', 'RELATES_TO', 'backend:api-invariants'),
            ('proj:demo-repo:arch-stack', 'RELATES_TO', ''),
            ('proj:demo-repo:arch-stack', 'RELATES_TO', ':topic'),
            ('proj:demo-repo:arch-stack', 'RELATES_TO', 'backend:'),
            ('proj:demo-repo:arch-stack', 'RELATES_TO', 'proj:demo-repo'),
            ('proj:demo-repo:arch-stack', '   ', 'backend:api-invariants'),
            ('proj:demo-repo:arch-stack', 'RELATES_TO\nNAMESPACE: EVIL', 'backend:api-invariants'),
            ('proj:demo-repo:arch-stack', 'REL->EVIL', 'backend:api-invariants'),
            ('proj:demo-repo:arch-stack', 'REL"EVIL', 'backend:api-invariants'),
            ('proj:demo-repo:arch-stack', 'REL\x00EVIL', 'backend:api-invariants'),
            ('proj:demo-repo:bad\ntopic', 'RELATES_TO', 'backend:api-invariants'),
            ('proj:demo-repo:arch-stack', 'RELATES_TO', 'backend:bad\x1btopic'),
        ]
        for src, rel, dst in malformed_pairs:
            with self.assertRaises(DomainValidationError, msg=f'Expected validation error for {(src, rel, dst)!r}'):
                self._run_cli(['link', src, rel, dst])

        with self.assertRaises(ResourceNotFoundError):
            self._run_cli(['link', 'proj:demo-repo:missing-src', 'RELATES_TO', 'backend:api-invariants'])
        with self.assertRaises(ResourceNotFoundError):
            self._run_cli(['link', 'proj:demo-repo:arch-stack', 'RELATES_TO', 'backend:missing-dst'])

    def test_link_idempotency_and_cross_namespace_traversal(self):
        out1 = self._run_cli(['link', 'proj:demo-repo:arch-stack', 'relates_to', 'backend:api-invariants'])
        self.assertIn('[OK] Linked [proj:demo-repo:arch-stack] --(RELATES_TO)--> [backend:api-invariants]', out1)
        out2 = self._run_cli(['link', 'proj:demo-repo:arch-stack', 'RELATES_TO', 'backend:api-invariants'])
        self.assertIn('[OK] Linked [proj:demo-repo:arch-stack] --(RELATES_TO)--> [backend:api-invariants]', out2)
        self._run_cli(['link', 'proj:demo-repo:arch-stack', 'DEPENDS_ON', 'backend:api-invariants'])
        self._run_cli(['link', 'backend:topic:with:colons', 'RELATES_TO', 'proj:demo-repo:runtime-rules'])
        self._run_cli(['link', 'proj:demo-repo:runtime-rules', 'DEPENDS_ON', 'proj:demo-repo:arch-stack'])

        src_payload = json.loads(self._run_cli(['get', 'proj:demo-repo', 'arch-stack', '--json']))
        self.assertEqual(
            src_payload['links'],
            [
                {'relation': 'DEPENDS_ON', 'namespace': 'backend', 'topic': 'api-invariants', 'direction': 'out'},
                {'relation': 'RELATES_TO', 'namespace': 'backend', 'topic': 'api-invariants', 'direction': 'out'},
                {'relation': 'DEPENDS_ON', 'namespace': 'proj:demo-repo', 'topic': 'runtime-rules', 'direction': 'in'},
            ],
        )

        dst_payload = json.loads(self._run_cli(['get', 'backend', 'api-invariants', '--json']))
        self.assertEqual(
            dst_payload['links'],
            [
                {'relation': 'DEPENDS_ON', 'namespace': 'proj:demo-repo', 'topic': 'arch-stack', 'direction': 'in'},
                {'relation': 'RELATES_TO', 'namespace': 'proj:demo-repo', 'topic': 'arch-stack', 'direction': 'in'},
            ],
        )

        rt_text = self._run_cli(['get', 'proj:demo-repo', 'runtime-rules'])
        self.assertIn('--(DEPENDS_ON)--> [proj:demo-repo:arch-stack]', rt_text)
        self.assertIn('<--(RELATES_TO)-- [backend:topic:with:colons]', rt_text)

    def test_wiki_export_import_preserves_compound_and_colon_links(self):
        self._run_cli(['link', 'proj:demo-repo:arch-stack', 'RELATES_TO', 'backend:topic:with:colons'])
        self._run_cli(['link', 'backend:api-invariants', 'DEPENDS_ON', 'proj:demo-repo:runtime-rules'])
        wiki_dir = os.path.join(self.test_dir, 'wiki')
        export_out = self._run_cli(['export-md', wiki_dir])
        self.assertIn('Exported 4 active memories', export_out)

        reimported_db = os.path.join(self.test_dir, 'reimported.db')
        reimported_repo = SqliteMemoryRepository(reimported_db)
        self.addCleanup(reimported_repo.close)
        reimported_ctrl = MemoryEngineController(
            repo=reimported_repo,
            clock=self.clock,
            mem_dir=self.test_dir,
            db_path=reimported_db,
            core_path=self.core_path,
            core_template_path=self.core_template_path,
            lock_path=self.lock_path,
        )
        reimported_parser = build_parser(reimported_ctrl)
        import_args = reimported_parser.parse_args(['import-md', wiki_dir])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            import_args.func(import_args)
        self.assertIn('Imported 4 memories', buf.getvalue())
        self.assertIn('Restored 2 semantic links', buf.getvalue())

        _, edges_arch = reimported_repo.get_by_topic('proj:demo-repo', 'arch-stack', increment_hit=False)
        self.assertEqual([(e.relation, e.namespace, e.topic, e.direction) for e in edges_arch], [('RELATES_TO', 'backend', 'topic:with:colons', 'out')])
        _, edges_rt = reimported_repo.get_by_topic('proj:demo-repo', 'runtime-rules', increment_hit=False)
        self.assertEqual([(e.relation, e.namespace, e.topic, e.direction) for e in edges_rt], [('DEPENDS_ON', 'backend', 'api-invariants', 'in')])

    def test_wiki_export_import_preserves_quotes_escapes_and_skips_bad_links(self):
        ts = self.clock.now_iso()
        special_topics = ["dst'", 'dst"', 'dst\\', '"quoted"', "both\\'end\\"]
        for t in special_topics:
            self.repo.upsert('proj:demo-repo', 'fact', t, f'Content for {t}', 'quotes', None, ts)
            self._run_cli(['link', 'backend:api-invariants', 'RELATES_TO', f'proj:demo-repo:{t}'])

        wiki_dir = os.path.join(self.test_dir, 'wiki_quotes')
        self._run_cli(['export-md', wiki_dir])

        bad_md = os.path.join(wiki_dir, 'backend', 'bad_links.md')
        with open(bad_md, 'w', encoding='utf-8') as f:
            f.write(
                '---\n'
                'namespace: "backend"\n'
                'topic: "bad-link-holder"\n'
                'kind: "fact"\n'
                'links:\n'
                '  - "BAD REL -> proj:demo-repo:arch-stack"\n'
                '  - "REL->EVIL -> proj:demo-repo:arch-stack"\n'
                '  - "RELATES_TO -> proj:demo-repo"\n'
                '---\n\n'
                '# bad-link-holder\n\nBody\n'
            )

        reimported_db = os.path.join(self.test_dir, 'reimported_quotes.db')
        reimported_repo = SqliteMemoryRepository(reimported_db)
        self.addCleanup(reimported_repo.close)
        reimported_ctrl = MemoryEngineController(
            repo=reimported_repo,
            clock=self.clock,
            mem_dir=self.test_dir,
            db_path=reimported_db,
            core_path=self.core_path,
            core_template_path=self.core_template_path,
            lock_path=self.lock_path,
        )
        reimported_parser = build_parser(reimported_ctrl)
        import_args = reimported_parser.parse_args(['import-md', wiki_dir])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            import_args.func(import_args)
        self.assertIn(f'Restored {len(special_topics)} semantic links', buf.getvalue())

        _, edges_api = reimported_repo.get_by_topic('backend', 'api-invariants', increment_hit=False)
        restored_targets = {e.topic for e in edges_api if e.direction == 'out'}
        self.assertEqual(restored_targets, set(special_topics))

        _, bad_edges = reimported_repo.get_by_topic('backend', 'bad-link-holder', increment_hit=False)
        self.assertEqual(bad_edges, [])

    def test_bulk_import_ignores_links_to_soft_deleted_records(self):
        ts = self.clock.now_iso()
        self.repo.upsert('proj:demo-repo', 'fact', 'deleted-target', 'To be soft deleted', 'soft', None, ts)
        deleted = self.repo.delete_record('proj:demo-repo', 'deleted-target', hard=False, ts=ts)
        self.assertTrue(deleted)

        wiki_dir = os.path.join(self.test_dir, 'wiki_softdel')
        os.makedirs(os.path.join(wiki_dir, 'backend'), exist_ok=True)
        with open(os.path.join(wiki_dir, 'backend', 'linker.md'), 'w', encoding='utf-8') as f:
            f.write(
                '---\n'
                'namespace: "backend"\n'
                'topic: "api-invariants"\n'
                'kind: "invariant"\n'
                'links:\n'
                '  - "RELATES_TO -> proj:demo-repo:deleted-target"\n'
                '---\n\n'
                '# api-invariants\n\nUpdated body\n'
            )

        import_out = self._run_cli(['import-md', wiki_dir])
        self.assertIn('Imported 1 memories', import_out)
        self.assertIn('Restored 0 semantic links', import_out)

        self.repo.restore_record('proj:demo-repo', 'deleted-target', ts)
        _, edges = self.repo.get_by_topic('proj:demo-repo', 'deleted-target', increment_hit=False)
        self.assertEqual(edges, [])

    def test_cli_subprocess_with_isolated_env_db(self):
        env = os.environ.copy()
        env['ANTIGRAVITY_DB_PATH'] = self.db_path
        proc = subprocess.run(
            [sys.executable, MEM_PATH, 'link', 'proj:demo-repo:arch-stack', 'RELATES_TO', 'backend:api-invariants'],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('[OK] Linked [proj:demo-repo:arch-stack] --(RELATES_TO)--> [backend:api-invariants]', proc.stdout)

class TestDirectoryTsvRegistry(unittest.TestCase):

    HEADER = "domain\tkind\tpath\textends\tl2_topics\tsummary"

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.home = os.path.join(self.test_dir, 'home')
        self.agents_dir = os.path.join(self.home, '.gemini', 'agents')
        for name in ('agent-a', 'agent-b', 'agent-dev-base'):
            os.makedirs(os.path.join(self.agents_dir, name), exist_ok=True)
            with open(os.path.join(self.agents_dir, name, 'AGENT.md'), 'w', encoding='utf-8') as f:
                f.write('# ' + name + '\n> **HERANÇA OBRIGATÓRIA (`EXTENDS`):** [agent-dev-base](~/.gemini/agents/agent-dev-base/AGENT.md)\n' if name == 'agent-b' else '# ' + name + '\n')
        self.env = mock.patch.dict(os.environ, {'HOME': self.home})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _write_tsv(self, rows):
        with open(os.path.join(self.agents_dir, 'DIRECTORY.tsv'), 'w', encoding='utf-8') as f:
            f.write('\n'.join([self.HEADER] + rows) + '\n')

    def test_validate_directory_tsv_schema(self):
        rows, errors = DomainPolicy.validate_directory_tsv('')
        self.assertEqual(rows, [])
        self.assertEqual(len(errors), 1)
        _, errors = DomainPolicy.validate_directory_tsv('domain kind path extends l2_topics summary\n')
        self.assertEqual(len(errors), 1)
        good = '\n'.join([
            self.HEADER,
            'global\tglobal\t-\t-\t-\tGlobal',
            'a\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\tt1,t2\tA',
            '',
            'proj:x\tproject\t-\t-\tt\tX',
        ])
        rows, errors = DomainPolicy.validate_directory_tsv(good)
        self.assertEqual(errors, [])
        self.assertEqual(len(rows), 3)
        bad = '\n'.join([
            self.HEADER,
            'a\tspecialist\t~/.gemini/agents/agent-missing/AGENT.md\t-\t-\t-',
            'a\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\t-',
            'c\tweird\t-\t-\t-\t-',
            'd\tproject\t-\t-',
            '\tglobal\t-\t-\t-\t-',
            'e\tspecialist\t-\t-\t-\t-',
        ])
        _, errors = DomainPolicy.validate_directory_tsv(bad)
        self.assertEqual(len(errors), 6)

    def test_check_agents_registered_prefers_directory_tsv(self):
        core = '- **`a`**: x\n- **`b`**: y\n'
        missing, present = DomainPolicy.check_agents_registered(core, self.agents_dir)
        self.assertEqual((missing, present), ([], ['agent-a', 'agent-b']))
        self._write_tsv(['a\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\tA', 'renamed\tspecialist\t~/.gemini/agents/agent-b/AGENT.md\t-\t-\tB'])
        missing, present = DomainPolicy.check_agents_registered('', self.agents_dir)
        self.assertEqual((missing, present), ([], ['agent-a', 'agent-b']))
        self._write_tsv(['a\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\tA'])
        missing, present = DomainPolicy.check_agents_registered(core, self.agents_dir)
        self.assertEqual((missing, present), (['agent-b'], ['agent-a']))

    def test_structural_parity_directory_pointer_is_optional(self):
        sec = '## 🧭 3. Semantic Directory\n- **`global`**: desc'
        pointer = '\n- **Catálogo de especialistas & projetos:** ~/.gemini/agents/DIRECTORY.tsv (lido apenas pelo orchestrator).'
        for core, tpl, dflt in [(sec, sec, sec + pointer), (sec + pointer, sec + pointer, sec + pointer), (sec + pointer, sec, sec)]:
            ok, errs = DomainPolicy.check_structural_parity(core, tpl, dflt)
            self.assertTrue(ok, errs)
            self.assertEqual(errs, [])

    def test_make_directory_tsv_row(self):
        self.assertEqual(DomainPolicy.make_directory_tsv_row('global', [('t1', 's1'), ('t2', 's\t2')]), 'global\tglobal\t-\t-\tt1,t2\ts1; s 2')
        self.assertEqual(DomainPolicy.make_directory_tsv_row('proj:x', [('t', '')]), 'proj:x\tproject\t-\t-\tt\t-')
        self.assertEqual(DomainPolicy.make_directory_tsv_row('b', [('t', 's')]), 'b\tspecialist\t~/.gemini/agents/agent-b/AGENT.md\tdev-base\tt\ts')
        self.assertEqual(DomainPolicy.make_directory_tsv_row('zz', [('t', 's')]), 'zz\tspecialist\t~/.gemini/agents/agent-zz/AGENT.md\t-\tt\ts')
        _, errors = DomainPolicy.validate_directory_tsv(self.HEADER + '\n' + DomainPolicy.make_directory_tsv_row('b', [('t', 's')]))
        self.assertEqual(errors, [])

    def _controller(self, core_path, tpl_path):
        db_path = os.path.join(self.test_dir, 'archival.db')
        repo = SqliteMemoryRepository(db_path)
        self.addCleanup(repo.close)
        return MemoryEngineController(repo=repo, clock=UtcClockAdapter(), mem_dir=self.test_dir, db_path=db_path, core_path=core_path, core_template_path=tpl_path, lock_path=os.path.join(self.test_dir, '.core.lock'))

    def _run_check_core(self, controller, extra):
        parser = build_parser(controller)
        args = parser.parse_args(['check-core', '--json', '--skip-db-check'] + extra)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                args.func(args)
            except SystemExit:
                pass
        return json.loads(buf.getvalue())

    def test_init_core_emits_directory_pointer_and_check_core_uses_tsv(self):
        core_path = os.path.join(self.test_dir, 'CORE.md')
        controller = self._controller(core_path, os.path.join(self.test_dir, 'CORE.template.md'))
        parser = build_parser(controller)
        args_init = parser.parse_args(['init', '--user', 'Tester', '--lang', 'pt-BR', '--workspace', '~/w'])
        with contextlib.redirect_stdout(io.StringIO()):
            args_init.func(args_init)
        with open(core_path, encoding='utf-8') as f:
            core = f.read()
        section3 = core.split('## 🧭 3.', 1)[1]
        bullet_lines = [line for line in section3.splitlines() if line.startswith('- ')]
        self.assertEqual(len(bullet_lines), 2)
        self.assertTrue(bullet_lines[0].startswith('- **`global`**'))
        self.assertEqual(bullet_lines[1], '- **Catálogo de especialistas & projetos:** ~/.gemini/agents/DIRECTORY.tsv (lido apenas pelo orchestrator).')
        self._write_tsv(['a\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\tA', 'b\tspecialist\t~/.gemini/agents/agent-b/AGENT.md\tdev-base\t-\tB'])
        payload = self._run_check_core(controller, ['--agents-dir', self.agents_dir])
        self.assertEqual(payload['status'], 'OK', payload['errors'])
        self.assertTrue(payload['directory_tsv'].endswith('DIRECTORY.tsv'))
        self._write_tsv(['a\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\tA', 'b\tbogus\t-\t-\t-\tB'])
        payload = self._run_check_core(controller, ['--agents-dir', self.agents_dir])
        self.assertEqual(payload['status'], 'FAILED')
        self.assertEqual(payload['missing_agents'], [])
        self.assertTrue(any('invalid kind' in e for e in payload['errors']))
        self._write_tsv(['a\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\tA'])
        payload = self._run_check_core(controller, ['--agents-dir', self.agents_dir])
        self.assertEqual(payload['missing_agents'], ['agent-b'])


class TestDirectoryTsvSecurityHardening(unittest.TestCase):

    HEADER = "domain\tkind\tpath\textends\tl2_topics\tsummary"

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.home = os.path.join(self.test_dir, 'home')
        self.agents_dir = os.path.join(self.home, '.gemini', 'agents')
        self.external_dir = os.path.join(self.test_dir, 'external')
        os.makedirs(self.external_dir, exist_ok=True)
        self.external_file = os.path.join(self.external_dir, 'secret.txt')
        with open(self.external_file, 'w', encoding='utf-8') as f:
            f.write('> **EXTENDS:** agent-dev-base\n')
        for name in ('agent-a', 'agent-dev-base'):
            os.makedirs(os.path.join(self.agents_dir, name), exist_ok=True)
            with open(os.path.join(self.agents_dir, name, 'AGENT.md'), 'w', encoding='utf-8') as f:
                f.write('# ' + name + '\n')
        self.env = mock.patch.dict(os.environ, {'HOME': self.home})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_appsec01_path_traversal_arbitrary_and_tilde_user_rejected(self):
        outside_agent = os.path.join(self.external_dir, 'AGENT.md')
        with open(outside_agent, 'w', encoding='utf-8') as f:
            f.write('# outside\n')
        wrong_file = os.path.join(self.agents_dir, 'agent-a', 'NOTES.md')
        with open(wrong_file, 'w', encoding='utf-8') as f:
            f.write('# notes\n')
        attack_paths = [
            '/etc/passwd',
            outside_agent,
            wrong_file,
            '~/.gemini/agents/../../../../etc/passwd',
            '~/.gemini/agents/agent-a/../agent-a/AGENT.md',
            '~root/.gemini/agents/agent-a/AGENT.md',
            '~/.gemini/agents/agent-a/AGENT.md\x00.txt',
        ]
        for idx, attack_path in enumerate(attack_paths):
            tsv = f"{self.HEADER}\nevil{idx}\tspecialist\t{attack_path}\t-\t-\tAttack\n"
            _, errors = DomainPolicy.validate_directory_tsv(tsv, agents_dir=self.agents_dir)
            self.assertTrue(len(errors) >= 1, f'Expected rejection for {attack_path!r}')

    def test_appsec01_symlink_agent_and_directory_tsv_rejected(self):
        sym_agent_dir = os.path.join(self.agents_dir, 'agent-sym')
        os.makedirs(sym_agent_dir, exist_ok=True)
        os.symlink(self.external_file, os.path.join(sym_agent_dir, 'AGENT.md'))
        tsv_sym = f"{self.HEADER}\nsym\tspecialist\t~/.gemini/agents/agent-sym/AGENT.md\t-\t-\tSym\n"
        _, errors = DomainPolicy.validate_directory_tsv(tsv_sym, agents_dir=self.agents_dir)
        self.assertTrue(any('symlink' in e for e in errors), errors)

        ext_agent_dir = os.path.join(self.external_dir, 'agent-extdir')
        os.makedirs(ext_agent_dir, exist_ok=True)
        with open(os.path.join(ext_agent_dir, 'AGENT.md'), 'w', encoding='utf-8') as f:
            f.write('# ext\n')
        os.symlink(ext_agent_dir, os.path.join(self.agents_dir, 'agent-dirsym'))
        tsv_dirsym = f"{self.HEADER}\ndirsym\tspecialist\t~/.gemini/agents/agent-dirsym/AGENT.md\t-\t-\tDirSym\n"
        _, dir_errors = DomainPolicy.validate_directory_tsv(tsv_dirsym, agents_dir=self.agents_dir)
        self.assertTrue(any('symlink' in e for e in dir_errors), dir_errors)

        ext_tsv = os.path.join(self.external_dir, 'DIRECTORY.tsv')
        with open(ext_tsv, 'w', encoding='utf-8') as f:
            f.write(f"{self.HEADER}\na\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\tA\n")
        os.symlink(ext_tsv, os.path.join(self.agents_dir, 'DIRECTORY.tsv'))
        resolved, tsv_err = DomainPolicy.resolve_directory_tsv_path(self.agents_dir)
        self.assertIsNone(resolved)
        self.assertIsNotNone(tsv_err)
        self.assertIn('symlink', tsv_err)
        missing, present = DomainPolicy.check_agents_registered('', self.agents_dir)
        self.assertIn('agent-a', missing)
        self.assertEqual(present, [])

        core_path = os.path.join(self.test_dir, 'CORE.md')
        tpl_path = os.path.join(self.test_dir, 'CORE.template.md')
        db_path = os.path.join(self.test_dir, 'archival.db')
        repo = SqliteMemoryRepository(db_path)
        self.addCleanup(repo.close)
        controller = MemoryEngineController(repo=repo, clock=UtcClockAdapter(), mem_dir=self.test_dir, db_path=db_path, core_path=core_path, core_template_path=tpl_path, lock_path=os.path.join(self.test_dir, '.core.lock'))
        parser = build_parser(controller)
        args_init = parser.parse_args(['init', '--user', 'Tester', '--lang', 'pt-BR', '--workspace', '~/w'])
        with contextlib.redirect_stdout(io.StringIO()):
            args_init.func(args_init)
        args_check = parser.parse_args(['check-core', '--json', '--skip-db-check', '--agents-dir', self.agents_dir])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                args_check.func(args_check)
        self.assertEqual(cm.exception.code, 1)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload['status'], 'FAILED')
        self.assertTrue(any('symlink' in e for e in payload['errors']), payload['errors'])

    def test_appsec02_formula_injection_neutralized(self):
        self.assertEqual(DomainPolicy.tsv_cell('-'), '-')
        self.assertEqual(DomainPolicy.tsv_cell(''), '-')
        self.assertEqual(DomainPolicy.tsv_cell('normal-text'), 'normal-text')
        for payload in ("=CMD|' /C calc'!A0", '+1+1', "-2+3+cmd|' /C calc'!A0", '@SUM(1+1)', '  =1+1', '\t+2'):
            sanitized = DomainPolicy.tsv_cell(payload)
            self.assertTrue(sanitized.startswith("'"), f'Expected apostrophe prefix for {payload!r}, got {sanitized!r}')
        row = DomainPolicy.make_directory_tsv_row('a', [("=CMD|' /C calc'!A0", '@SUM(1+1)')], agents_dir=self.agents_dir)
        cells = row.split('\t')
        self.assertEqual(len(cells), 6)
        self.assertTrue(cells[4].startswith("'="))
        self.assertTrue(cells[5].startswith("'@"))
        joined_dash = DomainPolicy.make_directory_tsv_row('global', [('-', '-'), ('t2', 's2')])
        joined_cells = joined_dash.split('\t')
        self.assertTrue(joined_cells[4].startswith("'-"))
        self.assertTrue(joined_cells[5].startswith("'-"))

    def test_appsec03_unicode_line_breaks_control_chars_and_namespace_sanitization(self):
        with self.assertRaises(DomainValidationError):
            DomainPolicy.make_directory_tsv_row('bad\tns\nrow', [('t', 's')])
        with self.assertRaises(DomainValidationError):
            DomainPolicy.make_directory_tsv_row('global\n', [('t', 's')])
        self.assertEqual(DomainPolicy.make_directory_tsv_row('global', []), 'global\tglobal\t-\t-\t-\t-')
        for bad_char in ('\x00', '\x0b', '\x0c', '\x1c', '\x85', '\u2028', '\u2029'):
            row = DomainPolicy.make_directory_tsv_row('global', [(f't{bad_char}1', f'hello{bad_char}injected')])
            self.assertNotIn(bad_char, row)
            rows, errors = DomainPolicy.validate_directory_tsv(f"{self.HEADER}\n{row}\n", agents_dir=self.agents_dir)
            self.assertEqual(errors, [], f'Unexpected errors for {bad_char!r}: {errors}')
            self.assertEqual(len(rows), 1)
            raw_tsv = f"{self.HEADER}\nglobal\tglobal\t-\t-\tt1\thello{bad_char}injected\n"
            _, raw_errors = DomainPolicy.validate_directory_tsv(raw_tsv, agents_dir=self.agents_dir)
            self.assertTrue(len(raw_errors) >= 1, f'Expected parser rejection for raw {bad_char!r}')

    def test_appsec04_non_specialist_path_spoofing_and_domain_format(self):
        spoofed = '\n'.join([
            self.HEADER,
            'proj:fake\tproject\t/nonexistent/agent-unregistered/anything\t-\t-\tSpoofed',
            'global\tglobal\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\tSpoofedGlobal',
            'not-global\tglobal\t-\t-\t-\tBadGlobalDomain',
            'badproj\tproject\t-\t-\t-\tBadProjDomain',
            'BadSpec\tspecialist\t~/.gemini/agents/agent-a/AGENT.md\t-\t-\tBadSpecDomain',
        ])
        rows, errors = DomainPolicy.validate_directory_tsv(spoofed, agents_dir=self.agents_dir)
        self.assertEqual(len(errors), 5, errors)
        registered = DomainPolicy.directory_registered_names([
            {'domain': 'proj:fake', 'kind': 'project', 'path': '/nonexistent/agent-unregistered/anything'},
            {'domain': 'global', 'kind': 'global', 'path': '/nonexistent/agent-also-spoofed/AGENT.md'},
        ])
        self.assertNotIn('agent-unregistered', registered)
        self.assertNotIn('agent-also-spoofed', registered)
        self.assertIn('proj:fake', registered)

    def test_appsec05_bounded_read_and_no_symlink_follow_in_promote(self):
        sym_dir = os.path.join(self.agents_dir, 'agent-symext')
        os.makedirs(sym_dir, exist_ok=True)
        os.symlink(self.external_file, os.path.join(sym_dir, 'AGENT.md'))
        row_sym = DomainPolicy.make_directory_tsv_row('symext', [('t', 's')], agents_dir=self.agents_dir)
        self.assertEqual(row_sym.split('\t')[3], '-')

        huge_dir = os.path.join(self.agents_dir, 'agent-huge')
        os.makedirs(huge_dir, exist_ok=True)
        with open(os.path.join(huge_dir, 'AGENT.md'), 'w', encoding='utf-8') as f:
            f.write('# Huge\n' + ('x' * 5000) + '\n> **EXTENDS:** agent-dev-base\n')
        row_huge = DomainPolicy.make_directory_tsv_row('huge', [('t', 's')], agents_dir=self.agents_dir)
        self.assertEqual(row_huge.split('\t')[3], '-')

        ok_dir = os.path.join(self.agents_dir, 'agent-okext')
        os.makedirs(ok_dir, exist_ok=True)
        with open(os.path.join(ok_dir, 'AGENT.md'), 'w', encoding='utf-8') as f:
            f.write('# Ok\n> **EXTENDS:** agent-dev-base\n' + ('x' * 5000))
        row_ok = DomainPolicy.make_directory_tsv_row('okext', [('t', 's')], agents_dir=self.agents_dir)
        self.assertEqual(row_ok.split('\t')[3], 'dev-base')


class TestTrimmedRealCoreSimulation(unittest.TestCase):

    POINTER = '- **Catálogo de especialistas & projetos:** ~/.gemini/agents/DIRECTORY.tsv (lido apenas pelo orchestrator).'

    def setUp(self):
        mem_dir = os.path.dirname(MEM_PATH)
        self.real_core = os.path.join(mem_dir, 'CORE.md')
        self.real_tpl = os.path.join(mem_dir, 'CORE.template.md')
        self.real_agents = os.path.join(mem_dir, '..', 'agents')
        if not (os.path.isfile(self.real_core) and os.path.isfile(self.real_tpl) and os.path.isfile(os.path.join(self.real_agents, 'DIRECTORY.tsv'))):
            self.skipTest('Real CORE.md/CORE.template.md/DIRECTORY.tsv absent in clean CI environment')
        self.test_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.test_dir, True)

    @classmethod
    def trim_section3(cls, content):
        out = []
        in_sec = False
        for line in content.splitlines():
            if line.startswith('## '):
                in_sec = line.startswith('## 🧭 3.')
            if in_sec and line.startswith('- **') and not line.startswith('- **`global`**'):
                continue
            if line.startswith('<!-- Especialistas:') or line.startswith('<!-- Projetos:'):
                continue
            out.append(line)
            if in_sec and line.startswith('- **`global`**'):
                out.append(cls.POINTER)
        return '\n'.join(out) + '\n'

    def test_check_core_passes_on_trimmed_core_copy(self):
        with open(self.real_core, encoding='utf-8') as f:
            trimmed = self.trim_section3(f.read())
        with open(self.real_tpl, encoding='utf-8') as f:
            tpl = f.read()
        self.assertIn(self.POINTER, trimmed)
        core_path = os.path.join(self.test_dir, 'CORE.md')
        with open(core_path, 'w', encoding='utf-8') as f:
            f.write(trimmed)
        for tpl_content in (tpl, self.trim_section3(tpl)):
            tpl_path = os.path.join(self.test_dir, 'CORE.template.md')
            with open(tpl_path, 'w', encoding='utf-8') as f:
                f.write(tpl_content)
            db_path = os.path.join(self.test_dir, 'archival.db')
            repo = SqliteMemoryRepository(db_path)
            try:
                controller = MemoryEngineController(repo=repo, clock=UtcClockAdapter(), mem_dir=self.test_dir, db_path=db_path, core_path=core_path, core_template_path=tpl_path, lock_path=os.path.join(self.test_dir, '.core.lock'))
                args = build_parser(controller).parse_args(['check-core', '--json', '--skip-db-check', '--agents-dir', os.path.abspath(self.real_agents)])
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    args.func(args)
            finally:
                repo.close()
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload['status'], 'OK', payload['errors'])
            self.assertEqual(payload['missing_agents'], [])


class TestConcurrencyAndStress(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, 'stress_archival.db')
        init_repo = SqliteMemoryRepository(self.db_path)
        init_repo.initialize([], '2026-01-01T00:00:00Z')
        init_repo.close()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_concurrent_upserts_and_reads(self):

        def worker(idx: int):
            thread_repo = SqliteMemoryRepository(self.db_path)
            clock = UtcClockAdapter()
            ts = clock.now_iso()
            thread_repo.upsert('global', 'fact', f'worker-{idx}', f'Content from worker {idx}', 'stress', 30, ts)
            rec, _ = thread_repo.get_by_topic('global', f'worker-{idx}')
            thread_repo.close()
            return rec is not None
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(worker, i) for i in range(12)]
            results = [f.result() for f in futures]
        self.assertTrue(all(results))
        check_repo = SqliteMemoryRepository(self.db_path)
        ok, msg = check_repo.check_integrity()
        check_repo.close()
        self.assertTrue(ok)
        self.assertEqual(msg, 'ok')
if __name__ == '__main__':
    unittest.main()
