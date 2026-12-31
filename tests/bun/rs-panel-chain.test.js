// FEAT-028, phase 3: the chain of a feature, as the panel gives it to its page.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { appendFileSync, chmodSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { begin, end, git, open, person } from './rs-panel.js'

beforeAll(begin, 280_000)
afterAll(end)

const put = (file, text) => { mkdirSync(join(file, '..'), { recursive: true }); writeFileSync(file, text) }
const now = Math.floor(Date.now() / 1000), MINUTE = 60, START = now - 300 * MINUTE, iso = (at) => new Date(at * 1000).toISOString().replace(/\.\d+Z/, 'Z')
const TASKS = (one, two) => `# Tasks\n\n## Phase 1 — The core\n\n*Owns:* \`core/\`\n\n- [${one}] **T1** — Reads\n\n## Phase 2 — The web\n\n*Owns:* \`web/\`\n\n- [${two}] **T2** — Draws\n\n## Closure\n\n- [ ] **T3** — Reviewed\n`
const line = (minute, event, more) => `${JSON.stringify({ v: 1, at: iso(START + minute * MINUTE), event, agent: 'claude-code', feature: 'F-1', ...more })}\n`
const chain = (root, feature = 'F-1') => `/chain?project=${encodeURIComponent(root)}&feature=${feature}`

/** A project whose feature is built in a worktree, with its log, and a git that keeps what it was asked. */
function built(name) {
  const who = person(name), { home, shop } = who, asked = join(home, 'asked'), own = Bun.which('git')
  const tree = join(realpathSync(home), 'code/work'), log = join(shop, '.git/smff/activity.jsonl'), tasks = 'specs/F-1-sample/tasks.md'
  const save = (root, minute, text) => {
    git(who, root, 'add', '.')
    git({ env: { ...who.env, GIT_COMMITTER_DATE: `${START + minute * MINUTE} +0000` } }, root, 'commit', '-qm', text)
  }
  put(join(shop, '.agents/schemas/modules.json'), '{"format_version": 1, "gates": 1, "modules": {"insight": {"purpose": "x", "paths": ["docs/told.md"], "settings": [], "commands": []}}}')
  put(join(shop, 'docs/told.md'), 'x')
  put(join(shop, '.agents/agentic.json'), '{"version": 1, "quality_checks": [{"name": "lint", "run": "true", "when": ["phase"]}]}')
  for (const piece of ['web', 'core']) put(join(shop, piece, 'package.json'), JSON.stringify({ name: piece }))
  put(join(shop, 'package.json'), '{"name": "shop", "private": true, "workspaces": ["web", "core"]}')
  put(join(shop, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "sample", "status": "in_progress", "sdd": true}, {"id": "F-2", "name": "other", "status": "pending", "sdd": true}]}')
  put(join(shop, tasks), TASKS(' ', ' '))
  git(who, shop, 'checkout', '-q', '-B', 'main')
  save(shop, 0, 'the start')
  git(who, shop, 'worktree', 'add', '-q', '-b', 'feat/sample', tree)
  put(join(tree, tasks), TASKS('x', ' '))
  save(tree, 60, 'T1')
  put(log, [
    line(5, 'spec started'), line(10, 'feature transitioned', { from: 'pending', to: 'spec_ready' }),
    line(30, 'approval recorded'), line(30, 'feature transitioned', { from: 'spec_ready', to: 'in_progress' }),
    line(40, 'phase checked', { phase: 1, phases: 2, result: 'build' }), line(61, 'phase checked', { phase: 1, phases: 2, result: 'pass' }),
    line(90, 'phase checked', { phase: 2, phases: 2, result: 'build' }),
  ].join(''))
  put(join(home, 'bin/git'), `#!/bin/sh\necho "$@" >> '${asked}'\nexec '${own}' "$@"\n`)
  chmodSync(join(home, 'bin/git'), 0o755)
  // Only to work out a chain, or a map, is the index looked for.
  const worked = () => readFileSync(asked, 'utf8').split('\n').filter((one) => one.includes(shop) && one.includes('--absolute-git-dir')).length
  return { ...who, tree, log, tasks: join(tree, tasks), save, worked, env: { ...who.env, PATH: `${join(home, 'bin')}:${process.env.PATH}` } }
}

test('r1 r2 the chain of a feature that is built in a worktree, only of the list and only with the secret', async () => {
  const who = built('whole'), { home, shop, tree, log } = who, session = 'a'.repeat(12), id = (one) => one.repeat(12)
  // By hand, only a title says whose an agent is. One that is asked to go on is the same agent.
  const agent = (minute, one, event = 'agent started') => line(minute, event, { feature: null, session, id: id(one) })
  appendFileSync(log, agent(100, 'b') + agent(101, 'b', 'agent finished') + agent(102, 'b') + agent(103, 'c') + agent(104, 'd'))
  const titles = { b: 'F-1 phase 2: the web', c: 'F-12 phase 2: another', d: 'Look for phase 2 of F-1' }
  put(join(log, '../titles.jsonl'), Object.entries(titles).map(([one, title]) => `${JSON.stringify({ at: iso(START), session, id: id(one), title })}\n`).join(''))
  const { send, address } = await open(who)
  const state = () => [shop, tree].map((root) => git(who, root, 'status', '--porcelain', '--ignored')), before = state()
  const { status, said } = await send(chain(shop))
  expect(status).toBe(200)
  const at = (minute) => START + minute * MINUTE
  expect(said.steps.slice(0, 4)).toMatchObject([
    { id: 'spec', state: 'done', from: at(5), to: at(10), source: 'log' },
    { id: 'approval', state: 'done', from: at(10), to: at(30) },
    { id: 'phase-1', n: 1, title: 'Phase 1 — The core', state: 'done', from: at(40), to: at(61), source: 'log', tasks: [1, 1], pieces: [{ id: 'core', name: 'core' }], agents: null, checks: 'pass' },
    { id: 'phase-2', state: 'now', from: at(90), to: null, tasks: [0, 1], pieces: [{ id: 'web', name: 'web' }], agents: 1, checks: null },
  ])
  expect(said).toMatchObject({ branches: ['feat/sample'], next: { do: 'build', who: 'agent', command: '/implement F-1' } })
  expect(said.waits[0]).toEqual({ after: 'spec', seconds: 20 * MINUTE, for: 'person' })
  expect((await send(chain(shop, 'F-2'))).said.next.do).toBe('spec')

  expect((await fetch(address + chain(shop))).status).toBe(403)
  for (const path of [chain(home), chain(shop, 'F-9'), `/chain?project=${encodeURIComponent(shop)}`, '/chain?feature=F-1', '/chain']) expect((await send(path)).status).toBe(404)
  expect(state()).toEqual(before)
}, 60_000)

test('r7 a chain is worked out again only when its log, its tasks or its branches change', async () => {
  const who = built('kept'), { shop, log, tasks, tree, save, worked } = who, { send } = await open(who)
  const phase = async (n) => (await send(chain(shop))).said.steps.find(({ id }) => id === `phase-${n}`)
  const again = async () => { await send('/data'); return (await send(chain(shop))).said }
  const first = await again(), once = worked()
  expect(await again()).toEqual(first)
  // The list of features of another worktree is of the project, and not of this feature.
  put(join(shop, 'notes.txt'), 'x')
  put(join(shop, 'specs/F-2-other/requirements.md'), '# R\n')
  expect(await again()).toEqual(first)
  expect(worked()).toBe(once)

  put(tasks, TASKS('x', 'x')) // not committed: nobody knows when
  expect(await phase(2)).toMatchObject({ state: 'done', tasks: [1, 1], to: null })
  save(tree, 120, 'T2')
  await send('/data')
  expect(await phase(2)).toMatchObject({ to: START + 120 * MINUTE, source: 'deduced' })
  appendFileSync(log, line(121, 'phase checked', { phase: 2, phases: 2, result: 'pass' }) + line(130, 'review started', {}))
  const last = await again()
  expect(last.steps.find(({ id }) => id === 'phase-2')).toMatchObject({ to: START + 121 * MINUTE, source: 'log', checks: 'pass' })
  expect(last.steps.find(({ kind }) => kind === 'review')).toMatchObject({ state: 'now', from: START + 130 * MINUTE })
  expect(last.digest).not.toBe(first.digest)
  expect(worked()).toBe(once + 3)
}, 60_000)

test('r7 a title that came later and a map that changed are seen, and nothing else has to change for it', async () => {
  const who = built('later'), { shop, log, worked } = who, session = 'a'.repeat(12), id = 'b'.repeat(12)
  appendFileSync(log, line(100, 'agent started', { feature: null, session, id, type: 'implementer' }))
  const { send } = await open(who)
  const phase = async () => (await send(chain(shop))).said.steps.find((one) => one.id === 'phase-2')
  expect(await phase()).toMatchObject({ agents: null, pieces: [{ id: 'web' }] })
  put(join(log, '../titles.jsonl'), `${JSON.stringify({ at: iso(START), session, id, title: 'F-1 phase 2: the web' })}\n`)
  expect(await phase()).toMatchObject({ agents: 1 })
  put(join(shop, 'web/package.json'), '{}')
  put(join(shop, 'package.json'), '{"name": "shop", "private": true, "workspaces": ["core"]}')
  expect((await phase()).pieces).not.toMatchObject([{ id: 'web' }])
  const once = worked()
  await phase()
  expect(worked()).toBe(once)
}, 60_000)
