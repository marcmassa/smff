// FEAT-027, phase 3: the map of a project, and what each sub-agent was given, as the panel gives them to its page.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { appendFileSync, chmodSync, mkdirSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { begin, end, git, open, person } from './rs-panel.js'

beforeAll(begin, 280_000)
afterAll(end)

const put = (file, text) => { mkdirSync(join(file, '..'), { recursive: true }); writeFileSync(file, text) }
const HOUR = 3600, now = Math.floor(Date.now() / 1000), iso = (at) => new Date(at * 1000).toISOString().replace(/\.\d+Z/, 'Z')
const TASKS = (one, two) => `# Tasks\n\n## Phase 1 — The core\n\n${one}- [${two[0]}] **T1** — Reads \`a_b\` _(R1)_\n- [${two[1]}] **T2** — Tests\n\n## Phase 2 — The web\n\n*Owns:* \`web/{a,b}.js\`, the rest of \`none/\`\n\n- [ ] **T3** — <b>Draws</b>\n`

/** A person whose project has two pieces, `web` and `core`, and a git that keeps what it was asked. */
function mapped(name) {
  const who = person(name), { home, shop } = who, asked = join(home, 'asked'), own = Bun.which('git')
  put(join(shop, '.agents/schemas/modules.json'), '{"format_version": 1, "gates": 1, "modules": {"insight": {"purpose": "x", "paths": ["docs/told.md"], "settings": [], "commands": []}}}')
  put(join(shop, 'docs/told.md'), 'x')
  put(join(shop, 'web/package.json'), '{"name": "web", "dependencies": {"react": "1", "core": "workspace:*"}}')
  put(join(shop, 'core/package.json'), '{"name": "core"}')
  put(join(shop, 'package.json'), '{"name": "shop", "private": true, "workspaces": ["web", "core"]}')
  put(join(shop, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "sample", "status": "in_progress", "sdd": true}]}')
  put(join(shop, 'specs/F-1-sample/tasks.md'), TASKS('', '  '))
  git(who, shop, 'checkout', '-q', '-B', 'main')
  git(who, shop, 'add', '.')
  git(who, shop, 'commit', '-qm', 'the start')
  put(join(home, 'bin/git'), `#!/bin/sh\necho "$@" >> '${asked}'\ncase "$*" in *'--name-only --relative'*) [ ! -e '${home}/bad' ] || exit 1;; esac\nexec '${own}' "$@"\n`)
  chmodSync(join(home, 'bin/git'), 0o755)
  const count = (word) => readFileSync(asked, 'utf8').split('\n').filter((line) => line.includes(shop) && line.includes(word)).length
  return { ...who, count, env: { ...who.env, PATH: `${join(home, 'bin')}:${process.env.PATH}` } }
}
const map = (root) => `/map?project=${encodeURIComponent(root)}`

test('r1 r9 the map of a project of the list, read again only when it changes', async () => {
  const who = mapped('map'), { home, shop, count } = who, { send, address } = await open(who)
  const { status, said } = await send(map(shop))
  expect(status).toBe(200)
  expect(said.pieces.map(({ id, kind }) => [id, kind])).toEqual([['web', 'ui'], ['core', 'module']])
  expect(said.uses).toEqual([['web', 'core', 'declared']])
  expect(said.pieces[1]).toMatchObject({ last: { text: 'the start' }, files: 1 })
  expect(said.pieces[1].days[20]).toBe(1)
  expect((await fetch(address + map(shop))).status).toBe(403)
  expect((await send(map(home))).status).toBe(404)

  const reads = () => [count('ls-files -z'), count('--name-only --relative')], before = reads()
  expect(before).toEqual([1, 1])
  await send('/data')
  expect((await send(map(shop))).said).toEqual(said)
  expect(reads()).toEqual(before)
  // A file that declares, without a commit: the commits are the same, and are not asked for.
  put(join(shop, 'web/package.json'), '{"name": "web", "dependencies": {"react": "1"}}')
  expect((await send(map(shop))).said.uses).toEqual([])
  expect(reads()).toEqual([2, 1])
  put(join(shop, '.agents/agentic.json'), '{"version": 1, "map": {"names": {"core": "The core"}}}')
  expect((await send(map(shop))).said.pieces.map(({ name }) => name).sort()).toEqual(['The core', 'web'])
  put(join(shop, 'core/a.js'), '')
  git(who, shop, 'add', 'core')
  git(who, shop, 'commit', '-qm', 'more')
  expect((await send(map(shop))).said.pieces.find(({ id }) => id === 'core')).toMatchObject({ files: 2, last: { text: 'more' } })
  // A link is named and is not followed.
  put(join(home, 'secret.json'), '{"name": "secret"}')
  rmSync(join(shop, 'core/package.json'))
  symlinkSync(join(home, 'secret.json'), join(shop, 'core/package.json'))
  expect((await send(map(shop))).said.problems).toEqual([{ file: 'core/package.json', why: 'closed' }])
}, 60_000)

test('r1 a git log that fails is named, the rest is drawn meanwhile, and it is asked for again', async () => {
  const who = mapped('fails'), { home, shop, count } = who, core = ({ said }) => said.pieces.find(({ id }) => id === 'core')
  put(join(home, 'bad'), '')
  const { send } = await open(who), failed = await send(map(shop))
  expect(failed.said.problems).toEqual([{ file: '.git', why: 'other' }])
  expect(core(failed).last).toBe(null)
  // The next one has the same at once: a slow Git that always fails would never leave a map.
  const asked = count('--name-only --relative')
  expect((await send(map(shop))).said).toEqual(failed.said)
  expect(count('--name-only --relative')).toBe(asked)
  rmSync(join(home, 'bad'))
  put(join(shop, 'core/c.js'), '')
  git(who, shop, 'add', 'core')
  git(who, shop, 'commit', '-qm', 'another')
  const then = await send(map(shop))
  expect(then.said.problems).toEqual([])
  expect(core(then).last.text).toBe('another')
}, 60_000)

test('r3 r6 r7 what each sub-agent was given, now and in the past, and nothing that is not recorded', async () => {
  const who = mapped('given'), { home, shop } = who, tree = join(realpathSync(home), 'code/work')
  git(who, shop, 'worktree', 'add', '-q', '-b', 'feat/F-1-sample', tree)
  const marked = now - 2 * HOUR, tasks = join(tree, 'specs/F-1-sample/tasks.md')
  put(tasks, TASKS('', 'x '))
  put(join(tree, 'core/b.js'), '')
  git(who, tree, 'add', '.')
  git({ env: { ...who.env, GIT_COMMITTER_DATE: `${marked} +0000` } }, tree, 'commit', '-qm', 'T1')
  put(tasks, TASKS('', 'xx')) // not committed
  const log = join(shop, '.git/smff'), line = (at, event, more) => `${JSON.stringify({ v: 1, at: iso(at), event, agent: 'claude-code', ...more })}\n`
  const session = 'a'.repeat(12), id = (one) => one.repeat(12), agent = (at, one, more) => line(at, 'agent started', { session, id: id(one), ...more })
  const handed = (at, phase) => line(at, 'phase checked', { feature: 'F-1', phase, phases: 2, result: 'build' })
  put(join(log, 'activity.jsonl'), [
    handed(now - 900, 1), agent(now - 890, 'b'), line(now - 800, 'agent finished', { session, id: id('b') }),
    handed(now - 500, 2), agent(now - 490, 'c', { feature: 'F-1' }), agent(now - 480, 'g', { feature: 'F-1', type: 'reviewer' }), agent(now - 100, 'd'), agent(now - 90, 'e'),
  ].join(''))
  const title = '<b>Look</b> for it'
  put(join(log, 'titles.jsonl'), `${JSON.stringify({ at: iso(now - 100), session, id: id('d'), title })}\n${['c', 'g'].map((one) => JSON.stringify({ at: iso(now - 100), session, id: id(one), title: one === 'c' ? 'F-9 phase 1: another' : 'Phase 1 of F-1' })).join('\n')}\n`)
  const { send } = await open(who)
  const all = async () => Object.fromEntries((await send('/agents')).said.projects.find(({ root }) => root === shop).agents.filter(({ kind }) => kind === 'agent').map((one) => [one.id[0], one]))
  const { b, c, d, e, g } = await all()
  const reads = () => who.count('rev-parse --absolute-git-dir --revs-only --quiet HEAD')
  expect(reads()).toBe(1)
  expect(b).toMatchObject({
    feature: 'F-1', given: null, pieces: [{ id: 'core', name: 'core' }], pieces_source: 'deduced',
    tasks: { phase: 1, of: 2, title: 'Phase 1 — The core', source: 'deduced', list: [{ text: 'Reads a_b (R1)', done: true, at: marked }, { text: 'Tests', done: true, at: null }] },
  })
  expect(c).toMatchObject({ pieces: [{ id: 'web', name: 'web' }], pieces_source: 'declared', tasks: { phase: 2, list: [{ text: '<b>Draws</b>', done: false, at: null }] } })
  expect(g).toMatchObject({ feature: 'F-1', work: 'review', given: 'Phase 1 of F-1', tasks: null })
  expect(d).toMatchObject({ feature: null, given: title, pieces: [], pieces_source: null, tasks: null })
  expect(e).toMatchObject({ given: null, pieces: [], pieces_source: null, tasks: null })

  // What another worktree does not have committed is seen at once; and a project that turns the titles off shows none.
  put(join(tree, 'web/new.js'), '')
  put(join(shop, '.agents/agentic.json'), '{"version": 1, "activity": {"titles": false}}')
  appendFileSync(join(log, 'activity.jsonl'), agent(now - 80, 'f'))
  await send('/data')
  const then = await all()
  expect(reads()).toBe(2)
  expect(then.b.pieces.map(({ id }) => id)).toEqual(['web', 'core'])
  expect(then.d.given).toBe(null)
}, 60_000)
