// `changes <name>`: what one change has, whole (R3), what to look at first (R4) and how its last commit is (R5).
import { expect } from 'bun:test'
import { chmodSync, rmSync, symlinkSync } from 'node:fs'
import { ROOT, bytes, count, each, has, join, lacks, lines, on, same, set, text, yes } from './changes.js'
import { MODULES, SOURCE, VERSIONS } from './gates.js'

on('r3_what_is_saved_and_what_is_not_are_one_difference_since_the_main_line', (at) => {
  at.branch('feat/total', { 'saved.txt': 'saved\n', 'long.txt': ('x'.repeat(300_000)) + '\n' })
  at.write('main.txt', 'only in the main line\n')
  at.save()
  at.git('worktree', 'add', '-q', join(at.root, 'work'), 'feat/total')
  at.write('late.txt', 'late\n', join(at.root, 'work'))
  at.write('.env', 'KEY=1\n', join(at.root, 'work'))
  at.write('image.png', bytes('\0\u0001\u0002'), join(at.root, 'work'))
  const [said, whole] = [at.changes('total'), at.changes('total', '--diff')]
  has(said, '  new  saved.txt  +1 -0\n')
  has(said, '  new  late.txt  +1 -0, not saved\n')
  for (const one of [said, whole]) {
    has(one, 'new  image.png  not text, 3 bytes, not saved\n')
    has(one, '.env: it has the name of a secret')
    lacks(one, 'KEY=1')
    lacks(one, 'main.txt')
  }
  for (const said of ['+saved\n', '+late\n', ('+' + ('x'.repeat(300_000))) + '\n']) {
    has(whole, said)
  }
  has(whole, 'This is what the tree, with what nobody saved, ')
  const only = at.changes('total', '--diff', '--file=image.png')
  has(only, '+␀␁␂')
  lacks(only, '+saved')
  has(at.changes('total', '--diff', '--file=none', { code: 1 }), 'has no file none')
})

on('r3_each_kind_of_change_is_said', (at) => {
  at.write('b.bin', bytes('\0\u0001'))
  at.save()
  at.git('switch', '-q', '-c', 'feat/total')
  chmodSync(join(at.shop, 'a.txt'), 0o755)
  rmSync(join(at.shop, 'b.txt'))
  rmSync(join(at.shop, 'b.bin'))
  at.save()
  symlinkSync('a.txt', join(at.shop, 'b.txt'))
  const said = at.changes('total')
  has(said, 'changed  a.txt  only its rights\n')
  has(said, 'deleted  b.bin  not text, 2 bytes\n')
  has(said, 'another kind  b.txt')
})

on('r3_work_without_a_common_commit_counts_whole', (at) => {
  at.git('switch', '-q', '--orphan', 'feat/total')
  at.write('new.txt', 'x\n')
  at.save()
  at.git('switch', '-q', 'main')
  const said = at.changes('total')
  has(said, 'It has no commit in common with main, so all of it counts')
  has(said, '  new  new.txt  +1 -0\n')
  has(said, 'conflicts with main: not known: they have no commit in common')
})

on('r3_a_file_of_rules_that_is_another_says_what_it_leaves_out_once', (at) => {
  at.write('.gitignore', '*.log\n')
  at.save()
  at.write('.gitignore', '*.log\nnew/\n*.tmp\n')
  at.write('new/x', 'x')
  at.write('x.tmp', 'x')
  const said = at.changes('main')
  same(count(said, '.gitignore leaves out new, x.tmp'), 1, said)
})

on('r4_each_file_of_the_closed_list_goes_first_with_its_reason', (at) => {
  at.write('.agents/agentic.json', JSON.stringify({ quality_checks: [{ id: 'x', command: ['bash', './tools/run.sh', 'cases/'] }] }))
  at.save()
  const rows = { 'decides what is checked': 'check.sh conftest.py .pre-commit-config.yaml .gitattributes .gitignore .agents/x .github/x tools/run.sh cases/x in/conftest.py', 'can run by itself': '.gitmodules .mcp.json Makefile package.json pyproject.toml build.rs .envrc .npmrc .githooks/x hooks/x .husky/x .vscode/x .claude/x .codex/x in/.claude/x in/package.json', 'tells the agents what to do': 'AGENTS.md CLAUDE.md GEMINI.md in/AGENTS.md', 'is a record that proves something': 'feature_list.json progress/proofs/x progress/work/x progress/changes/x specs/x', 'has the name of a secret': '.env .env.local .envrc .npmrc .netrc .pypirc a.pem a.key a.p12 a.pfx a.keystore id_rsa id_ed25519.old id_ecdsa id_dsa credentials credentials.json' }
  const others = 'id_generator.py .env.example a.pem.sample id_rsa.pub env.py src/hooks/x tests/specs/x in/progress/proofs/x mycheck.sh keys.py progress/current.md credentials.py'.split(' ')
  const files = set([...each(others), ...Object.values(rows).join(' ').split(' ')])
  at.branch('feat/total', Object.fromEntries(each(files).map((name) => [name, ('# ' + name) + '\n'])))
  const [first, rest] = at.changes('total').split('Look at these first:\n')[1].split('\n\nFiles:\n')
  const told = Object.fromEntries(lines(first).map((line) => [line.split('  ')[2], line.split(': it ')[1]]))
  for (const [why, names] of Object.entries(rows)) {
    for (const name of names.split(' ')) {
      has(told[name], why, name)
    }
  }
  same(set(each(told)), files.filter((name) => !others.includes(name)))
  same(set(lines(rest.split('\n\n')[0]).map((line) => line.split('  ')[2])), set(each(others)))
  has(told['.envrc'], 'can run by itself, and has the name of a secret')
  const whole = at.changes('total', '--diff')
  yes(whole.indexOf('=== new  specs/x') < whole.indexOf('=== new  env.py'))
})

// The run that check.sh notes: the program does it, in a project of its version.
on('r5_a_run_of_the_checks_counts_for_its_version', (at) => {
  at.write(SOURCE, `${at.sh([at.smff, '--version']).out.trim().split(' ')[1]}\n`)
  for (const name of [MODULES, VERSIONS, 'docs/changes.md', 'rs/smff/Cargo.toml']) at.write(name, text(join(ROOT, name)))
  at.save()
  at.branch('feat/total', { 'x.txt': 'x\n' })
  same(at.line('checks'), ['checks: no whole run is noted in this computer that passed on this version'])
  at.git('switch', '-q', 'feat/total')
  const began = at.sh([at.smff, 'proof-run', 'begin', at.shop]).out.trim()
  same(at.sh([at.smff, 'proof-run', 'end', at.shop, began, '0']).out.trim(), '')
  expect(at.line('checks')[0]).toMatch(/^checks: a whole run passed on this version, 20\d\d-/)
  at.write('progress/note.md', 'a record\n')
  at.save()
  has(at.line('checks')[0], 'passed on this version', 'a record is no code')
  at.write('x.txt', 'y\n')
  at.save()
  has(at.line('checks')[0], 'no whole run')
  at.write('.git/smff/checks.json', '{')
  has(at.line('checks')[0], 'checks: not known: smff/checks.json is not valid JSON')
})

on('r5_a_review_counts_for_its_version', (at) => {
  const seen = at.branch('feat/total', { 'x.txt': 'x\n' })
  same(at.line('review'), ['review: nobody: no feature has the name of its branch'])
  at.review(seen)
  const unsaved = '. This record is not saved in the main line'
  same(at.line('review'), ['review: approved by "Eva", 2026-12-28T10:00:00Z, of this version ("chat")' + unsaved])
  at.save()
  same(at.line('review'), ['review: approved by "Eva", 2026-12-28T10:00:00Z, of this version ("chat")'])
  at.review(seen, { decision: 'changes_requested', reviewer: 'E\u001b[2Jva' })
  has(at.line('review')[0], 'review: changes asked for by "E␛[2Jva"')
  at.review(at.first)
  has(at.line('review')[0], `of another version, ${at.first.slice(0, 12)}, and not of this version`)
  at.write('progress/proofs/total.json', '{"format_version": 1, "feature_id": "F-2", "review": {"decision": "approved"}}')
  has(at.line('review')[0], 'review: not known: progress/proofs/total.json is of another version, or of another feature')
  at.write('.agents/agentic.json', '{"team_policy": "policy.json"}')
  has(at.line('review')[0], 'review: not known: this project has a team policy')
})

on('r5_a_review_that_came_in_the_change_is_said_so', (at) => {
  const seen = at.branch('feat/total', { 'x.txt': 'x\n' })
  at.git('switch', '-q', 'feat/total')
  at.review(seen, { reviewer: 'itself' })
  at.save()
  at.git('switch', '-q', 'main')
  const inside = 'This record came in the change itself, which can have written it'
  const [line] = at.line('review')
  has(line, 'approved by "itself"')
  has(line, inside)
  at.review(seen)
  const [mine, theirs] = at.line('review')
  has(mine, 'approved by "Eva"')
  lacks(mine, inside)
  has(theirs, inside)
  at.save()
  at.branch('later/total', { 'y.txt': 'x\n' })
  same(at.line('review', 'later/total').length, 1, 'the change has the record of the main line')
})

on('r5_the_conflicts_are_named', (at) => {
  at.branch('feat/total', { 'a.txt': 'one\ntwo\n3\nfour\n' })
  at.write('a.txt', 'one\ntwo\nthird\nfour\n')
  at.save()
  same(at.line('conflicts'), ['conflicts with main: a.txt'])
})
