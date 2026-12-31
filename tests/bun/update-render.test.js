// FEAT-025, phase 23: `--render` and `update-remove` in Rust, by the contract update.md. A render, also one of a person in between, loses
// nothing of the person; what cannot be undone is said; and what renders does nothing while an update is not finished.
import { beforeAll, expect, test } from 'bun:test'
import { appendFileSync, existsSync, linkSync, readdirSync, rmSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { ROOT, run } from './git.js'
import { change, put, read } from './setup.js'
import { BACKUPS, INVENTORY, older, place, plan, prepare, program, programs, record, smff, store, whole } from './update.js'

const AGENT = '.claude/agents/implementer.md', TEMPLATE = '.agents/adapters/claude-code/claude-agents/_template.md.tmpl', COMMAND = '.claude/commands/status.md', RECORD = '.harness/generated.json', CATALOGUE = '.agents/schemas/modules.json'
let old, env

prepare()
beforeAll(async () => {
  env = store()
  old = older()
  const shape = (root) => change(root, (m) => { m.subagents = m._template_subagents_examples.filter((one) => one.name === 'implementer').map(({ _lifecycle, _intent, category, ...one }) => one) })
  shape(old)
  // What the renders read changes with this update.
  put(old, TEMPLATE, `${read(whole, TEMPLATE)}\nthe text of before\n`)
  record(old, (files) => { files[TEMPLATE].sha256 = new Bun.CryptoHasher('sha256').update(read(old, TEMPLATE)).digest('hex') })
  programs((await plan(old, whole, env)).notes)
}, 60_000)

const render = (root, ...words) => run(root, program, words[0], '--root', root, ...words.slice(1))
const project = async (...clis) => {
  const root = join(place, `r${Math.random()}`)
  await Bun.$`cp -RPp ${old} ${root}`
  for (const cli of clis) expect(await render(root, cli)).toMatchObject({ code: 0 })
  return root
}
const planned = async (root) => { const said = await smff('update-plan', [root, '--release', whole, '--render', '--json'], env); expect(said.err).toBe(''); return JSON.parse(said.out) }
const apply = (root, digest, during) => smff('update-apply', [root, '--plan', digest, '--release', whole, '--render'], env, during)
const applied = async (root) => { const said = await apply(root, (await planned(root)).plan_digest); expect([said.code, said.err]).toEqual([0, '']); return JSON.parse(said.out) }
const restore = (root, ...more) => smff('update-restore', [root, ...more], env)
/** All but the copies. */
const files = async (root) => (await Bun.$`cd ${root} && find . -path ./.harness/backups -prune -o -type f -exec shasum {} + | sort -k2`.text())

test('r11 c11 somebody renders between the plan and the apply, or between the update and its undoing: nothing of theirs is lost', async () => {
  const root = await project('claude-code')
  appendFileSync(join(root, AGENT), 'mine\n')
  const mine = read(root, AGENT), first = await planned(root)
  expect(first.render).toMatchObject({ clis: ['claude-code'], edited: { [AGENT]: expect.any(String) } })
  // The plan was of the edit, and a render has moved it aside.
  expect(await render(root, 'claude-code')).toMatchObject({ code: 0 })
  const then = await files(root)
  expect(await apply(root, first.plan_digest)).toMatchObject({ code: 3, err: expect.stringContaining('nothing was applied') })
  expect([await files(root), read(root, `.harness/cleaned/${AGENT}`)]).toEqual([then, mine])
  const second = await planned(root)
  expect(await render(root, 'gemini-cli')).toMatchObject({ code: 0 })
  expect(await apply(root, second.plan_digest)).toMatchObject({ code: 3 })

  put(root, AGENT, mine)
  const before = await files(root), said = await applied(root)
  expect(said.rendered).toMatchObject({ clis: ['gemini-cli', 'claude-code'], replaced: [AGENT] })
  expect(said.version.accepted).toBe(true)
  expect([read(root, AGENT).includes('the text of before'), read(root, `${said.backup}/generated/${AGENT}`)]).toEqual([false, mine])
  // Now one of them again, and another that the update did not have. And they edit two.
  put(root, 'steering/mine.md', 'mine')
  expect(await render(root, 'claude-code')).toMatchObject({ code: 0 })
  expect(await render(root, 'opencode')).toMatchObject({ code: 0 })
  // The render of the update did not change the second one: undoing leaves it.
  for (const name of [AGENT, COMMAND]) appendFileSync(join(root, name), 'after\n')
  const edited = read(root, AGENT), now = await files(root)
  expect(await restore(root)).toMatchObject({ code: 1, err: expect.stringContaining(AGENT) })
  expect(await files(root)).toBe(now)
  const undone = JSON.parse((await restore(root, '--overwrite-edits')).out), copies = `${BACKUPS}/${said.applied}.restored-1/edited`
  expect([read(root, `${copies}/${AGENT}`), read(root, COMMAND).endsWith('after\n')]).toEqual([edited, true])
  // What nobody undoes: the files of the other CLI. It is said, with the order.
  expect(undone.notes.join('\n')).toMatch(/opencode.*are not rendered again.*bootstrap\.sh opencode/)
  const but = (all) => all.split('\n').filter((line) => !/ \.\/(opencode\.json|steering\/mine\.md|\.claude\/commands\/status\.md)$/.test(line))
  expect([but(await files(root)), read(root, AGENT), existsSync(join(root, 'opencode.json'))]).toEqual([but(before), mine, true])
}, 60_000)

test('r5 r6 a project from before the modules is planned, rendered again and given back whole', async () => {
  const root = await project('claude-code', 'opencode')
  for (const name of [CATALOGUE, RECORD]) rmSync(join(root, name), { force: true })
  record(root, (all) => { delete all[CATALOGUE] })
  appendFileSync(join(root, AGENT), 'mine\n')
  const before = await files(root), seen = await planned(root)
  expect(seen.render).toEqual({ clis: ['opencode', 'claude-code'], edited: { [AGENT]: expect.any(String) } })
  expect([await files(root), existsSync(join(root, CATALOGUE))]).toEqual([before, false])

  const said = await applied(root)
  expect(said.rendered).toMatchObject({ clis: ['opencode', 'claude-code'], replaced: [AGENT], changed: expect.arrayContaining([AGENT]) })
  expect([said.version.accepted, /mine|the text of before/.test(read(root, AGENT)), existsSync(join(root, CATALOGUE))]).toEqual([true, false, true])
  for (const cli of ['claude-code', 'opencode']) expect(await render(root, cli, '--check')).toMatchObject({ code: 0 })
  expect(await restore(root)).toMatchObject({ code: 0 })
  expect(await files(root)).toBe(before)
}, 60_000)

test('r5 a generated file of the person that only the new version replaces is in the plan, or the update refuses', async () => {
  const FIX = '.claude/commands/fix.md', FLOW = 'claude-workflows/implement-phases.js', gone = (root, ...names) => {
    for (const name of names) rmSync(join(root, name))
    record(root, (all) => names.forEach((name) => delete all[name]))
  }
  // Its command is here, and the page of its module comes with the catalogue.
  const root = await project('claude-code')
  gone(root, CATALOGUE, 'docs/factory.md')
  rmSync(join(root, RECORD))
  put(root, FIX, 'mine')
  // With a brief, which came later, nothing of the person is replaced: the plan says it, and not the apply.
  expect(await smff('update-plan', [root, '--release', whole, '--render'], env)).toMatchObject({ code: 1, err: expect.stringContaining(FIX) })
  gone(root, 'PROJECT.md')
  // Written between the plan and the apply: that plan is no longer good, and the new one names it.
  rmSync(join(root, FIX))
  const first = await planned(root)
  put(root, FIX, 'mine')
  expect((await planned(root)).render.edited).toHaveProperty([FIX])
  expect(await apply(root, first.plan_digest)).toMatchObject({ code: 3, out: '' })
  expect([read(root, FIX), existsSync(join(root, CATALOGUE))]).toEqual(['mine', false])
  expect((await applied(root)).rendered.replaced).toContain(FIX)
  expect([read(root, FIX) === 'mine', (await restore(root)).code, read(root, FIX)]).toEqual([false, 0, 'mine'])

  // What the templates of now do not say.
  const other = await project('claude-code'), at = '.claude/workflows/implement-phases.js'
  gone(other, `.agents/adapters/claude-code/${FLOW}`, 'PROJECT.md')
  const said = JSON.parse(read(other, RECORD))
  delete said.clis['claude-code'][at]
  put(other, RECORD, JSON.stringify(said))
  put(other, at, 'mine')
  const before = await files(other), seen = await planned(other)
  expect(seen.render.edited).toEqual({})
  expect(await apply(other, seen.plan_digest)).toMatchObject({ code: 1, err: expect.stringMatching(/did not say that \.claude\/workflows\/implement-phases\.js would be replaced.*the project is as it was/) })
  expect(await files(other)).toBe(before)

  // A catalogue that somebody deleted does not come.
  rmSync(join(other, CATALOGUE))
  expect(await smff('update-plan', [other, '--release', whole, '--render'], env)).toMatchObject({ code: 1, err: expect.stringContaining('claude-code cannot be rendered') })
}, 60_000)

test('c11 what a render cannot give back, or would refuse, stops the plan', async () => {
  const outside = join(place, 'outside.md')
  put(place, 'outside.md', 'theirs')
  for (const [how, why] of [
    [(root) => symlinkSync(outside, join(root, COMMAND)), 'a link'], [(root) => linkSync(outside, join(root, COMMAND)), 'hard link'],
    [(root) => put(root, COMMAND, 'a command of the team'), 'move each one'],
  ]) {
    const root = await project('claude-code')
    rmSync(join(root, COMMAND))
    how(root)
    if (why === 'move each one') { const said = JSON.parse(read(root, RECORD)); delete said.clis['claude-code'][COMMAND]; put(root, RECORD, JSON.stringify(said)) }
    const before = await files(root)
    expect(await smff('update-plan', [root, '--release', whole, '--render'], env)).toMatchObject({ code: 1, out: '', err: expect.stringMatching(new RegExp(`claude-code cannot be rendered[^]*${why}[^]*Update without --render`)) })
    expect(await files(root)).toBe(before)
  }
  expect(read(place, 'outside.md')).toBe('theirs')
}, 60_000)

test('r11 c4 a copy that fails for the second CLI gives back what the first one rendered', async () => {
  const root = await project('claude-code', 'gemini-cli')
  appendFileSync(join(root, 'GEMINI.md'), 'mine\n')
  put(root, AGENT, 'x'.repeat(3_000_000)) // more than what a file may have below
  const before = await files(root), { plan_digest } = await planned(root)
  const words = ['update-apply', '--root', ROOT, root, '--plan', plan_digest, '--release', whole, '--render']
  const said = Bun.spawnSync(['bash', '-c', `trap '' XFSZ; ulimit -f 2000; exec "$@"`, 'x', program, ...words], { env: { ...process.env, ...env } })
  expect([said.exitCode, said.stderr.toString()]).toEqual([1, expect.stringContaining('the project is as it was')])
  expect(await files(root)).toBe(before)
}, 60_000)

test('r10 one that is stopped or killed while it renders is given back, or undone', async () => {
  const seen = new Set()
  for (const signal of ['SIGKILL', 'SIGTERM', 'SIGKILL', 'SIGTERM', 'SIGKILL', 'SIGTERM']) {
    const root = await project('claude-code', 'gemini-cli', 'opencode', 'cursor')
    appendFileSync(join(root, AGENT), 'mine\n')
    const before = await files(root), { plan_digest } = await planned(root), at = join(root, BACKUPS)
    const said = await apply(root, plan_digest, async (ran) => {
      while (ran.exitCode === null && !(existsSync(at) && readdirSync(at).some((id) => existsSync(join(at, id, 'generated'))))) await Bun.sleep(1)
      ran.kill(signal)
    })
    if (said.code === 0) continue
    seen.add(signal)
    if (signal === 'SIGKILL') {
      expect(await render(root, 'claude-code')).toMatchObject({ code: 2 })
      expect(await restore(root)).toMatchObject({ code: 0 })
    } else expect(said).toMatchObject({ code: 143, err: expect.stringContaining('the project is as it was') })
    expect(await files(root)).toBe(before)
  }
  expect([...seen].sort()).toEqual(['SIGKILL', 'SIGTERM'])
}, 120_000)

test('r10 while an update is not finished nothing renders, not even what only reads', async () => {
  const root = await project('claude-code'), { applied: id } = await applied(root), name = `${BACKUPS}/${id}/journal.json`
  put(root, name, JSON.stringify({ ...JSON.parse(read(root, name)), state: 'started' }))
  const before = await files(root), gate = (await Bun.$`${program} project-checks --root ${root}`.cwd(root).quiet().nothrow()).stderr.toString()
  expect(gate).toMatch(/was cut and not finished.*update-restore/)
  for (const words of [['claude-code'], ['antigravity'], ['--all'], ['clean', '--all'], ['prune'], ['init', '--apply', '--clis', 'codex']]) {
    expect([words, await render(root, ...words)]).toEqual([words, { code: 2, out: '', err: gate }])
  }
  for (const words of [['--check'], ['claude-code', '--check'], ['--list-orphans'], ['detect'], ['init']]) expect([words, (await render(root, ...words)).code]).toEqual([words, 2])
  expect(await smff('update-remove', [root])).toMatchObject({ code: 1, err: expect.stringContaining('update-restore') })
  expect(await files(root)).toBe(before)
  expect(await restore(root)).toMatchObject({ code: 0 })
  expect(await render(root, 'claude-code')).toMatchObject({ code: 0 })
}, 60_000)

test('c1 update-remove takes away only what SMFF put and nobody changed, says what stays, and is undone', async () => {
  const root = await project('claude-code')
  put(root, 'docs/sdd.md', 'mine')
  put(root, '.agents/lib/mine.py', 'mine')
  put(root, 'docs/gone/__pycache__/a.pyc', 'x')
  rmSync(join(root, 'docs/orders.md'))
  const before = await files(root), shown = await smff('update-remove', [root]), digest = shown.out.match(/plan digest: (\w+)/)[1]
  expect(shown).toMatchObject({ code: 0, out: expect.stringMatching(/keep +docs\/sdd\.md +\(changed locally\)[^]*1 gone[^]*claude-code stay too.*clean --all/) })
  expect(await files(root)).toBe(before)
  expect(await smff('update-remove', [root, '--plan', 'f'.repeat(64)])).toMatchObject({ code: 1, out: '', err: expect.stringContaining('nothing was removed') })
  put(root, 'check.sh', `${read(root, 'check.sh')}mine`)
  expect(await smff('update-remove', [root, '--plan', digest])).toMatchObject({ code: 1 })
  put(root, 'check.sh', read(root, 'check.sh').slice(0, -4))
  expect(await files(root)).toBe(before)

  const said = JSON.parse((await smff('update-remove', [root, '--plan', digest])).out)
  expect(said.kept).toContainEqual({ path: 'docs/sdd.md', reason: 'changed locally' })
  for (const [name, stays] of [['docs/sdd.md', true], ['docs/panel.md', true], ['.agents/lib/mine.py', true], [AGENT, true], [INVENTORY, true], ['check.sh', false], ['.agents/bootstrap.sh', false], ['docs/gone', false], ['.agents/adapters', false], [RECORD, false]]) {
    expect([name, existsSync(join(root, name))]).toEqual([name, stays])
  }
  // They put something of their own in the place of one.
  put(root, 'check.sh', 'theirs')
  expect(await restore(root)).toMatchObject({ code: 1, err: expect.stringContaining('check.sh') })
  rmSync(join(root, 'check.sh'))
  expect(JSON.parse((await restore(root)).out)).toMatchObject({ restored: said.backup.split('/').at(-1) })
  expect((await files(root)).split('\n')).toEqual(before.split('\n').filter((line) => !line.endsWith('.pyc')))
}, 60_000)
