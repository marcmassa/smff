// FEAT-024, R2 to R7; FEAT-025, R14, R15 and T9. `integrate`: the main line only moves to a merge that was verified, by whom can judge it,
// and never over what is not saved.
import { beforeAll, expect } from 'bun:test'
import { existsSync, rmSync } from 'node:fs'
import { beside } from './gates.js'
import { B, prepared } from './factory.js'
import { git, merges, WAITING } from './merges.js'

beforeAll(prepared, 280_000)
const LEGACY = { judge: undefined, program: undefined }, OTHER = 'c'.repeat(40)

// A pass serves for the merge only if it is of the same files, whole, and by who would judge it now.
const PASSES = {
  that_is_whole_and_of_this_program: [true, {}],
  that_the_python_wrote: [true, { verified: LEGACY, full: LEGACY }],
  of_another_commit_with_the_same_files: [true, { by: OTHER }],
  of_a_run_that_was_not_full: [false, { full: { full: false } }],
  of_another_program: [false, { verified: { program: B } }],
  of_another_kind_of_judge: [false, { by: OTHER, verified: { judge: 'installation' } }],
}
for (const [name, [serves, how]] of Object.entries(PASSES)) {
  beside(`a_pass_${name}_${serves ? 'is_enough' : 'does_not_serve'}`, async () => {
    await using at = await merges()
    const tip = await at.topic()
    await at.passes(tip, how)
    const said = await at.integrate('topic', '--message', 'Merge this one')
    expect([said.includes('not verified again'), await at.subjects(1)]).toEqual([serves, ['Merge this one']])
    await at.merged(tip)
    const merge = await at.head()
    expect((await at.git('-C', '../verify/tree', 'rev-parse', 'HEAD')).trim()).toBe(merge)
    expect(at.read('../verify/tree.note').split('\n')[2]).toBe(merge)
    expect(at.events().map((one) => one.event)).toEqual([...(serves ? [] : ['verification started', 'verification finished']), 'merge finished'])
    if (!serves) expect(await at.log()).toContain('--full --quiet')
  })
}

beside('where_git_ignores_smff_a_pass_is_of_the_installation', async () => {
  for (const [judge, serves] of [['installation', true], ['commit', false]]) {
    await using at = await merges()
    const old = await at.ignore(), tip = await at.topic()
    await at.passes(tip, { by: OTHER, verified: { judge } })
    expect([judge, (await at.integrate('topic')).includes('not verified again')]).toEqual([judge, serves])
    await at.merged(tip, old)
  }
})

beside('a_merge_that_fails_its_checks_does_not_move_the_main_line', async () => {
  await using at = await merges()
  await at.topic('topic', { topic: 'theirs' }, '#!/bin/sh\necho failure\nexit 7\n')
  expect(await at.integrate('topic', { code: 7 })).toContain('failure\n[FAIL] the merge')
  expect([await at.head(), Object.values(at.results())[0].result]).toEqual([at.first, 'fail'])
})

beside('a_merge_has_the_feature_of_its_branch_and_that_of_a_fix_has_none', async () => {
  await using at = await merges()
  at.write('feature_list.json', { features: [{ id: 'F-1', name: 'work', status: 'in_progress' }] })
  for (const branch of ['feat/work', 'fix/work', 'spec/work', 'other']) {
    await at.git('switch', '-q', 'main')
    await at.topic(branch, { [branch.replace('/', '-')]: 'theirs' })
    await at.integrate(branch)
  }
  expect(at.events('merge finished').map((one) => [one.feature, one.result])).toEqual([['F-1', 'merged'], [null, 'merged'], [null, 'merged'], [null, 'merged']])
})

beside('a_tag_with_the_name_of_a_branch_is_not_the_branch', async () => {
  await using at = await merges()
  const tip = await at.topic()
  await at.git('tag', 'topic', 'main')
  await at.git('tag', 'main', tip)
  await at.git('switch', '-q', '--detach')
  expect(await at.integrate('topic')).toContain('ref updated')
  expect([await at.head('refs/heads/main^2'), await at.head()]).toEqual([tip, at.first])
  expect(await at.integrate(tip)).toContain('already in main')
  expect(at.events()).toHaveLength(3)
})

beside('what_it_is_asked_and_cannot_do_changes_nothing', async () => {
  // Before, these answers were compared with those of the Python.
  await using at = await merges()
  const tip = await at.topic(), help = await at.integrate('--help')
  expect(help).toContain('integrate --drain')
  expect(await at.integrate('--status')).toBe('topic: 1 commit(s) not in main\n')
  for (const [why, ...words] of [['not a branch or commit: missing', 'missing'], ['not a branch: absent', '--queue', 'absent'], ['missing', '--into', 'missing', 'main']]) {
    expect(await at.integrate(...words, { code: 2 })).toContain(why)
  }
  expect((await at.smff('integrate', '--queue', '--drain', { code: 2 })).err).toContain('not allowed with argument --queue')
  expect([at.has(WAITING), at.results(), await at.head()]).toEqual([false, {}, at.first])
  expect(await at.integrate('--queue', 'topic', '--message', 'queued')).toBe('[QUEUED] topic\n')
  expect(at.json(WAITING)).toEqual([{ branch: 'topic', message: 'queued' }])
  await at.git('branch', 'master', tip)
  expect(await at.integrate('--drain', { code: 2 })).toContain('master') // two main lines: nobody knows which
  expect([at.waiting(), await at.head()]).toEqual([['topic'], at.first])
  await at.git('branch', '-D', 'master')
  await at.integrate('--drain')
  expect(await at.integrate('--status')).toBe('every branch is in main\n')
  expect(await at.integrate('topic')).toContain('[SKIP] topic is already in main')
})

beside('the_filters_of_the_project_write_the_files_of_the_merge', async () => {
  await using at = await merges()
  const old = await at.commit({ '.gitattributes': 'large filter=large\ncrlf text eol=crlf\n' })
  await at.git('config', 'filter.large.clean', 'tr a-z A-Z')
  await at.git('config', 'filter.large.smudge', 'tr A-Z a-z')
  await at.git('config', 'filter.large.required', 'true')
  const tip = await at.topic('topic', { large: 'body\n', crlf: 'one\n' })
  await at.integrate('topic')
  await at.merged(tip, old)
  for (const folder of ['.', '../verify/tree']) expect([at.read(`${folder}/large`), at.read(`${folder}/crlf`)]).toEqual(['body\n', 'one\r\n'])
  expect(await at.git('show', 'main:large')).toBe('BODY\n')
})

beside('a_branch_that_does_not_merge_is_given_back', async () => {
  await using at = await merges()
  await at.topic('topic', { 'a.txt': 'other' })
  const old = await at.commit({ 'a.txt': 'local' })
  expect(await at.integrate('topic', { code: 1 })).toContain('rebase it on main')
  expect([await at.head(), await at.git('-C', '../verify/tree', 'status', '--porcelain'), at.results()]).toEqual([old, '', {}])
})

beside('a_repository_that_refuses_the_move_says_how_to_put_the_files_back', async () => {
  await using at = await merges()
  await at.topic()
  at.write('.git/hooks/reference-transaction', '#!/bin/sh\nif [ "$1" = prepared ] && grep -q " refs/heads/main$"; then exit 1; fi\n', 0o755)
  const said = await at.integrate('topic', { code: 2 })
  for (const part of ['could not fast-forward', 'git status', 'git diff --cached', 'git restore', 'Save your changes']) expect(said).toContain(part)
  expect([await at.head(), at.read('topic'), await at.git('show', ':topic'), at.events().at(-1).result]).toEqual([at.first, 'theirs', 'theirs', 'refused'])
})

/** It says before any check what is not saved, and that stays. */
async function blocked(at, name) {
  const said = await at.integrate('topic', { code: 1 })
  for (const part of ['nothing was checked', name]) expect(said).toContain(part)
  expect([await at.head(), at.results(), existsSync(at.path('../verify/logs')), at.read(name)]).toEqual([at.first, {}, false, 'mine'])
}

beside('a_file_that_was_changed_and_is_not_saved_stops_the_merge_also_if_git_does_not_look_at_it', async () => {
  await using at = await merges()
  await at.topic('topic', { 'a.txt': 'theirs' })
  at.write('a.txt', 'mine')
  await blocked(at, 'a.txt')
  for (const flag of ['assume-unchanged', 'skip-worktree']) {
    await at.git('update-index', `--${flag}`, 'a.txt')
    await blocked(at, 'a.txt')
    await at.git('update-index', `--no-${flag}`, 'a.txt')
  }
  await at.git('add', 'a.txt')
  await blocked(at, 'a.txt')
  expect(await at.git('show', ':a.txt')).toBe('mine')
})

beside('a_file_that_git_does_not_follow_or_ignores_stops_the_merge', async () => {
  await using at = await merges()
  await at.topic()
  at.write('topic', 'mine')
  for (const sparse of [false, true]) {
    if (sparse) await at.git('sparse-checkout', 'set', '--no-cone', '/*', '!/missing/')
    for (const ignored of ['', 'topic\n']) {
      at.write('.git/info/exclude', ignored)
      await blocked(at, 'topic')
    }
  }
  rmSync(at.path('topic'))
  await at.integrate('topic')
  expect(at.read('topic')).toBe('theirs')
})

beside('a_file_that_somebody_writes_during_the_checks_is_not_written_over', async () => {
  await using at = await merges()
  await at.topic('topic', { topic: 'theirs' }, '#!/bin/sh\necho mine >"$HOME/../project/topic"\n')
  const said = await at.integrate('topic', { code: 2 })
  for (const part of ['could not fast-forward', 'topic']) expect(said).toContain(part)
  expect(said).not.toContain('Files of the merge')
  expect([at.read('topic'), await at.head()]).toEqual(['mine\n', at.first])
})

beside('a_merge_that_ran_only_its_zones_is_never_a_whole_pass', async () => {
  await using at = await merges()
  const old = await at.commit({ 'tests/zones.txt': 'x' })
  const topic = await at.topic('topic', { topic: 'theirs' }, '#!/bin/sh\necho "$SMFF_ZONES|$SMFF_ZONES_FROM"\n')
  await at.integrate('topic', { SMFF_ZONES: '0'.repeat(40) })
  await at.merged(topic, old)
  const merge = await at.head(), row = at.results()[merge]
  expect(await at.log()).toBe(`${old}|${at.root}\n`)
  expect(row).toMatchObject({ result: 'zones', exit: 0 })
  expect(at.events('verification finished').map((one) => one.result)).toEqual(['unknown'])
  expect(await at.status(merge)).toBe(3)
  await at.verify('--queue', merge)
  await at.verify('--drain')
  expect(at.results()[merge]).toEqual(row) // the hooks do not verify it again
  await at.verify(merge, { SMFF_ZONES: old })
  expect([at.results()[merge].result, await at.log()]).toEqual(['pass', '|\n'])
})

beside('a_checkout_that_goes_to_another_branch_in_the_last_moment_is_told', async () => {
  await using at = await merges()
  const topic = await at.topic()
  at.asked('*" merge --ff-only "*', `'${git}' switch -qc side || exit`)
  const said = await at.integrate('topic', { code: 2 })
  for (const part of ['main', 'side', 'moved to the merge', (await at.head('side')).slice(0, 12), 'git status']) expect(said).toContain(part)
  expect(said).not.toContain('[PASS] main moved')
  expect([await at.head('side^2'), await at.head('main'), at.events().at(-1).result]).toEqual([topic, at.first, 'refused'])
})
