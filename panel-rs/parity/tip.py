"""Read-only /tip parity with controlled refs and commit descriptions."""
import fcntl
import os
import unittest
from unittest.mock import Mock

from opened import Project, START, ago, write
from queries import query
import panel_decide


COMMIT = 'd' * 40


class TipTests(Project):
    def setUp(self):
        super().setUp()
        self.verify = self.root / panel_decide.VERIFY
        self.verify.write_text("raise RuntimeError('never run')\n'--start' '--fresh'")
        self.queue = self.place / 'queue.json'
        self.results = self.place / 'verified.json'
        projects = Mock()
        projects.listed.return_value = [str(self.root)]
        self.decisions = panel_decide.Decisions(projects, None)

    def branch(self, name='main'):
        # Git still discovers the repository and worktrees. No commits are made.
        git = self.home / 'git'
        script = git.read_text()
        answers = '''case " $* " in
    *" for-each-ref "*) echo "$TIP_COMMIT $TIP_BRANCH"; exit 0 ;;
    *" log -1 --format=%ct %s $TIP_COMMIT "*) echo "1735689600  A    subject"; exit 0 ;;
esac
'''
        os.environ.update(TIP_COMMIT=COMMIT, TIP_BRANCH=name)
        git.write_text(script.replace('exec ', answers + 'exec '))

    def check(self, why=None, state=None, result=None):
        expected = self.decisions.main(str(self.root))
        self.assertEqual((expected['why'], expected['state'], (expected['result'] or {}).get('result')), (why, state, result), expected)
        self.assertEqual(query(self.root, 'tip', self.root), expected)
        return expected

    def test_project_and_tool(self):
        self.assertIsNone(query(self.root, 'tip'))
        self.assertIsNone(query(self.root, 'tip', self.home))
        self.check('main')
        for option in ('--start', '--fresh'):
            self.verify.write_text(repr(option))
            self.check('old')
        self.verify.unlink()
        self.verify.symlink_to(write(self.home / 'outside', "'--start' '--fresh'"))
        self.check('old')
        self.verify.unlink()
        self.check('factory')
        (self.root / '.agents/agentic.json').unlink()
        self.check('tool')

    def test_queue_and_results(self):
        self.branch('master')
        tip = self.check()
        self.assertEqual(tip['text'], 'A subject')
        write(self.queue, [None, dict(commit='other')])
        self.check()
        write(self.queue, [dict(commit=COMMIT)])
        self.check(state='left')
        with (self.place / 'drain.lock').open('w') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            self.check(state='queued')
            write(self.results, {COMMIT: dict(result='unknown')})
            self.check(state='queued')
            write(self.results, {COMMIT: dict(result='pass', finished=START, log='a\nb')})
            self.check(result='pass')
            with (self.place / 'tree.lock').open('w') as tree:
                fcntl.flock(tree, fcntl.LOCK_EX)
                self.check(state='running', result='pass')

    def test_result_and_repetition(self):
        self.branch()
        self.event('verification started', 40, run='other', pid=77, since=START, commit='a' * 40)
        self.check()
        self.event('verification started', 20, run='this', pid=77, since=START, commit=COMMIT)
        self.check(state='running')
        for seconds, state in ((30, 'running'), (10, None)):
            write(self.results, {COMMIT: dict(result='fail', started=ago(seconds), finished=ago(1), log='x'*1200)})
            self.check(state=state, result='fail')

    def test_broken_files_in_read_order(self):
        self.branch()
        self.results.write_text('{')
        os.mkfifo(self.queue)
        self.assertEqual(self.check('main')['said'], 'it is not a file')
        self.queue.unlink()
        self.assertEqual(self.check('main')['said'], 'it is not valid JSON')
        self.results.unlink()
        self.results.symlink_to(write(self.home / 'outside', {COMMIT: dict(result='pass')}))
        self.check('main')

    def test_numeric_log(self):
        self.branch()
        for value in (23, -(2**63)):
            write(self.results, {COMMIT: dict(result='pass', log=value)})
            self.check(result='pass')


if __name__ == '__main__':
    unittest.main()
