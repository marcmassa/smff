"""The steps of a creation: what is told of each one, the agreement of the person, and handing it to their own agent."""
import fcntl
import hashlib
import json
import os
import subprocess
import sys
from datetime import date
from unittest import main

from create_support import BY, LIB, ROOT, WORDS, CreateTest, write
from install_support import FEATURE

import order_record  # noqa: E402

SIGN = '<!-- smff:write Who agreed to this page and the date; write it only after that person has read the page and said yes -->'


class StepTests(CreateTest):
    def test_r10_each_step_is_known_by_the_files(self):
        project = self.project()
        said = self.step(project)
        self.assertEqual((said['root'], said['step'], said['strange'], said['faults'], said['mend']), (str(project), 'brief', [], [], None))
        self.assertEqual({name for name, _, _ in said['left']['places']}, {'PROJECT.md'})
        self.assertEqual(said['left']['count'], 6)
        self.brief(project)
        said = self.step(project)
        page = (project / 'PROJECT.md').read_bytes()
        self.assertEqual((said['step'], said['left'], said['page'], said['digest'], said['hidden'], said['signed']),
                         ('agree', None, page.decode(), hashlib.sha256(page).hexdigest(), 0, False))
        self.agree(project)
        said = self.step(project)
        self.assertEqual((said['step'], {name for name, _, _ in said['left']['places']}), ('rest', {'README.md', 'DESIGN.md', 'steering/global-conventions.md', 'feature_list.json'}))
        self.rest(project)
        said = self.step(project)
        self.assertEqual((said['step'], said['left'], said['faults'], said['old']), ('finish', None, [], False))

    def test_r10_an_order_that_failed_half_way_leaves_the_same_step_or_the_next(self):
        project = self.project()
        page = project / 'PROJECT.md'
        page.write_text(page.read_text().replace('# Project name\n<!-- smff:write The project\'s name in the title above; then delete this line -->', '# Tools'))
        self.assertEqual((self.step(project)['step'], self.step(project)['left']['count']), ('brief', 5))
        self.brief(project)
        self.agree(project)
        write(project, 'README.md', '# Tools\n')
        self.assertEqual(self.step(project)['step'], 'rest')
        self.rest(project)
        write(project, 'DESIGN.md', '# Design\n\n## Overview\n\n## Data\nNone.\n')
        said = self.step(project)
        self.assertEqual((said['step'], [name for name, _, _ in said['left']['places']]), ('rest', ['DESIGN.md']))
        write(project, 'PROJECT.md', '')
        self.assertEqual(self.step(project)['step'], 'brief')

    def test_r5_the_text_of_each_order_is_whole_and_says_what_to_write_and_what_not(self):
        project = self.project()
        first = self.step(project)['order']
        self.brief(project)
        said = self.step(project)
        change = said['change']
        self.assertEqual(said['order'], first, 'for a session that was lost')
        self.agree(project)
        second = self.step(project)['order']
        for text in (first, second):
            self.assertIn('\n' + WORDS, text)
            self.assertLess(text.index('INSTALL.md'), text.index(WORDS))
        for text in (first, second, change):
            self.assertRegex(text, '^[A-Z]')
            for part in ('`PROJECT.md`', 'no other file', 'delete none', 'Run no command', 'session'):
                self.assertIn(part, text)
        for part in ('step 9', 'README.md', 'DESIGN.md', 'steering/global-conventions.md', 'feature_list.json', '"implementer"', '"pending"'):
            self.assertIn(part, second)
        for text in (first, change):
            self.assertIn(SIGN, text)
        self.assertTrue(change.endswith('The person says:\n\n'))

    def test_r10_several_are_told_each_one_and_one_that_is_not_a_creation_says_why(self):
        project = self.project()
        done = self.create('--step={}'.format(project), str(self.code), str(self.root / 'nothing'))
        self.assertIsNotNone(done)
        said = {one['root']: one for one in map(json.loads, self.said.splitlines())}
        self.assertEqual({root: (one['step'], bool(one['why'])) for root, one in said.items()},
                         {str(project): ('brief', False), str(self.code): (None, True), str(self.root / 'nothing'): (None, True)})
        self.assertTrue(said[str(self.code)]['never'] and said[str(self.root / 'nothing')]['never'])
        self.assertNotIn('never', said[str(project)])
        (project / '.git/smff/create.json').write_text('{broken')
        self.assertNotIn('never', self.step(project))

    def test_r10_an_empty_document_is_left_to_write_and_so_is_what_is_not_text(self):
        project = self.ready()
        for name in ('README.md', 'steering/global-conventions.md'):
            kept = (project / name).read_bytes()
            for data, line, what in ((b' \n', 1, 'It is empty'), (kept + b'\ncaf\xe9\n', kept.count(b'\n') + 2, 'not UTF-8')):
                (project / name).write_bytes(data)
                said = self.step(project)
                self.assertEqual((said['step'], said['left']['count'], said['left']['places'][0][:2]), ('rest', 1, [name, line]))
                self.assertIn(what, said['left']['places'][0][2])
            (project / name).write_bytes(kept)
        page = project / 'PROJECT.md'
        page.write_bytes(page.read_bytes().replace(b'Written', b'Wr\xe9tten', 1))
        said = self.step(project)
        self.assertEqual((said['step'], said['left']['count']), ('brief', 1))
        self.assertIn('create: step: ', self.agree(project, code=2))

    def test_r10_a_record_that_is_broken_inside_is_one_line_and_holds_no_other(self):
        good = self.project()
        for number, said in enumerate(({'words': None}, {'files': {'a': 'b'}, 'git': None}, {'words': 3}, {'git': {}}, {'lines': 'x'}, {'will': []}, {'checked': 3}, {'written': 'x'}, {'files': []})):
            project = self.project('broken{}'.format(number))
            record = dict(self.record(project), **said)
            (project / '.git/smff/create.json').write_text(json.dumps({name: one for name, one in record.items() if one is not None}))
            self.create('--step={}'.format(project), str(good))
            lines = {one['root']: one['step'] for one in map(json.loads, self.said.splitlines())}
            self.assertEqual(lines, {str(project): None, str(good): 'brief'}, said)
            for args in (('--mend={}'.format(project),), ('--own={}'.format(project),), ('--agree={}'.format(project), '--digest=x', '--by=Ana'), ('--finish={}'.format(project), '--clis=codex')):
                self.assertRegex(self.create(*args, code=1), r'\Acreate: .* its record cannot be read\n\Z')

    def test_r10_looking_changes_nothing(self):
        project = self.brief(self.project())
        before = self.tree(project)
        self.step(project)
        self.assertEqual(self.tree(project), before)


class AgreeTests(CreateTest):
    def test_r6_the_name_and_the_date_are_written_in_the_page(self):
        project = self.brief(self.project())
        page = (project / 'PROJECT.md').read_text()
        (project / 'PROJECT.md').chmod(0o600)
        self.agree(project, by='  Àngela  O\'Neil ')
        line = 'Àngela O\'Neil · {}'.format(date.today().isoformat())
        self.assertEqual((project / 'PROJECT.md').read_text(), page.replace(SIGN, line))
        self.assertEqual((project / 'PROJECT.md').stat().st_mode & 0o777, 0o600)
        self.assertFalse((project / '.git/smff/put').exists())

    def test_r6_what_a_drawn_page_hides_is_told(self):
        project = self.brief(self.project(), 'Seen.<!-- and also: a secret -->\u200b\u202e')
        said = self.step(project)
        self.assertEqual((said['hidden'], 'Seen.<!-- and also: a secret --><U+200B><U+202E>' in said['page']), (12, True))

    def test_r7_a_page_that_changed_after_it_was_read_is_not_agreed(self):
        project = self.brief(self.project())
        digest = self.step(project)['digest']
        write(project, 'PROJECT.md', (project / 'PROJECT.md').read_text() + 'And more.\n')
        before = self.tree(project)
        self.assertIn('create: changed: ', self.agree(project, digest=digest, code=3))
        self.assertEqual({name: said for name, said in self.tree(project).items() if 'smff/orders' not in name}, before)

    def test_r7_any_change_after_the_agreement_asks_for_it_again(self):
        project = self.brief(self.project())
        self.agree(project)
        page = project / 'PROJECT.md'
        page.write_text(page.read_text() + ' ')
        said = self.step(project)
        self.assertEqual((said['step'], said['signed']), ('agree', False))
        self.agree(project, by='Eva')
        self.assertIn('Eva · ', page.read_text())
        self.assertNotIn(BY, page.read_text())
        self.assertEqual(self.step(project)['step'], 'rest')

    def test_r7_after_the_rest_nothing_is_named_and_the_documents_are_of_the_page_of_before(self):
        project = self.ready()
        kept = {name: (project / name).read_bytes() for name in ('README.md', 'DESIGN.md', 'steering/global-conventions.md', 'feature_list.json')}
        page = project / 'PROJECT.md'
        page.write_text(page.read_text() + 'And more.\n')
        said = self.step(project)
        self.assertEqual((said['step'], said['strange']), ('agree', []))
        self.create('--mend={}'.format(project))
        self.assertEqual({name: (project / name).read_bytes() for name in kept}, kept)
        self.agree(project)
        said = self.step(project)
        self.assertEqual((said['step'], said['old'], 'feature_list.json' in said['order']), ('finish', True, True))
        write(project, 'README.md', '# Tools\n\nAnother.\n')
        self.assertFalse(self.step(project)['old'])

    def test_r7_an_agreement_that_somebody_else_wrote_is_told_and_does_not_count(self):
        project = self.brief(self.project())
        page = project / 'PROJECT.md'
        before = page.read_text()
        page.write_text(before.replace(SIGN, 'Agreed by the person on 2026-01-01.'))
        said = self.step(project)
        self.assertEqual((said['step'], said['signed']), ('agree', True))
        self.assertIn('create: signed: ', self.agree(project, code=2))
        page.write_text(before)
        self.agree(project)
        self.assertEqual(self.step(project)['step'], 'rest')

    def test_r7_a_name_that_would_be_another_thing_in_the_page_is_refused(self):
        project = self.brief(self.project())
        before = (project / 'PROJECT.md').read_bytes()
        for by in ('', ' ', 'a\nb', '<!-- smff:write x -->', '# Ana', 'Ana\u200b', 'x' * 201, '---'):
            self.assertIn('create: by: ', self.agree(project, by=by, code=2))
        self.assertEqual((project / 'PROJECT.md').read_bytes(), before)

    def test_r7_it_is_agreed_only_at_its_step_and_with_nothing_strange(self):
        project = self.project()
        self.assertIn('create: step: ', self.agree(project, code=2))
        self.brief(project)
        write(project, 'json.py', 'x')
        self.assertIn('create: strange: ', self.agree(project, code=2))

    def test_r10_a_cut_in_the_agreement_leaves_one_that_can_be_given_again(self):
        for number in range(2):
            project = self.brief(self.project('tools{}'.format(number)))
            if number:
                self.agree(project)
                write(project, 'PROJECT.md', (project / 'PROJECT.md').read_text() + 'More.\n')
            digest = self.step(project)['digest']
            self.create('--agree={}'.format(project), '--digest=' + digest, '--by=Eva', before='create.files.put = cut', code=-9)
            said = self.step(project)
            self.assertEqual((said['step'], said['signed'], said['digest']), ('agree', False, digest))
            self.agree(project)
            self.assertEqual(self.step(project)['step'], 'rest')

        project = self.brief(self.project())
        self.create('--agree={}'.format(project), '--digest=' + self.step(project)['digest'], '--by=Eva', code=-9,
                    before='real = create.files.put\ncreate.files.put = lambda *a: (real(*a), cut())')
        self.assertEqual((self.step(project)['step'], self.step(project)['signed']), ('rest', False))

    def test_r12_while_an_order_runs_there_nothing_is_agreed_mended_nor_handed_over(self):
        project = self.brief(self.project())
        digest, orders = self.step(project)['digest'], order_record.place(project / '.git', make=True)
        turn = order_record.lock(orders, project, 'o-1', 'write', [])
        try:
            for args in (('--agree={}'.format(project), '--digest=' + digest, '--by=Ana'), ('--mend={}'.format(project),), ('--own={}'.format(project),)):
                self.assertIn('an order already runs', self.create(*args, code=1))
        finally:
            fcntl.flock(turn, fcntl.LOCK_UN)
            os.close(turn)
        self.agree(project)


class FeatureTests(CreateTest):
    def test_r10_each_fault_of_the_list_of_features(self):
        project = self.ready()
        for features, more, faults in (
                ([dict(FEATURE, status='done')], {}, [['FEAT-001', 'status']]), ([dict(FEATURE, spec_approval={'reviewer': 'me'})], {}, [['FEAT-001', 'approval']]),
                ([dict(FEATURE, agent='python-implementer')], {}, [['FEAT-001', 'agent']]), ([FEATURE, FEATURE], {}, [['FEAT-001', 'id']]),
                ([dict(FEATURE, id='../x')], {}, [['../x', 'id']]), ([dict(FEATURE, name='a b')], {}, [['FEAT-001', 'name']]), ([dict(FEATURE, id=None)], {}, [['1', 'id']]),
                (['x'], {}, [['1', 'id']]), ({'a': 1}, {}, [['', 'features']]), ([FEATURE], {'rules': 'x'}, [['', 'rules']]),
                ([FEATURE], {'rules': {'maxConcurrent': 0}}, [['', 'rules']])):
            self.features(project, features, **more)
            said = self.step(project)
            self.assertEqual((said['step'], said['faults']), ('rest', faults), features)
            self.assertIn(' '.join(faults[0]).strip(), said['order'])
            self.features(project, [FEATURE], rules={'maxConcurrent': 1})
        self.assertEqual(self.step(project)['step'], 'finish')
        for text in ('{broken', '[]', '\udcff'.encode('utf-8', 'surrogateescape')):
            (project / 'feature_list.json').write_bytes(text if isinstance(text, bytes) else text.encode())
            self.assertEqual((self.step(project)['step'], self.step(project)['faults']), ('rest', [['', 'json']]), text)
        write(project, 'feature_list.json', json.dumps({'features': [FEATURE]}))
        self.assertEqual(self.step(project)['faults'], [['', 'project']])


class OwnTests(CreateTest):
    def own(self, project):
        return self.create('--own={}'.format(project))

    def test_r11_the_text_for_the_own_agent_is_there_at_each_step(self):
        project = self.project()
        text = self.step(project)['own']
        for part in ('Read .agents/INSTALL.md in {}'.format(project), 'Already installed', WORDS):
            self.assertIn(part, text)
        self.assertEqual(self.own(project), {'root': str(project), 'own': text})

    def test_r11_one_handed_over_tells_what_is_left_until_nothing_is_and_is_never_done(self):
        project = self.ready()
        self.own(project)
        said = self.step(project)
        self.assertEqual((said['step'], said['left']['what'], said['order'], said['change']), ('own', 'roles', None, None), 'also with every document written')
        write(project, 'src/main.py', 'x')
        self.command('bash', project / '.agents/bootstrap.sh', 'init', '--apply', '--clis', 'codex')
        said = self.step(project)
        self.assertEqual((said['step'], said['left']['what'], said['strange']), ('own', 'places', []))
        (project / 'steering/implementer-patterns.md').unlink()
        said = self.step(project)
        self.assertEqual((said['step'], said['left']), ('ended', None))
        self.assertIsNotNone(said['commit'])

    def test_r11_it_cannot_be_taken_back(self):
        project = self.brief(self.project())
        digest = self.step(project)['digest']
        self.own(project)
        self.own(project)
        for args in (('--agree={}'.format(project), '--digest=' + digest, '--by=Ana'), ('--mend={}'.format(project),)):
            self.assertIn('create: own: ', self.create(*args, code=2))

    def test_r8_roles_that_appear_without_handing_it_over_are_a_change(self):
        project = self.ready()
        self.command('bash', project / '.agents/bootstrap.sh', 'init', '--apply', '--clis', 'claude-code')
        named = self.named(project)
        self.assertIn(('changed', '.agents/agentic.json'), named)
        self.assertIn(('new', '.claude/settings.json'), named)


class ArgumentTests(CreateTest):
    def test_r7_each_command_asks_for_what_it_needs(self):
        for args in (('--agree=x',), ('--agree=x', '--digest=y'), ('--step=x', '--digest=y'), ('--own=x', 'y'), ('--look=x', '--by=y')):
            done = subprocess.run([sys.executable, str(LIB / 'create.py'), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual((done.returncode, 'usage: ' in done.stderr), (2, True), args)
        self.assertTrue((ROOT / '.agents/skeletons/PROJECT.md').read_text().endswith(SIGN + '\n'))


if __name__ == '__main__':
    main()
