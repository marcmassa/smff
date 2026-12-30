// FEAT-024, R2 to R7; FEAT-025, T9. What closing a feature asks for: that the main line has all of its code, reviewed, and that a whole run
// of the checks passed on it. A pass that is not sure is never kept, and one that is in doubt goes.
import { beforeAll, expect } from 'bun:test'
import { mkdirSync, readdirSync, rmSync, symlinkSync, truncateSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { beside, ready, SOURCE, world } from './gates.js'

let program
beforeAll(() => { program = ready() }, 280_000)
const PROOF = 'progress/proofs/one.json', KEPT = '.git/smff/checks.json', ID = ['--feature-id', 'F-1'], LACKS = 'has work that main lacks'

/** A repository with a feature whose start was noted, in its first commit. */
async function project() {
  const at = world()
  at.setup([])
  at.write('feature_list.json', { features: [{ id: 'F-1', name: 'one', sdd: false, status: 'in_progress', proofs: 1 }] })
  at.write('.gitignore', '/progress/\n')
  await at.git('init', '-q', '-b', 'main')
  await commit(at, { 'a.txt': 'a' })
  at.since = await head(at)
  at.write(PROOF, { format_version: 1, feature_id: 'F-1', since: at.since })
  return at
}
const head = async (at, name = 'HEAD') => (await at.git('rev-parse', name)).trim()
async function commit(at, files = {}, ...more) {
  for (const [name, text] of Object.entries(files)) at.write(name, text)
  await at.git('add', '-A')
  await at.git('commit', '-q', '--allow-empty', '-m', 'more', ...more)
}
async function branch(at, name, from, files) {
  await at.git('switch', '-q', '-c', name, from)
  await commit(at, files)
}
const begin = async (at) => (await at.run([program, 'proof-run', 'begin', '.'])).out.trim()
const end = async (at, began, code, ...more) => (await at.run([program, 'proof-run', 'end', '.', began, code, ...more])).out.trim()
const keep = async (at) => expect(await end(at, await begin(at), '0', '--full')).toBe('')
const review = (at, revision, code = 0) => at.smff('workflow-review', ...ID, '--decision', 'approved', '--reviewer', '  Éva\n B ', '--evidence-ref', ' more\t here ', '--revision', revision, { code })
async function refused(at, revision, why) {
  const before = at.read(PROOF), ran = await review(at, revision, 1)
  expect([ran.out, ran.err]).toEqual(['', expect.stringContaining(why)])
  expect(at.read(PROOF)).toBe(before)
}
/** What it lacks to be closed: nothing, or what it says. */
async function lacks(at) {
  const ran = await at.smff('workflow-validate', ...ID, '--target', 'done', { code: null })
  expect([0, 1]).toContain(ran.code)
  return ran.code ? ran.err : ''
}

beside('code_that_a_merge_left_out_is_not_closed_until_the_main_line_is_reviewed', async () => {
  await using at = await project()
  await branch(at, 'feat/one', 'main', { one: 'first' })
  await at.git('switch', '-q', 'main')
  await at.git('merge', '-q', '-s', 'ours', '-m', 'without it', 'feat/one')
  await at.git('switch', '-q', 'feat/one')
  await commit(at, { two: 'second' })
  await review(at, 'feat/one')
  await at.git('switch', '-q', 'main')
  await at.git('merge', '-q', '-m', 'the rest', 'feat/one')
  expect([at.has('one'), at.has('two')]).toEqual([false, true])
  await keep(at)
  const said = await lacks(at)
  expect(said.match(/left out/g)).toHaveLength(2)
  for (const part of ['left out all the code', 'Files left out (one).', '`./.agents/bootstrap.sh workflow-review --feature-id F-1 --decision approved --reviewer "<who>" --evidence-ref "<where they said it>" --revision main`']) expect(said).toContain(part)
  await at.smff('workflow-transition', ...ID, '--target', 'done', { code: 1 })
  expect([at.json('feature_list.json').features[0].status, at.json(PROOF).closed]).toEqual(['in_progress', undefined])
  await review(at, 'main')
  expect(at.json(PROOF).review).toMatchObject({ left_out: ['one'], reviewer: 'Éva B', evidence_ref: 'more here', at: expect.stringMatching(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/) })
  expect(await lacks(at)).toBe('')
  await at.smff('workflow-transition', ...ID, '--target', 'done')
  expect(at.json('feature_list.json').features[0].status).toBe('done')
  const tip = await head(at)
  expect(at.json(PROOF).closed).toMatchObject({ off: [], merged: { into: 'main' }, checks: { commit: tip } })
})

beside('a_delivery_stays_when_main_changes_later_and_new_work_asks_again', async () => {
  // The main line received the feature in one commit, with code of others in it.
  await using at = await project()
  await branch(at, 'feat/one', 'main', { p: 'p', kept: 'k' })
  await at.git('switch', '-q', 'main')
  await commit(at, { other: 'theirs' })
  await commit(at, { p: 'p', kept: 'k', extra: 'x' })
  await keep(at)
  await review(at, 'main')
  await commit(at, { p: 'later' })
  expect(await lacks(at)).toBe('')
  await at.git('switch', '-q', 'feat/one')
  await commit(at, { new: 'new' })
  await at.git('switch', '-q', 'main')
  expect(await lacks(at)).toContain(LACKS)
  await refused(at, 'main', LACKS)
})

/** The first merge leaves files out and the second takes the last patch whole. They are in `main`, or only in what was fetched of it. */
async function omitted({ total = true, fetched = false } = {}) {
  const at = await project()
  await branch(at, 'feat/one', 'main', { p: 'p', q: 'q' })
  await at.git('switch', '-q', 'main')
  await at.git('merge', '-q', '--no-ff', '--no-commit', 'feat/one')
  await at.git('rm', '-qf', '--', ...(total ? ['p', 'q'] : ['q']))
  await at.git('commit', '-qm', 'without them')
  await at.git('switch', '-q', 'feat/one')
  await commit(at, { last: 'end' })
  await review(at, 'feat/one')
  await at.git('switch', '-q', 'main')
  await at.git('merge', '-q', '-m', 'the rest', 'feat/one')
  if (fetched) {
    await at.git('update-ref', 'refs/remotes/origin/main', 'main')
    await at.git('reset', '-q', '--hard', at.since)
  }
  await keep(at)
  return at
}

for (const [name, total] of [['all_of_a_part', true], ['a_file', false]]) {
  beside(`what_was_fetched_without_${name}_is_reviewed_on_the_tip_that_was_fetched`, async () => {
    await using at = await omitted({ total, fetched: true })
    await refused(at, 'main', 'git pull --ff-only')
    await refused(at, await head(at), 'origin/main')
    const said = await lacks(at)
    expect(said).toContain('--revision origin/main`')
    expect(said).not.toContain('--revision main`')
    await review(at, 'origin/main')
    expect(at.json(PROOF).review).toMatchObject({ revision: await head(at, 'origin/main'), left_out: total ? ['p', 'q'] : ['q'] })
    expect(await lacks(at)).toContain('no whole run of the checks passed')
    await at.git('switch', '-q', '--detach', 'origin/main')
    await keep(at)
    await at.git('switch', '-q', 'main')
    expect(await lacks(at)).toBe('')
  })
}

beside('a_review_never_writes_over_a_record_that_changed_meanwhile', async () => {
  await using at = await omitted()
  at.write('../tools/git', `#!/bin/sh\ncase "$*" in *ls-tree*) echo another >'${at.path(PROOF)}' ;; esac\nexec '${Bun.which('git')}' "$@"\n`, 0o755)
  const ran = await review(at, 'main', 1)
  expect(ran.err).toContain('changed since it was read')
  expect(at.read(PROOF)).toBe('another\n')
})

beside('a_run_that_ends_in_another_commit_keeps_no_pass', async () => {
  await using at = await project()
  const began = await begin(at)
  await commit(at)
  expect(await end(at, began, '0')).toBe('there was another commit when it ended')
  expect(at.has(KEPT)).toBe(false)
  await using empty = world()
  empty.setup([])
  await empty.git('init', '-q', '-b', 'main')
  expect(await begin(empty)).toBe('the repository has no commit yet')
})

beside('a_run_that_fails_takes_away_the_pass_and_a_shorter_one_does_not_make_it_less', async () => {
  await using at = await project()
  const first = await begin(at)
  await end(at, first, '0')
  await end(at, first, '1')
  expect(at.read(KEPT)).toBe('{}\n')
  await end(at, first, '0', '--full')
  await end(at, first, '0')
  expect(Object.values(at.json(KEPT))).toMatchObject([{ full: true }])
  // It is of the commit where it began, also with another one and files that are not saved.
  await commit(at, { 'a.txt': 'other' })
  at.write('dirty', 'new')
  await end(at, first, '1')
  expect(at.read(KEPT)).toBe('{}\n')
})

beside('after_an_update_a_run_that_passed_is_not_kept_and_one_that_failed_still_counts', async () => {
  await using at = await project()
  const began = await begin(at)
  await end(at, began, '0', '--full')
  const before = at.read(KEPT)
  at.write(SOURCE, `${'b'.repeat(64)}\n`)
  const ran = await at.run([program, 'proof-run', 'end', '.', began, '0'], { code: 2 })
  expect(ran.err).toContain(`needs the program ${'b'.repeat(64)}`)
  expect(at.read(KEPT)).toBe(before)
  await at.run([program, 'proof-run', 'end', '.', began, '1'], { code: 2 })
  expect(at.read(KEPT)).toBe('{}\n')
})

for (const fault of ['link', 'fifo', 'large', 'directory', 'parent', 'lock']) {
  beside(`a_place_for_the_passes_with_a_wrong_${fault}_is_not_written_nor_believed`, async () => {
    await using at = await project()
    await branch(at, 'feat/one', 'main', { one: '1' })
    await review(at, 'feat/one')
    await at.git('switch', '-q', 'main')
    await at.git('merge', '-q', 'feat/one')
    const began = await begin(at), other = join(at.base, 'other'), file = at.path(KEPT)
    at.write('../other/checks.json', '{}')
    if (fault === 'parent') symlinkSync(other, at.path('.git/smff'))
    else {
      mkdirSync(at.path('.git/smff'), { recursive: true })
      rmSync(file, { force: true })
      if (fault === 'link') symlinkSync(join(other, 'checks.json'), file)
      else if (fault === 'directory') mkdirSync(file)
      else if (fault === 'large') { writeFileSync(file, ''); truncateSync(file, 8_000_001) }
      else await at.run(['mkfifo', fault === 'lock' ? `${file}.lock` : file])
    }
    if (fault !== 'lock') expect([fault, await lacks(at)]).toEqual([fault, expect.stringContaining('checks.json')])
    const ran = await at.run([program, 'proof-run', 'end', '.', began, '0'], { code: 2 })
    expect([fault, ran.err]).toEqual([fault, expect.stringContaining(fault === 'parent' ? 'smff' : 'checks.json')])
    expect([at.read('../other/checks.json'), readdirSync(other)]).toEqual(['{}', ['checks.json']])
  })
}
