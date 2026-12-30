// FEAT-025, phase 19. R3: `init --plan`, `--apply`, `--pending` and `--validate`, by the contract setup.md. An agent answers what they
// ask, and then nothing of the template is left in the project; what is left on purpose is found.
import { beforeAll, expect, test } from 'bun:test'
import { appendFileSync, chmodSync, existsSync, readdirSync, rmSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { all, answer, change, CLIS, fresh, place, prepare, program, project, put, read, render } from './setup.js'

prepare()
const init = (root, ...words) => render(root, 'init', ...words)
const manifest = (root) => JSON.parse(read(root, '.agents/agentic.json'))
const files = (root) => readdirSync(root, { recursive: true, withFileTypes: true }).filter((one) => one.isFile()).map((one) => join(one.parentPath, one.name).slice(root.length + 1)).sort()
/** What each file says; not what a kill can leave half written, which update cleans. */
const said = (root) => Object.fromEntries(files(root).filter((name) => !name.endsWith('.tmp')).map((name) => [name, read(root, name)]))
const ROLES = '.agents/subagents', HOOK = 'hooks/on-check-pass_ci.sh'
const ANSWERS = ['--clis', 'claude-code,opencode', '--implementer', 'python=**/*.py,tests/**', '--add', 'reviewer']
let answered
beforeAll(async () => {
  answered = project({ from: fresh })
  await answer(answered)
})
const written = (how) => project({ ...how, from: answered })

test('r3 with whole answers nothing of the template is left, and what is left on purpose is found', async () => {
  const root = written(), done = await init(root, '--apply', ...ANSWERS)
  expect(done).toMatchObject({ code: 0, err: '' })
  expect(done.out).toStartWith('init --apply: sub-agents: architect-qa, python-implementer, reviewer | CLIs: claude-code, opencode\ninit: COMPLETE')
  expect(done.out.length).toBeLessThan(400)
  const shaped = manifest(root)
  expect(Object.keys(shaped).filter((key) => key.startsWith('_template'))).toEqual([])
  expect(JSON.stringify(shaped.subagents)).not.toMatch(/_lifecycle|_intent|category/)
  expect([shaped.default_agent, shaped.target_clis, shaped.subagents.map((one) => one.mode)]).toEqual(['architect-qa', ['claude-code', 'opencode'], ['primary', 'subagent', 'subagent']])
  expect(shaped.subagents[1].permission.edit).toEqual({ 'specs/**': 'deny', 'feature_list.json': 'ask', '**/*.py': 'allow', 'tests/**': 'allow', '*': 'ask' })
  // agent-template is what a render makes the card of a new role from, and no role.
  expect(readdirSync(join(root, ROLES)).sort()).toEqual(['agent-template', 'architect-qa', 'python-implementer', 'reviewer'])
  expect(readdirSync(join(root, 'hooks'))).toEqual(['run-hooks.sh'])
  const theirs = files(root).filter((name) => /^(PROJECT|README|DESIGN)\.md$|^(steering|progress|\.claude|hooks)\/|^feature_list|^opencode/.test(name) || name.startsWith(ROLES) && !name.includes('agent-template'))
  expect(theirs.length).toBeGreaterThan(20)
  for (const name of theirs.filter((name) => name !== 'progress/progress.md')) expect([name, read(root, name).match(/^<!-- *smff:write|agent-template|\{YYYY|TODO: |\[(Describe|One or two|A concrete)|^(name|agent): implementer$|\{\{/m)?.[0]]).toEqual([name, undefined])

  const before = all(root)
  expect(await init(root, '--pending')).toEqual({ code: 0, out: 'init: nothing left to write\n', err: '' })
  expect(await init(root, '--validate')).toMatchObject({ code: 0, err: '', out: expect.not.stringContaining('WARNINGS') })
  for (const cli of ['claude-code', 'opencode']) expect((await render(root, cli)).code).toBe(0)
  expect(all(root)).toEqual(before)

  // A placeholder, the name of the project, an example role in the manifest and one in the roles.
  appendFileSync(join(root, 'README.md'), '<!-- smff:write What it is for -->\n')
  put(root, 'feature_list.json', read(root, 'feature_list.json').replace('"project": "sample"', '"project": "smff:write Its name"'))
  const pending = await init(root, '--pending')
  expect(pending.code).toBe(1)
  expect(pending.out).toMatch(/^README\.md:\d+: What it is for\nfeature_list\.json:\d+: Its name\ninit: 2 places to write\n$/)
  put(root, `${ROLES}/harness/SUBAGENT.md`, 'an example')
  expect(await init(root, '--validate')).toMatchObject({ code: 0, out: expect.stringContaining(`${ROLES}/harness/SUBAGENT.md: this role is in no list`) })
  const keep = manifest(fresh)
  change(root, (m) => { m._template_hooks_examples = keep._template_hooks_examples; m.subagents[0]._intent = 'x' })
  const wrong = await init(root, '--validate')
  expect([wrong.code, wrong.out]).toEqual([1, expect.stringContaining("it has '_intent'")])
  expect(wrong.out).toContain('_template_hooks_examples is of the template')
  change(root, (m) => { delete m.subagents[0]._intent; m._template_subagents_examples = keep._template_subagents_examples })
  expect(await init(root, '--validate')).toMatchObject({ code: 1, out: expect.stringContaining('take _template_subagents_examples out') })
}, 60_000)

test('s10 a role that comes without its text is told until somebody writes it', async () => {
  const root = written()
  const done = await init(root, '--apply', '--clis', 'cursor', '--add', 'cloud-architect'), soul = `${ROLES}/cloud-architect/SOUL.md`
  expect([done.code, done.out]).toEqual([0, expect.stringContaining(`placeholders to replace (generated from agent-template): ${ROLES}/cloud-architect/SUBAGENT.md, ${soul}`)])
  expect(await init(root, '--pending')).toMatchObject({ code: 0, err: expect.stringContaining(`WARN: ${soul}:`) })
  for (const name of ['SUBAGENT.md', 'SOUL.md']) put(root, `${ROLES}/cloud-architect/${name}`, 'Written.\n- [ ] `./check.sh --quiet` passes.\n')
  expect(await init(root, '--pending')).toMatchObject({ code: 0, err: '' })
})

test('s9 a wrong answer refuses before anything is written', async () => {
  const root = written(), before = all(root)
  for (const [words, why] of [
    [[], '--clis is required'], [['--clis', 'cursor,nope'], 'unknown CLI(s): nope'], [['--clis', 'cursor', '--implementer', 'python'], 'is not <language>=<glob>'],
    [['--clis', 'cursor', '--implementer', '../x=**'], 'is not <language>=<glob>'], [['--clis', 'cursor', '--implementer', 'go=../**'], 'outside the project'],
    [['--clis', 'cursor', '--add', 'architect-qa'], 'not an optional role'], [['--clis', 'cursor', '--implementer', 'go=a', '--implementer', 'go=b'], 'duplicate'], [['--clis', 'cursor', '--al'], 'unknown init --apply option'],
  ]) expect(await init(root, '--apply', ...words)).toMatchObject({ code: 1, out: '', err: expect.stringContaining(why) })
  expect(await init(root, '--apply', ...ANSWERS, '--dry-run')).toMatchObject({ code: 0, out: expect.stringContaining('nothing written') })
  expect(all(root)).toEqual(before)

  // The brief comes first, and an apply does not go over another one.
  const unwritten = project({ from: fresh }), untouched = all(unwritten)
  expect(await init(unwritten, '--apply', ...ANSWERS)).toMatchObject({ code: 1, err: expect.stringContaining('PROJECT.md, comes first') })
  expect(all(unwritten)).toEqual(untouched)
  expect((await init(root, '--apply', ...ANSWERS)).code).toBe(0)
  const done = all(root)
  expect(await init(root, '--apply', ...ANSWERS)).toMatchObject({ code: 1, err: expect.stringContaining('only runs on a FRESH manifest') })
  expect(all(root)).toEqual(done)
}, 60_000)

test('s1 s7 a file of the person is not written over, nor a link followed', async () => {
  const root = written()
  put(root, '.claude/settings.json', '{"mine": 1}')
  put(place, 'outside/keep.txt', 'theirs')
  symlinkSync(join(place, 'outside'), join(root, ROLES, 'python-implementer'))
  let before = all(root), refused = await init(root, '--apply', ...ANSWERS)
  expect([refused.code, refused.err]).toEqual([1, expect.stringContaining('python-implementer')])
  expect([all(root), readdirSync(join(place, 'outside'))]).toEqual([before, ['keep.txt']])
  rmSync(join(root, ROLES, 'python-implementer'))
  before = all(root)
  refused = await init(root, '--apply', ...ANSWERS)
  expect([refused.code, refused.err]).toEqual([1, expect.stringContaining('.claude/settings.json')])
  expect(all(root)).toEqual(before)

  rmSync(join(root, '.claude'), { recursive: true })
  const mine = { [`${ROLES}/python-implementer/SUBAGENT.md`]: 'my card\n', [`${ROLES}/spec-author/SUBAGENT.md`]: 'my author\n', [HOOK]: 'my hook\n', 'hooks/on-mine.sh': 'mine\n', '.gemini/mine.md': 'mine\n' }
  for (const [name, content] of Object.entries(mine)) put(root, name, content)
  const done = await init(root, '--apply', ...ANSWERS)
  expect([done.code, done.err]).toEqual([0, expect.stringContaining('python-implementer/SUBAGENT.md was there already')])
  for (const [name, content] of Object.entries(mine)) expect([name, read(root, name)]).toEqual([name, content])
  for (const name of [`${ROLES}/spec-author/SUBAGENT.md`, HOOK, 'hooks/on-mine.sh']) expect(done.out).toContain(name)
}, 60_000)

test('s9 an apply that is cut anywhere can be made again, and it ends the same', async () => {
  const whole = written(), began = performance.now()
  expect((await init(whole, '--apply', ...ANSWERS)).code).toBe(0)
  const time = performance.now() - began, wanted = said(whole)
  let cut = 0
  for (let part = 1; part <= 12; part++) {
    const root = written()
    const child = Bun.spawn([program, 'init', '--root', root, '--apply', ...ANSWERS], { stdout: 'ignore', stderr: 'ignore' })
    await Bun.sleep(time * part / 12)
    child.kill('SIGKILL')
    await child.exited
    const shaped = manifest(root).subagents.length > 0
    cut += child.signalCode === 'SIGKILL' && !shaped && existsSync(join(root, ROLES, 'python-implementer'))
    // Once the manifest is written the project is shaped, and a render ends it.
    const again = shaped ? await render(root, 'opencode') : await init(root, '--apply', ...ANSWERS)
    expect([part, again.code, again.err]).toEqual([part, 0, ''])
    expect(said(root)).toEqual(wanted)
  }
  console.log(`cut between the first file and the manifest: ${cut} of 12`)

  // A place that cannot be written stops it in the middle, always; and then the answers can be others.
  const root = written()
  put(root, '.claude/keep.txt', 'mine')
  chmodSync(join(root, '.claude'), 0o500)
  const stopped = await init(root, '--apply', '--clis', 'opencode,claude-code')
  chmodSync(join(root, '.claude'), 0o700)
  expect([stopped.code, stopped.err]).toEqual([1, expect.stringContaining('The manifest was not changed')])
  expect([existsSync(join(root, 'opencode.json')), manifest(root).subagents]).toEqual([true, []])
  expect((await init(root, '--apply', ...ANSWERS)).code).toBe(0)
  rmSync(join(root, '.claude/keep.txt'))
  expect(said(root)).toEqual(wanted)
}, 120_000)

test('r3 the plan proposes an order from the files of the project, and writes nothing', async () => {
  const root = written()
  put(root, 'part/Cargo.toml', '')
  put(root, 'main.tf', '')
  // What Git ignores is not of the project.
  put(root, 'node_modules/one/go.mod', '')
  put(root, '.codex/any', '')
  const before = all(root)
  const plan = await init(root, '--plan')
  expect([plan.code, plan.out]).toEqual([0, expect.stringContaining("--implementer 'rust=**/*.rs'")])
  expect(plan.out).toContain("--implementer 'terraform=**/*.tf'")
  expect(plan.out).not.toContain('go=')
  expect(all(root)).toEqual(before)
}, 60_000)
