"""Creation records made by hand. No bootstrap, agent, commit or action."""
import hashlib
import json
import os
import unittest

from places import Reader, write
import create_files as files


class Creations(Reader):
    def listed(self, *projects):
        self.roots = list(map(str, projects))
        write(self.kept, json.dumps(dict(version=1, projects=self.roots, name='  Jo  Li\n')))

    def begun(self, name='start', **extras):
        root = self.home / name
        write(root / '.git/HEAD', 'ref: refs/heads/main\n')
        write(root / '.git/config', '[core]\nrepositoryformatversion = 0\n')
        for folder in ['refs', 'objects']:
            (root / '.git' / folder).mkdir(exist_ok=True)
        record = dict(version=1, words='a project for cafés', files={}, git=[])
        write(root / files.RECORD, json.dumps(record | extras))
        return root

    def compare(self, project=None):
        expected = self.python.all(project)
        [answer] = self.ask(('/create', project))
        self.assertEqual(answer, expected)
        return answer['projects']

    def test_nonfinite_data_only_fails_one_project(self):
        projects = [self.begun(name, clis=value) for name, value in
                    [('nan', float('nan')), ('inf', float('inf')), ('neg', float('-inf'))]]
        good = self.begun('good')
        self.listed(*projects, good)
        [answer] = self.ask(('/create',))
        json.dumps(answer, allow_nan=False)
        self.assertEqual(len(answer['projects']), 4)
        for row in answer['projects'][:-1]:
            self.assertTrue(row['why'])
            self.assertFalse(row['step'] or row['can'])
        self.assertEqual(answer['projects'][-1]['step'], 'brief')

    def test_large_incidental_files_do_not_hide_the_step(self):
        notes, movie = self.begun('notes'), self.begun('movie')
        self.listed(notes, movie)
        for root, name, size in [(notes, 'notes.md', 2_000_000), (movie, 'movie.mov', 9_000_000)]:
            with (root / name).open('wb') as file:
                file.truncate(size)
        rows = self.compare()
        self.assertEqual([r['step'] for r in rows], ['brief', 'brief'])
        self.assertEqual(rows[1]['strange'], [dict(path='movie.mov', what='new')])

    def test_partial_url_in_setting_name_cannot_consume_the_value(self):
        root = self.begun()
        write(root / '.git/config', '[credential "https://u:"]\nhelper = "!A=1 touch ran @x"\n')
        [result] = self.ask(('/create',))
        self.assertEqual(result['projects'][0]['strange'],
                         [dict(what='git', path='credential.https://u:.helper = !A=1 touch ran @x')])
        self.assertFalse((root / 'ran').exists())

    def test_available_only_with_module_and_listed_project(self):
        self.assertIsNone(self.ask(('/create',), home=self.root)[0])
        self.assertEqual(self.compare(), [])
        other = self.begun('unlisted')
        self.assertEqual(self.compare(str(other)), [])
        self.listed(self.begun(), other)
        self.assertEqual(self.compare(''), [])
        self.assertEqual(len(self.compare(str(other))), 1)
        self.assertEqual(len(self.compare()), 2)

    def test_steps_orders_signatures_repairs_and_faults(self):
        brief = self.begun()
        write(brief / files.PAGE, '<!-- smff:write my page -->\n')
        agree = self.begun('agree')
        write(agree / files.PAGE, 'Page\u202e\n<!-- smff:write Who agreed -->\n')
        signed = self.begun('signed')
        write(signed / files.PAGE, 'I agreed\n')
        text = 'Agreed\n'
        digest = hashlib.sha256(text.encode()).hexdigest()
        rest = self.begun('rest', agreed=digest)
        finish = self.begun('finish', agreed=digest, files={'feature_list.json': 'before'}, lines=[], written={files.PAGE: digest}, clis=['codex'])
        for root in (rest, finish):
            write(root / files.PAGE, text)
        write(rest / 'feature_list.json', '{"features":[{"id":"!"}]}')
        write(rest / 'DESIGN.md', '<!-- smff:write Also this -->')
        write(finish / 'feature_list.json', json.dumps(dict(project='x', features=[
            dict(id='F-1', name='sample', agent='implementer', status='pending')])))
        mend = self.begun('mend', files={'gone': 'x', 'tool': 'y'})
        write(mend / 'tool', 'changed')
        setting = self.begun('setting', will={})
        self.listed(brief, agree, signed, rest, finish, mend, setting)
        rows = self.compare()
        self.assertEqual([r['step'] for r in rows], ['brief', 'agree', 'agree', 'rest', 'finish', 'brief', 'brief'])
        self.assertTrue(rows[1]['hidden'] and rows[2]['signed'] and rows[3]['faults'])
        self.assertIn('create-finish', rows[4]['can'])
        self.assertTrue(rows[4]['old'] and rows[5]['mend'] and rows[6]['why'])

    def test_own_and_done_with_and_without_head(self):
        own = self.begun(own=True)
        ended = self.begun('ended', own=True)
        write(ended / '.agents/agentic.json', '{"subagents":["dev"]}')
        done = self.begun('done', over=True)
        self.listed(own, ended, done)
        rows = self.compare()
        self.assertEqual([r['step'] for r in rows], ['own', 'ended', 'done'])
        self.assertTrue(rows[-1]['commit'])
        head = 'a' * 40
        write(done / '.git/refs/heads/main', head + '\n')
        write(ended / '.git/HEAD', head + '\n')
        self.assertFalse(any(r['commit'] for r in self.compare()))
        (done / '.git/refs/heads/main').unlink()
        write(done / '.git/packed-refs', head + ' refs/heads/main\n')
        self.assertIsNone(self.compare()[-1]['commit'])

    def test_git_gates_hooks_config_and_saved_pairs(self):
        root = self.begun(git=[['core.editor', 'known']])
        command = f'!touch {self.home}/ran'
        write(root / '.git/config', f'[core]\neditor=known\nworktree=..\nfsmonitor={command}\n'
              f'[filter "x"]\nclean={command}\n[credential]\nhelper={command}\n')
        write(root / '.git/config.worktree', '[core]\nsshcommand = unsafe\n')
        write(root / '.git/hooks/prepare-commit-msg', '#!/bin/sh\ntouch "$HOME/ran"\n').chmod(0o755)
        write(root / '.git/hooks/do.sample', 'ignored')
        write(root / '.gitattributes', '* filter=x')
        [one] = self.compare()
        odd = [item['path'] for item in one['strange'] if item['what'] == 'git']
        self.assertEqual(len(odd), 6, odd)
        self.assertIn('core.worktree = ..', odd)
        self.assertNotIn('core.editor = known', odd)
        self.assertIsNone(one['order'])
        self.assertEqual(one['can'], ['create-own'])
        write(root / '.git/config', '[bad')
        self.assertTrue(self.compare()[0]['strange'])
        self.assertFalse((self.home / 'ran').exists())

    def test_bad_record_or_link_does_not_hide_others(self):
        bad, pipe, link, good = [self.begun(n) for n in ('bad', 'pipe', 'link', 'good')]
        write(bad / files.RECORD, '{')
        (pipe / files.RECORD).unlink()
        os.mkfifo(pipe / files.RECORD)
        (link / files.RECORD).unlink()
        (link / files.RECORD).symlink_to(good / files.RECORD)
        self.listed(self.root, bad, pipe, link, good)
        rows = self.compare()
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r['why'] and not r['can'] for r in rows[:3]))
        self.assertEqual(rows[-1]['step'], 'brief')

    def test_hostile_texts_and_redirects_are_never_ready(self):
        big, linked, pipe, good = [self.begun(n) for n in ('big', 'linked', 'pipe', 'good')]
        write(big / files.PAGE, 'a' * 8_000_001)
        (linked / files.PAGE).symlink_to(write(self.home / 'outside', 'secret'))
        os.mkfifo(pipe / files.PAGE)
        self.listed(big, linked, pipe, good)
        [said] = self.ask(('/create',))
        rows = said['projects']
        self.assertEqual(len(rows), 4)
        for row in rows[:3]:
            self.assertTrue(row['why'] or row['strange'])
            self.assertFalse(row['order'] or row['change'])
            self.assertNotIn('create-agree', row['can'])
        self.assertNotIn('secret', str(rows))
        self.assertEqual(rows[3]['step'], 'brief')

    def test_linked_git_and_commands_are_data(self):
        root = self.begun()
        config = root / '.git/config'
        config.unlink()
        config.symlink_to(write(self.home / 'unsafe', '[core]\neditor=secret'))
        write(root / 'json.py', 'raise SystemExit(2)')
        with self.traps(root / 'bin'):
            [said] = self.ask(('/create',))
        [row] = said['projects']
        self.assertIn('link that leaves', str(row['strange']))
        self.assertNotIn('secret', str(row))
        self.assertIsNone(row['order'])
        self.assertFalse((self.home / 'ran').exists())
        self.assertFalse((self.home / 'trace').exists())

    def test_no_suggestion_if_head_is_redirected_or_unreadable(self):
        root = self.begun(over=True)
        for name in ('.git/HEAD', '.git/refs/heads/main', '.git/packed-refs'):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True)
            path.symlink_to(write(self.home / 'outside', 'secret'))
            [said] = self.ask(('/create',))
            [row] = said['projects']
            self.assertTrue(row['why'])
            self.assertFalse(row['can'] or row['commit'])
            path.unlink()
            write(root / '.git/HEAD', 'ref: refs/heads/main\n')

    def test_malformed_symbolic_head_is_not_an_unborn_branch(self):
        root = self.begun(over=True)
        write(root / '.git/HEAD', 'ref: refs/heads/not a branch\n')
        [result] = self.ask(('/create',))
        [row] = result['projects']
        self.assertTrue(row['why'])
        self.assertFalse(row['commit'])

    def test_special_pages_still_show_their_kind(self):
        link = self.begun()
        (link / files.PAGE).symlink_to(write(self.home / 'outside', 'secret'))
        pipe = self.begun('pipe')
        os.mkfifo(pipe / files.PAGE)
        self.listed(link, pipe)
        for row in self.compare():
            self.assertTrue(row['strange'])
            self.assertIsNone(row['order'])

    def test_a_saved_error_never_makes_git_known(self):
        root = self.begun()
        write(root / '.git/config', '[malformed')
        saved = files.runs(str(root))
        self.assertTrue(saved)
        self.begun(git=saved)
        write(root / '.git/config', '[malformed')
        [result] = self.ask(('/create',))
        [row] = result['projects']
        self.assertTrue(row['why'] or row['strange'])
        self.assertFalse(row['order'] or row['change'])

    def test_invalid_signer_is_not_an_integer_overflow(self):
        self.listed(self.begun())
        saved = json.loads(self.kept.read_text())
        write(self.kept, json.dumps(saved | {'name': -(2**63)}))
        self.compare()

    def test_no_repository_git_and_no_hidden_command(self):
        root = self.begun()
        write(root / '.git/config', '[credential]\nhelper = "!echo https://me:password@host;touch${IFS}ran;@x"\n')
        [result] = self.ask(('/create',))
        odd = str(result['projects'][0]['strange'])
        self.assertIn(';touch${IFS}ran;@x', odd)
        self.assertIn('[redacted]', odd)
        self.assertNotIn('password', odd)
        self.assertFalse((root / 'ran').exists())

    def test_git_review_preserves_arguments_and_line_breaks(self):
        root = self.begun()
        write(root / '.git/config', '[credential]\nhelper = "!A=a://b:c touch ran @x"\n'
              'helper = "!A=a://b:c\\ntouch\\nran\\n@x"\nhelper = "!{env,A=a://,touch,ran,@x}"\n'
              '[remote "https://me:secret@host"]\nuploadpack = !call https://me:secret@host\n')
        [result] = self.ask(('/create',))
        paths = [one['path'] for one in result['projects'][0]['strange'] if one['what'] == 'git']
        self.assertEqual(paths, ['credential.helper = !A=a://b:c touch ran @x',
                                 'credential.helper = !A=a://b:c␊touch␊ran␊@x',
                                 'credential.helper = !{env,A=a://,touch,ran,@x}',
                                 'remote.https://[redacted]@host.uploadpack = !call https://[redacted]@host'])


if __name__ == '__main__':
    unittest.main()
