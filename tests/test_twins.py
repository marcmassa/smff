"""FEAT-023 R3. Every planted difference must fail for the right reason."""
import json
import os
from pathlib import Path
import re
import signal
import sys
import tempfile
import time
import unittest

import twins
from twins import Failure, check, projects
from twins.checks import OnAgent, Projects, Requirements

HERE = Path(__file__).resolve().parent / 'twins'
EXAMPLE = HERE / 'cases/copy.json'
ANSWERS = HERE / 'answers/copy.json'


def python(source):
    return [sys.executable, '-B', '-c', 'from pathlib import Path as P; import os,sys; ' + source]


def script(source):
    return ['/bin/sh', '-ec', source, 'program']


COPY = python('data=sys.stdin.buffer.read(); P("a.txt").write_bytes(data); sys.stdout.buffer.write(data)')
TEE = script('tee a.txt')
# A list checked here must actually run. After a switch the Python prefix is None.
COMMANDS = {'copy': (COPY, TEE)}


def plan(project='no-git', *, git=False, **first):
    cases = [dict(name=kind, kind=kind, project=fixture) for kind, fixture in
             [('normal', project), ('broken', 'empty'), ('hostile', 'link')]]
    cases[0].update(first)
    if git and project != 'runs':
        cases.append(dict(name='project-filter', kind='normal', project='runs', normalize=first.get('normalize', [])))
    return dict(command='ask', git=git, cases=cases)


def rule(field, value, **context):
    return dict(field=field, value=value, reason='Each test process has its own ' + value, **context)


class Lists(unittest.TestCase):
    def test_r3_every_list_in_the_suite(self):
        paths = {path.stem: path for path in (HERE / 'cases').glob('*.json')}
        self.assertEqual(paths.keys(), COMMANDS.keys() | {'on-agent'}, 'register both commands for every case list')
        for name, path in paths.items():
            with self.subTest(path=path):
                data = twins.read(path)
                self.assertEqual(name, data['command'])
                book = HERE / 'answers' / path.name
                if name == 'on-agent':
                    from twins import on_agent
                    on_agent.check(data, 'replay', book)
                    continue
                left, right = COMMANDS[name]
                if left is None:
                    check(data, rust=right, mode='replay', answers=book)
                elif book.exists():
                    check(data, python=left, rust=right, mode='verify', answers=book)
                else:
                    check(data, python=left, rust=right)

    def test_r3_each_kind_is_required_before_either_command(self):
        for kind in sorted(twins.KINDS):
            data = plan()
            data['cases'] = [case for case in data['cases'] if case['kind'] != kind]
            with self.subTest(kind=kind), self.assertRaisesRegex(Failure, 'missing cases: ' + kind):
                check(data, python=['not-a-command'], rust=['not-a-command'])
        for bad in (dict(name='broken'), dict(kind='odd'), dict(project='typo'), dict(args='--abc'),
                    dict(ignore=['stdout']), dict(accept=[dict(field='stdout', reason='whatever')])):
            with self.subTest(bad=bad), self.assertRaises(Failure):
                twins.validate(plan(**bad))

    def test_r3_reasons_are_required(self):
        for key in ('accept', 'normalize'):
            for reason in ({}, {'reason': ' \n'}, {'reason': 1}):
                with self.subTest(key=key, reason=reason), self.assertRaisesRegex(Failure, 'reason'):
                    twins.validate(plan(**{key: [dict(field='stdout', **reason)]}))

    def test_r3_only_the_exact_observed_pair_in_this_case(self):
        allowed = dict(field='stdout', python='old', rust='new', reason='The program uses the new spelling')
        data = plan(args=['first'], accept=[allowed])
        left = python('sys.stdout.write("old" if sys.argv[1:] else "")')
        right = script('if test "$#" = 1; then printf new; fi')
        check(data, python=left, rust=right)
        for expected, other in [('stale', left), ('changed', script('printf newer')),
                                ('stderr', script('printf new; echo extra >&2')),
                                ('broken.*comparison', script('printf new'))]:
            with self.subTest(expected=expected), self.assertRaisesRegex(Failure, expected):
                check(data, python=left, rust=other)
        allowed['python'] = 'older'
        with self.assertRaisesRegex(Failure, 'changed'):
            check(data, python=left, rust=right)


class Differences(unittest.TestCase):
    def planted(self, field, right, left=':', project='no-git', **options):
        with self.assertRaisesRegex(Failure, r'(?s)normal / comparison: .*' + re.escape(field)):
            check(plan(project, **options), python=script(left), rust=script(right))

    def test_r3_exit_streams_and_every_byte(self):
        self.planted('exit', 'exit 3', 'exit 2')
        self.planted('stdout', r"printf 'a\377\000\n'", r"printf 'a\376\000\n'")
        self.planted('stderr', r"printf 'bad\r\n' >&2", r"printf 'bad\n' >&2")
        self.planted('stdout', 'printf "%s//a" "$PWD"', 'printf "%s/a" "$PWD"',
                     normalize=[rule('stdout', 'root')])

    def test_r3_tree_home_rights_and_links(self):
        for field, right, left in [
            ('file:project/a.txt', 'echo b >a.txt', ':'),
            ('file:project/a.txt', 'rm a.txt', ':'),
            ('file:project/.hidden', r"printf '\000\377' >.hidden", r"printf '\000\376' >.hidden"),
            ('type:project/empty', 'mkdir empty', ':'),
            ('mode:project/a.txt', 'chmod 600 a.txt', ':'),
            ('mode:project/.agents', 'chmod 700 .agents', ':'),
            ('link:project/link', 'ln -s ./missing link', 'ln -s missing link'),
            ('link:project/d', 'ln -s .agents d', 'mkdir d'),
            ('hardlink:project/a.txt', 'ln a.txt same', 'cp a.txt same'),
            ('type:project/pipe', 'mkfifo pipe', 'touch pipe'),
            ('file:home/.state', 'printf x >"$HOME/.state"', ':'),
            ('file:tmp/left', 'touch "$TMPDIR/left"', ':'),
        ]:
            with self.subTest(field=field, right=right):
                self.planted(field, right, left)
        self.planted('file:outside/list.json', 'echo x >feature_list.json', project='link')

    def test_r3_git_even_with_the_same_working_files(self):
        for field, right in [
            ('HEAD', 'git symbolic-ref HEAD refs/heads/other'),
            ('refs/heads/other', 'git branch other'),
            ('index', 'git update-index --assume-unchanged a.txt'),
            ('config', 'git config test.value changed'),
            ('objects/', 'echo new | git hash-object -w --stdin'),
            ('smff/event', 'mkdir .git/smff; echo x >.git/smff/event'),
        ]:
            with self.subTest(field=field):
                self.planted('file:project/.git/' + field, right, project='normal', git=True)

    def test_r3_index_stat_needs_its_own_rule_and_keeps_staging(self):
        stage = 'if test -d .git; then git add a.txt; fi'
        self.planted('file:project/.git/index', stage, stage, 'normal', git=True)
        options = dict(git=True, normalize=[rule('file:project/.git/index', 'index-stat')])
        check(plan('normal', **options), python=script(stage), rust=script(stage), timeout=3)
        for command in ('git update-index --chmod=+x a.txt', 'git update-index --skip-worktree a.txt',
                        'git update-index --cacheinfo 100644,$(git rev-parse HEAD:feature_list.json),a.txt'):
            with self.subTest(command=command):
                self.planted('file:project/.git/index', command, stage, 'normal', **options)
        with self.assertRaisesRegex(Failure, 'invalid or unsupported Git index'):
            check(plan('normal', **options), python=script('echo bad >.git/index'), rust=script(':'))

    def test_r3_index_stat_where_each_project_has_its_index(self):
        # The first `add` also looks into the submodule and writes its index. The second takes a file as new as that index for
        # changed, and forgets the tree that the index had kept: without a time by hand, that is a matter of the second.
        timed = 'if test -e .git; then test ! -d child || touch -t {} child/a.txt; git add -A; test ! -d child || git -C child add -A; fi'
        refresh, newer = timed.format('202501010000'), timed.format('203501010000')
        for kind, fields in (('linked-root', ['real project/.git/index']), ('worktree', ['main/.git/worktrees/project/index']),
                             ('submodule', ['project/.git/index', 'project/child/.git/index'])):
            with self.subTest(kind=kind):
                projects.need(kind)
                self.planted('file:' + fields[-1], refresh, refresh, kind, git=True)
                data = plan(kind, git=True, normalize=[rule('file:' + field, 'index-stat') for field in fields])
                data['cases'][-1]['normalize'] = [rule('file:project/.git/index', 'index-stat')]
                check(data, python=script(refresh), rust=script(refresh))
        # `data` is that of the submodule. What the index keeps, and not only its times, is still compared.
        for right in (newer, refresh + '; test ! -d child || git -C child update-index --chmod=+x a.txt'):
            with self.subTest(right=right):
                self.planted('file:project/child/.git/index', right, refresh, 'submodule', git=True, normalize=data['cases'][0]['normalize'])

    def test_r3_project_configuration_is_live_only_for_the_command(self):
        self.planted('file:ran', 'git hash-object --path=a.txt a.txt >/dev/null', project='runs', git=True)
        self.planted('stdout', 'git -c filter.test.clean=cat status --porcelain', 'git status --porcelain',
                     project='runs', git=True)

    def test_r3_same_args_stdin_git_and_private_homes(self):
        data = plan('git-names', args=['a b', '$x', '//', ''], stdin='hello\x00\udcff')
        left = python('home=P.home(); assert not (home/"made").exists(); (home/"made").touch(); '
                      'sys.stdout.buffer.write(b"".join(os.fsencode(x) for x in sys.argv[1:]) + sys.stdin.buffer.read())')
        right = script('test ! -e "$HOME/made"; touch "$HOME/made"; printf %s "$@"; cat')
        check(data, python=left, rust=right)


class Rules(unittest.TestCase):
    def test_r3_only_declared_bytes_of_declared_fields(self):
        make = ('print("pid=",os.getpid(),sep=""); print("at=2026-12-28T01:02:%sZ"); '
                'p=P(os.environ["TMPDIR"])/"part-%s"; p.write_bytes(b"same"); '
                'P("where").write_text(str(P.cwd())+"/x")')
        left = python(make % ('03', '12345678'))
        right = python(make % ('04', 'abc_1234'))
        rules = [rule('stdout', 'pid', after='pid='), rule('stdout', 'moment', after='at='),
                 rule('path', 'temp', after='tmp/part-'), rule('file:project/where', 'root')]
        data = plan()
        for case in data['cases']:
            case['normalize'] = rules
        check(data, python=left, rust=right)
        for omit, field in enumerate(('stdout', 'stdout', 'tmp/part-', 'file:project/where')):
            data['cases'][0]['normalize'] = rules[:omit] + rules[omit+1:]
            with self.subTest(field=field), self.assertRaisesRegex(Failure, field):
                check(data, python=left, rust=right)
        data['cases'][0]['normalize'] = rules
        for change, field in [('print("at=2026-12-28T01:02:02Z",file=sys.stderr)', 'stderr'),
                              ('p.write_bytes(b"other")', 'tmp/part-'), ('print("42")', 'stdout')]:
            with self.subTest(change=change), self.assertRaisesRegex(Failure, field):
                check(data, python=left, rust=python(make % ('04', 'abc_1234') + '; ' + change))

    def test_r3_no_unknown_ambiguous_or_missing_substitution(self):
        for value, command in [('anything', ':'), ('pid', 'echo 0'), ('moment', 'echo 2026-02-31T12:00:00Z'),
                               ('root', 'echo "$PWD $PWD"')]:
            with self.subTest(value=value), self.assertRaises(Failure):
                check(plan(normalize=[rule('stdout', value)]), python=script(command), rust=script(command))
        for names in ('part-12345678 part-87654321', 'part-12345678 "part-<temp-0>"'):
            with self.subTest(names=names), self.assertRaises(Failure):
                check(plan(normalize=[rule('path', 'temp', after='project/part-')]),
                      python=script('touch ' + names), rust=script(':'))

    def test_r3_a_printed_temp_name_must_still_match_the_file(self):
        rules = [rule(key, 'temp', after=prefix) for key, prefix in
                 [('path', 'project/tmp-'), ('stdout', 'tmp-')]]
        left = script('touch tmp-abcdefgh; echo tmp-abcdefgh')
        right = script('touch tmp-12345678; echo tmp-87654321')
        with self.assertRaisesRegex(Failure, 'comparison: .*differences'):
            check(plan(normalize=rules), python=left, rust=right)
        with self.assertRaisesRegex(Failure, 'collides'):
            check(plan(normalize=[rule('stdout', 'pid')]), python=script('echo "$$<pid>"'), rust=script(':'))


class Kept(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.book = Path(directory.name) / 'answers.json'
        self.data = twins.read(EXAMPLE)

    def test_r3_kept_example_is_current_and_replay_needs_no_python_command(self):
        check(self.data, rust=TEE, mode='replay', answers=ANSWERS)
        check(self.data, python=COPY, rust=TEE, mode='record', answers=self.book)
        self.assertEqual(self.book.read_bytes(), ANSWERS.read_bytes())

    def test_r3_stale_answers_and_no_implicit_update(self):
        self.book.write_bytes(ANSWERS.read_bytes())
        for mode, commands, fault in [
            ('replay', dict(rust=script('cat')), 'file:project/a.txt'),
            ('verify', dict(python=script('cat'), rust=script('cat')), 'kept / python'),
            ('record', dict(python=COPY, rust=script('cat')), 'file:project/a.txt'),
        ]:
            with self.subTest(mode=mode), self.assertRaisesRegex(Failure, fault):
                check(self.data, **commands, mode=mode, answers=self.book)
            self.assertEqual(self.book.read_bytes(), ANSWERS.read_bytes())
        for key in ('list', 'cases', 'seed', 'stdout'):
            book = twins.read(ANSWERS)
            if key == 'list':
                book['list'] = 'old'
            elif key == 'cases':
                del book['cases']['cut']
            elif key == 'seed':
                book['cases']['line']['seed'] = 'old'
            else:
                del book['cases']['line']['changes'][key]
            self.book.write_text(json.dumps(book))
            with self.subTest(key=key), self.assertRaises(Failure):
                check(self.data, mode='replay', rust=TEE, answers=self.book)
        self.data['cases'][0]['stdin'] += 'new'
        with self.assertRaisesRegex(Failure, 'stale'):
            check(self.data, mode='replay', rust=TEE, answers=ANSWERS)

    def test_r3_keeps_python_deletions_bytes_modes_and_accepted_pair(self):
        data = plan()
        data['cases'][1]['accept'] = [dict(field='exit', python=3, rust=4, reason='A changed error code')]
        common = 'rm -f a.txt; ln -s ./a.txt link; chmod 700 .; printf "\\377" >&2; '
        left = script(common + 'if ! test -f feature_list.json; then exit 3; fi')
        right = script(common + 'if ! test -f feature_list.json; then exit 4; fi')
        check(data, python=left, rust=right, mode='record', answers=self.book)
        kept = twins.read(self.book)['cases']
        changes = kept['normal']['changes']
        self.assertEqual(kept['broken']['changes']['exit'], 3)
        self.assertEqual(changes['stderr'], '\udcff')
        self.assertIsNone(changes['file:project/a.txt'])
        self.assertEqual(changes['mode:project'], '0700')
        self.assertEqual(changes['link:project/link'], './a.txt')
        check(data, rust=right, mode='replay', answers=self.book)
        with self.assertRaisesRegex(Failure, 'stale accepted'):
            check(data, rust=left, mode='replay', answers=self.book)

    def test_r3_kept_git_index_and_refs(self):
        data = plan('normal', git=True, normalize=[rule('file:project/.git/index', 'index-stat')])
        stage = script('if test -d .git; then git branch other; git add a.txt; fi')
        check(data, python=stage, rust=stage, mode='record', answers=self.book)
        check(data, python=stage, rust=stage, mode='verify', answers=self.book)
        with self.assertRaisesRegex(Failure, 'file:project/.git/refs/heads/other'):
            check(data, rust=script('git add a.txt'), mode='replay', answers=self.book)


class Limits(unittest.TestCase):
    def test_r3_hangs_and_leftover_groups_are_failures(self):
        with tempfile.TemporaryDirectory() as folder:
            leader = Path(folder) / 'leader'
            for command, error in [('wait', 'timed out'), ('exit 0', 'left a process'),
                                   ('exit 0', 'left a process holding a pipe')]:
                pipes = '' if 'pipe' in error else ' >/dev/null 2>&1'
                source = f'trap "" TERM; echo $$ >"$1"; sleep 30{pipes} & {command}'
                with self.subTest(command=command, pipes=pipes):
                    with self.assertRaisesRegex(Failure, 'rust: .*' + error):
                        check(plan(), python=script(':'), rust=[*script(source), str(leader)], timeout=.5)
                    pgid = int(leader.read_text())
                    leader.unlink()
                    for _ in range(50):
                        try:
                            os.killpg(pgid, 0)
                        except ProcessLookupError:
                            break
                        time.sleep(.02)
                    else:
                        self.fail(f'process group {pgid} survived')


def run():
    """All the tests of the file that is called, with an end that a hang cannot pass."""
    def stop(signum, frame):
        sys.exit('twins suite exceeded 55s' if signum == signal.SIGALRM else 128 + signum)

    for sig in (signal.SIGALRM, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    signal.alarm(55)
    unittest.main()


if __name__ == '__main__':
    run()
