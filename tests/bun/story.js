// The story of a feature: a project as an export leaves it, and each step with the command that a person or an agent uses.
import { afterAll, expect } from 'bun:test'
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { locked, MANIFEST, ready, SOURCE, until, world } from './gates.js'
import { distribution, stored, withoutPython } from './switch.js'

export const BOOT = './.agents/bootstrap.sh', LIST = 'feature_list.json', ID = 'FEAT-801', NAME = 'sailing', SPEC = `specs/${ID}-${NAME}`
export const PROOF = `progress/proofs/${NAME}.json`, KEPT = '.git/smff/checks.json', RESULTS = '../verify/verified.json', QUEUE = '../verify/queue.json'
export const WAITING = '../verify/integrate-queue.json', DONE = ['--target', 'done'], FULL = ['--no-color', '--full']
const BRANCH = `feat/${NAME}`
const HOOKS = ['on_spec_created', 'on_spec_approved', 'on_implementation_start', 'on_code_edit', 'on_phase_complete', 'on_review_start', 'on_feature_done']
const HOOK = `#!/bin/bash
set -eu
echo "$HOOK_EVENT" >> "$STORY_LOG"
if [ "$HOOK_EVENT" = on_implementation_start ]; then
    ./.agents/bootstrap.sh spec-digest specs/"$FEATURE_ID-$FEATURE_NAME"
fi
if [ "$HOOK_EVENT" = on_review_start ]; then
    echo 'reviewer unavailable'
    exit 7
fi
`

let place, program, source, made
/** What `prepare` left: the program, a checkout of this version, and what it exports. */
export const prepared = () => ({ program, source, from: join(place, 'source'), store: join(place, 'programs'), made })
/** Once in each suite: the program, and what an export by the entry of this checkout leaves. */
export async function prepare() {
  program = ready()
  source = Bun.spawnSync([program, '--version']).stdout.toString().trim().split(' ')[1]
  place = realpathSync(mkdtempSync(join(tmpdir(), 'story ')))
  const from = distribution(join(place, 'source')), store = join(place, 'programs')
  stored(store, program, source)
  writeFileSync(join(from, SOURCE), `${source}\n`)
  made = join(place, 'project')
  const ran = Bun.spawn([BOOT, 'export', made], { cwd: from, stdout: 'pipe', stderr: 'pipe', env: { ...process.env, SMFF_PROGRAMS: store } })
  const [out, err] = await Promise.all([ran.stdout.text(), ran.stderr.text(), ran.exited])
  if (ran.exitCode) throw new Error(`export: ${out}${err}`)
}
afterAll(() => { if (place) rmSync(place, { recursive: true, force: true }) })

/** Somebody with the program in their store and no project yet, and the steps of the story. */
export function person() {
  const at = world('a person ')
  delete at.env.HARNESS_CHECK_SESSION
  rmSync(at.root, { recursive: true })
  const moment = '2026-01-01T10:00:00Z', store = join(at.base, 'programs')
  Object.assign(at.env, { SMFF_PROGRAMS: store, HARNESS_VERIFY_DIR: join(at.base, 'verify'), STORY_LOG: join(at.base, 'calls'), GIT_CONFIG_GLOBAL: '/dev/null', GIT_ALLOW_PROTOCOL: 'file', GIT_AUTHOR_DATE: moment, GIT_COMMITTER_DATE: moment })
  Object.assign(at, {
    untouched() {},
    store, source, codes: [], states: [],
    async call(words, options) {
      try { return await at.run(words, options) } finally { at.untouched() }
    },
    // With the hooks that the project has.
    g: async (...words) => (await at.call(['git', ...words])).out.trim(),
    head: (name = 'HEAD') => at.g('rev-parse', name),
    async save(says) {
      await at.g('add', '-A')
      await at.g('commit', '-qm', says)
      return at.head()
    },
    calls: () => (existsSync(at.env.STORY_LOG) ? readFileSync(at.env.STORY_LOG, 'utf8').split('\n').filter(Boolean) : []),
    called: (name) => at.calls().filter((line) => line.split(' ')[0] === name).length,
    events: () => at.read('.git/smff/activity.jsonl').trim().split('\n').map((line) => JSON.parse(line)),
    state: () => at.json(LIST).features[0],
    proof: () => at.json(PROOF),
    results: () => at.json(RESULTS),
    /** A command of the story, noted with its end. */
    async step(name, ...words) {
      const options = typeof words.at(-1) === 'object' ? words.pop() : {}
      const ran = await at.call(name === 'check.sh' ? ['./check.sh', ...words] : [BOOT, name, ...words], options)
      at.codes.push([name, ran.code])
      at.states.push(at.json(LIST))
      return ran
    },
    flow: (name, ...words) => at.step(`workflow-${name}`, '--feature-id', ID, ...words),
    judged: (row) => expect(row).toMatchObject({ judge: 'commit', program: source }),
    /** The whole verification of a commit passed: its record, its log, and the files that were there. */
    async verified(commit) {
      const row = at.results()[commit], log = join(at.env.HARNESS_VERIFY_DIR, 'logs', `${commit}.log`)
      expect(row).toMatchObject({ result: 'pass', exit: 0, tree: await at.head(`${commit}^{tree}`), log })
      at.judged(row)
      expect(readFileSync(log, 'utf8')).toContain('check.sh: PASS')
      expect(at.calls()).toContain(`full ${commit}`)
      for (const name of [SOURCE, 'check.sh', BOOT, 'sail.txt']) expect(at.read(`../verify/tree/${name}`)).toBe(at.read(name))
    },
    /** The worker that a hook of Git started has done its work and let its lock go. */
    async drained(commit) {
      const log = () => (at.has('../verify/drain.log') ? at.read('../verify/drain.log') : 'the hook of the commit started no worker')
      await until(() => {
        if (!at.has('../verify/drain.lock') || !at.has(RESULTS) || !at.results()[commit]) return false
        const leave = locked(at.path('../verify/drain.lock'))
        leave?.()
        return leave
      }, log)
      expect(at.json(QUEUE)).toEqual([])
      expect(log()).toContain(`[PASS] full verification of ${commit.slice(0, 12)}`)
      at.untouched()
    },
  })
  stored(store, program, source)
  return at
}

/** Its feature is pending in the first commit. `delivery`: more lines for the check of a delivery. */
export async function story(delivery = '') {
  const at = person()
  withoutPython(at)
  await Bun.spawn(['cp', '-RPp', made, at.root]).exited
  await at.g('init', '-q', '-b', 'main')
  expect(at.read(SOURCE)).toBe(`${source}\n`)
  expect((await at.call([BOOT, 'program', '--version'])).out).toBe(`smff ${source}\n`)
  setup(at, delivery)
  at.write(LIST, { features: [{ id: ID, name: NAME, sdd: true, status: 'pending' }] })
  await at.save('pending')
  return at
}

/** The checks and the hooks of the story, in the manifest of its project. */
export function setup(at, delivery = '') {
  const check = (stage, more = '') => ({ id: `sail-${stage}`, command: ['sh', '-ec', `echo "${stage} $(git rev-parse HEAD)" >> "$STORY_LOG"; test -s sail.txt${more}`], when: [stage], cache: false })
  at.write(MANIFEST, JSON.stringify({
    ...at.json(MANIFEST), quality_checks: [check('edit'), check('phase'), check('delivery', ` && grep -qx wind sail.txt${delivery}`), check('full')],
    verification: { require_full_before_done: true }, hooks: HOOKS.map((event) => ({ event, script: 'hooks/story.sh', on_failure: 'error' })),
  }, null, 2))
  at.write('hooks/story.sh', HOOK, 0o755)
  at.write('sail.txt', 'dock\n')
}

/** From pending to in progress: the spec, its approval by its digest, and the start, on a branch. */
export async function start(at) {
  expect(at.state().status).toBe('pending')
  at.write(`${SPEC}/requirements.md`, '### R1 — Sail\nThe boat SHALL sail with wind.\n')
  at.write(`${SPEC}/design.md`, '# Design\nOne line in sail.txt.\n')
  at.write(`${SPEC}/tasks.md`, '## Phase 1\n- [ ] T1 — Rig the boat (R1)\n## Phase 2\n- [ ] T2 — Sail (R1)\n')
  expect((await at.step('spec-check', '--feature-id', ID)).out).toContain('# Spec check')
  await at.flow('transition', '--target', 'spec_ready')
  expect(at.state().status).toBe('spec_ready')
  const digest = (await at.step('spec-digest', SPEC)).out.trim()
  expect(digest).toMatch(/^[0-9a-f]{64}$/)
  expect((await at.step('workflow-digest', '--spec-dir', SPEC)).out.trim()).toBe(digest)
  await at.flow('approve', '--reviewer', 'Ada', '--evidence-ref', 'meeting', '--spec-digest', digest)
  expect(at.state().spec_approval.spec_digest).toBe(digest)
  await at.save('approved')
  await at.flow('validate', '--target', 'in_progress')
  await at.flow('transition', '--target', 'in_progress')
  expect([at.state().status, at.proof().since]).toEqual(['in_progress', await at.head('main')])
  await at.flow('run-hook', '--event', 'on_implementation_start')
  await at.save('start')
  await at.g('switch', '-qc', BRANCH)
}

/** Two phases, each with its edits, its checks and its commit. The delivery fails after the first and passes after the second. */
export async function build(at) {
  // What the Python kept in a project of before names no program, and is no pass here.
  const passes = () => Object.values(at.has(KEPT) ? at.json(KEPT) : {}).filter((row) => row.program)
  await at.step('suggest-checks')
  for (const [n, value] of [[1, 'rig'], [2, 'wind']]) {
    at.write('sail.txt', `${value}\n`)
    const before = at.calls().length
    expect((await at.step('on-edit', '--hook-input', '--reply-json', { input: JSON.stringify({ tool_input: { file_path: at.path('sail.txt') } }) })).out).toBe('{}\n')
    expect(at.calls().slice(before).map((line) => line.split(' ')[0])).toEqual(['edit', 'on_code_edit'])
    at.write(`${SPEC}/tasks.md`, at.read(`${SPEC}/tasks.md`).replace('[ ]', '[x]'))
    expect((await at.step('on-edit', '--file', `${SPEC}/tasks.md`)).err).toContain(`Phase ${n}`)
    expect(at.json('.harness/phase-state.json')[NAME]).toEqual(['Phase 1', 'Phase 2'].slice(0, n))
    await at.step('phase-checks', '--feature-name', NAME)
    expect(JSON.parse((await at.step('next-phase', '--feature-id', ID, '--json', '--no-brief')).out).state).toBe(n === 1 ? 'build' : 'done')
    const commit = await at.save(`phase ${n}`), { out } = await at.step('check.sh', ...FULL, { code: n === 1 ? 1 : 0 })
    expect(out).toContain('Workflow state, approvals, and evidence are consistent')
    expect(at.calls()).toContain(`delivery ${commit}`)
    if (n === 1) {
      expect(out).toContain('[FAIL] sail-delivery')
      expect(passes()).toEqual([])
    } else {
      expect(out).toContain('All checks passed')
      const rows = passes()
      expect(rows).toEqual([expect.objectContaining({ commit })])
      at.judged(rows[0])
    }
  }
  expect([at.called('on_phase_complete'), at.called('phase')]).toEqual([6, 6])
}

/** A hook that fails and a person who goes on, the review, and the merge in the main line. Without the review or the merge it is not done. */
export async function receive(at) {
  const event = ['--event', 'on_review_start'], review = ['--decision', 'approved', '--reviewer', 'Kim', '--evidence-ref', 'notes']
  await at.flow('run-hook', ...event, { code: 1 })
  expect(at.state().pending_hook.error).toContain('reviewer unavailable')
  await at.flow('recover', ...event, '--authorized-by', 'Ada', '--evidence-ref', 'resolved')
  expect([at.state().pending_hook, at.called('on_review_start')]).toEqual([undefined, 1])
  expect((await at.flow('review', ...review, '--only-records', { code: 1 })).err).toContain('sail.txt')
  expect(at.proof()).not.toHaveProperty('review')
  await at.flow('review', ...review)
  expect(at.proof().review.revision).toBe(await at.head(BRANCH))
  expect((await at.flow('validate', ...DONE, { code: 1 })).err).toContain('has not received')
  await at.save('review')
  await at.g('switch', '-q', 'main')
  await at.g('merge', '--no-ff', '-qm', 'receive work', BRANCH)
  expect(at.calls()).toContain(`full ${at.proof().review.revision}`)
}

export async function close(at) {
  await at.flow('validate', ...DONE)
  await at.flow('transition', ...DONE)
  expect([at.state().status, at.called('on_feature_done')]).toEqual(['done', 1])
  expect(at.proof().closed.checks).toMatchObject({ full: true, commit: await at.head('main') })
  await at.save('done')
  await at.step('workflow-check')
}

/** What the project has at the end, without what is of a moment: clocks, processes and the name of each run. `names`: each commit by what it is. */
export async function audit(at, names) {
  const merged = Object.values(names).includes('merge'), started = {}, proof = at.proof()
  const events = at.events().map(({ at: _, seconds, pid, since, run, ...row }) => {
    if ('commit' in row) row.commit = names[row.commit] ?? `unknown ${row.commit}`
    if (row.event === 'verification started') started[run] = row.commit
    if (row.event === 'verification finished') {
      expect(started[run]).toBe(row.commit)
      delete started[run]
    }
    return row
  })
  expect(started).toEqual({})
  expect(events.filter((row) => row.event === 'feature transitioned').map((row) => row.to)).toEqual(['spec_ready', 'in_progress', 'done'])
  if (merged) expect(events.filter((row) => row.event === 'merge finished').map((row) => [row.commit, row.result])).toEqual([['merge', 'merged'], ['conflict', 'refused']])
  expect(await at.g('status', '--porcelain')).toBe('')
  expect(await at.g('show', 'main:sail.txt')).toBe('wind')
  expect(await at.g('show', `main:${PROOF}`)).toBe(JSON.stringify(proof, null, 2))
  expect(JSON.parse(await at.g('show', `main:${LIST}`))).toEqual(at.states.at(-1))
  const main = (await at.g('diff', '--name-status', merged ? 'main~3' : 'main~2', 'main')).split('\n')
  delete proof.since
  for (const name of ['at', 'revision', 'code']) delete proof.review[name]
  for (const name of ['at', 'commit']) delete proof.closed.checks[name]
  delete proof.closed.merged.commit
  const same = (one, two) => JSON.stringify(one) === JSON.stringify(two)
  return {
    codes: at.codes, records: Object.fromEntries(at.states.map((state, n) => [n, state]).filter(([n, state]) => !n || !same(state, at.states[n - 1]))),
    events, proof, main, calls: at.calls().map((line) => line.split(' ')[0]),
  }
}
