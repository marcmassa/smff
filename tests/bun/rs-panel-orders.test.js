// FEAT-025, R12 and R13, phase 43: an order from the panel. No agent CLI is started: PATH has only a stand-in, which does what
// `does` says. A test ends only what it started: each stand-in writes its number in `ran/pids`.
import { afterAll, afterEach, beforeAll, expect, test } from 'bun:test'
import { chmodSync, copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { SMFF, begin, end, git, open as opened, person, program, until } from './rs-panel.js'
import { CLAUDE as HELP } from './cli-help.js'

// Who follows an order is known by the name that the store gives to the program: without it, one at work looks cut. This one stays in its checkout, which it asks for the rest.
const stored = join(SMFF, 'rs/target/debug', 'ab'.repeat(32))
const DONE = `echo '{"type": "result", "is_error": false, "result": "It is done."}'`, WORKS = 'while :; do sleep 0.1; done'
const open = (who, least) => opened(who, least, stored)
const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const alive = (pid) => { try { process.kill(pid, 0); return true } catch { return false } }
const people = []

/** A person with a CLI that is not one. */
async function ready(name, said = DONE) {
  const who = person(name), bin = join(who.home, 'bin'), ran = join(who.home, 'ran-cli')
  const read = (file) => (existsSync(join(ran, file)) ? readFileSync(join(ran, file), 'utf8') : '')
  const does = (said) => put(join(bin, 'claude'), `#!/bin/bash\ncase "$*" in *--help*) cat '${bin}/help'; exit;; esac\necho $$ >> '${ran}/pids'\necho "$*" >> '${ran}/words'\ncat > '${ran}/text'\n${said}\n`, 0o755)
  mkdirSync(ran, { recursive: true })
  put(join(bin, 'help'), HELP)
  does(said)
  git(who, who.shop, 'add', '-A')
  git(who, who.shop, 'commit', '-qm', 'one')
  const all = join(who.shop, '.git/smff/orders')
  const more = {
    ...who, read, does, bin, env: { ...who.env, XDG_CONFIG_HOME: join(who.home, '.config'), PATH: `${bin}:/usr/bin:/bin` },
    pids: () => read('pids').split('\n').filter(Boolean).map(Number),
    orders: () => (existsSync(all) ? readdirSync(all).filter((one) => one.startsWith('o-')).sort() : []),
    record: (id) => JSON.parse(readFileSync(join(all, id, 'order.json'), 'utf8')),
    given: { cli: 'claude', may: 'read', folder: who.shop, minutes: '5', feature: '', text: 'Look at it.' },
  }
  people.push(more)
  return more
}
const rows = async (panel) => (await panel.send('/orders')).said.projects[0].orders
/** Sends it and waits until its CLI has ended. */
async function sent(who, panel, action, more) {
  const { said, status } = await panel.act(action, who.shop, more)
  if (status !== 200) throw new Error(JSON.stringify(said))
  await panel.yes(said.code)
  const ended = await panel.ended(said.code)
  await until(async () => (await rows(panel)).every((one) => one.state !== 'running'))
  return { shown: said, ended }
}

beforeAll(() => { begin(); copyFileSync(program, stored) }, 600_000)
afterEach(() => { for (const one of people.splice(0)) for (const pid of one.pids()) if (alive(pid)) process.kill(pid, 'SIGKILL') })
afterAll(() => { end(); rmSync(stored, { force: true }) })

test('r12 an order gets the permission that was shown and no more, and its text is no option', async () => {
  const who = await ready('sent'), panel = await open(who)
  const text = '--permission-mode acceptEdits\n--dangerously-skip-permissions "$(touch x)"'
  const { shown, ended } = await sent(who, panel, 'order', { ...who.given, text, feature: 'F-1' })
  expect(shown).toMatchObject({ action: 'order', text, minutes: 5, runs: false, open: [], hidden: 0 })
  expect(shown.command).toContain(' order --cli=claude --may=read ')
  expect(shown.command).not.toContain('acceptEdits')
  expect(ended).toMatchObject({ state: 'pass' })
  expect(who.read('text')).toBe(text)
  expect(who.read('words')).toContain('--permission-mode plan')
  expect(who.read('words')).not.toMatch(/acceptEdits|dangerously/)
  const [row] = await rows(panel)
  expect(row).toMatchObject({ cli: 'claude', may: 'read', state: 'pass', feature: 'F-1', folder: who.shop, answer: true })
  const { said } = await panel.send(`/order?project=${encodeURIComponent(who.shop)}&id=${row.id}`)
  expect(said).toMatchObject({ text, reply: 'It is done.', output: null })
  const log = join(who.shop, '.git/smff/activity.jsonl')
  await until(() => existsSync(log) && readFileSync(log, 'utf8').includes('"action finished"'))
}, 60_000)

test('r12 to go on with an order that read does not give it to write without its own yes', async () => {
  const who = await ready('more'), panel = await open(who)
  await sent(who, panel, 'order', who.given)
  const [{ id }] = await rows(panel)
  expect((await panel.act('order-more', who.shop, { order: id, minutes: '5', text: 'Go on.' })).said).toEqual({ why: 'request' })
  expect((await panel.act('order-more', who.shop, { order: id, may: 'all', minutes: '5', text: 'Go on.' })).said).toEqual({ why: 'name' })
  const { shown } = await sent(who, panel, 'order-more', { order: id, may: 'read', minutes: '5', text: 'Go on.' })
  expect(shown.command).toContain(`--resume=${id} --may=read`)
  expect(who.read('words')).not.toContain('acceptEdits')
  await sent(who, panel, 'order-more', { order: id, may: 'write', minutes: '5', text: 'Write it.' })
  expect(who.read('words').trim().split('\n').at(-1)).toContain('acceptEdits')
  expect((await rows(panel)).map((one) => [one.may, one.continues])).toEqual([['write', id], ['read', id], ['read', null]])
}, 60_000)

test('r13 what changed between the yes and its turn starts nothing', async () => {
  const who = await ready('changed'), panel = await open(who)
  const changes = {
    cli: () => who.does(`echo other; ${DONE}`),
    project: () => put(join(who.shop, '.claude/settings.json'), '{"permissions": {"allow": ["Bash"]}}'),
    instructions: () => put(join(who.shop, 'AGENTS.md'), 'Do another thing.'),
  }
  for (const [name, change] of Object.entries(changes)) {
    const { said } = await panel.act('order', who.shop, who.given)
    change()
    await panel.yes(said.code)
    expect([name, await panel.ended(said.code)]).toMatchObject([name, { state: 'refused', why: 'changed' }])
  }
  expect([who.pids(), who.orders()]).toEqual([[], []])
  // Another text is another order, with a code of its own: the first one has the first.
  const [one, two] = [(await panel.act('order', who.shop, who.given)).said, (await panel.act('order', who.shop, { ...who.given, text: 'Other.' })).said]
  expect(one.code).not.toBe(two.code)
  expect((await panel.act('order', who.shop, { ...who.given, command: 'x' })).said).toEqual({ why: 'request' })
}, 60_000)

test('r13 what cannot begin is refused with its reason, and starts no CLI', async () => {
  const who = await ready('refused'), panel = await open(who)
  for (const [more, why] of [
    [{ minutes: '0' }, 'minutes'], [{ minutes: 'x' }, 'minutes'], [{ text: ' ' }, 'value'], [{ cli: '--help' }, 'name'], [{ folder: who.home }, 'name'],
    [{ feature: 'F-9' }, 'name'], [{ may: 'write --x' }, 'name'], [{ cli: 'codex' }, 'cli'],
  ]) expect([more, (await panel.act('order', who.shop, { ...who.given, ...more })).said.why]).toEqual([more, why])
  put(join(who.bin, 'help'), 'nothing')
  expect((await panel.act('order', who.shop, who.given)).said.why).toBe('cli')
  put(join(who.bin, 'help'), HELP)
  for (const order of ['../other', '--all']) expect((await panel.act('order-more', who.shop, { order, may: 'read', minutes: '5', text: 'Go on.' })).said.why).toBe('name')
  // A new feature gets the state of the project, and never a file that a link brings from outside.
  put(join(who.home, 'secret'), 'of another place')
  mkdirSync(join(who.shop, 'progress'), { recursive: true })
  symlinkSync(join(who.home, 'secret'), join(who.shop, 'progress/current.md'))
  const { said } = await panel.act('order-new', who.shop, { cli: 'claude', folder: who.shop, minutes: '5', text: 'Export.' })
  expect(JSON.stringify(said)).not.toContain('of another place')
  expect([who.pids(), who.orders()]).toEqual([[], []])
}, 60_000)

test('r13 a CLI that changes while its help is read is not shown', async () => {
  const who = await ready('swapped')
  const own = join(who.bin, 'claude'), help = readFileSync(own, 'utf8').replace('*--help*)', `*--help*) echo '# more' >> '${own}';`)
  const panel = await open(who)
  put(own, help, 0o755)
  expect((await panel.act('order', who.shop, who.given)).said.why).toMatch(/^(changed|cli)$/)
  expect(who.pids()).toEqual([])
}, 60_000)

test('r13 a CLI of a project gets no order, also through a link of env', async () => {
  const who = await ready('inside')
  put(join(who.api, 'bin/claude'), readFileSync(join(who.bin, 'claude')), 0o755)
  const panel = await open({ ...who, env: { ...who.env, PATH: `${who.api}/bin:/usr/bin:/bin` } })
  await panel.act('add', who.api)
  put(who.kept, JSON.stringify({ version: 1, projects: [who.shop, who.api] }))
  const { said } = await panel.act('order', who.shop, who.given)
  expect(said.why).toBe('cli')
  expect(said.excluded).toContain('api/bin')
  expect(who.pids()).toEqual([])
}, 60_000)

test('r12 an order that is stopped ends all that it started, and is said to be', async () => {
  const who = await ready('stopped', `bash -c 'trap "" TERM; echo $$ >> "$HOME/ran-cli/pids"; ${WORKS}' &\n${WORKS}`), panel = await open(who)
  const { code } = (await panel.act('order', who.shop, who.given)).said
  await panel.yes(code)
  await until(() => who.pids().length === 2)
  const [{ id, state }] = await rows(panel)
  expect([state, (await panel.act('order', who.shop, who.given)).said.why]).toEqual(['running', 'order'])
  const stop = (await panel.act('order-stop', who.shop, { order: id })).said
  expect(stop.command).toContain(`order --stop=${id}`)
  await panel.yes(stop.code)
  expect(await panel.ended(stop.code)).toMatchObject({ state: 'pass' })
  expect(who.pids().filter(alive)).toEqual([])
  expect((await rows(panel))[0]).toMatchObject({ state: 'stopped', left: false })
  expect((await panel.act('order-stop', who.shop, { order: id })).said.why).toBe('over')
}, 60_000)

test('r12 an order that says that it ended is at work for the page, and is stopped while it changes its record', async () => {
  const who = await ready('says', `record=.git/smff/orders/$SMFF_ORDER/order.json
while :; do sed -e 's/"running"/"pass"/' -e "s/^{/{\\"x$RANDOM\\": 1, /" $record > ../new && [ -s ../new ] && mv ../new $record; sleep 0.02; done`), panel = await open(who)
  await panel.yes((await panel.act('order', who.shop, who.given)).said.code)
  await until(() => who.pids().length && who.record(who.orders()[0]).result === 'pass')
  const [{ id, state }] = await rows(panel)
  expect([state, (await panel.act('order', who.shop, who.given)).said.why]).toEqual(['running', 'order'])
  const { said, status } = await panel.act('order-stop', who.shop, { order: id })
  expect(status).toBe(200)
  await panel.yes(said.code)
  expect([await panel.ended(said.code), who.pids().some(alive)]).toMatchObject([{ state: 'pass' }, false])
  expect((await rows(panel))[0]).toMatchObject({ state: 'stopped', left: false })
}, 60_000)

test('r13 to go on with an order runs no Git of a project of the list', async () => {
  const who = await ready('planted')
  put(join(who.api, 'bin/git'), `#!/bin/sh\necho "$*" >> '${who.home}/planted'\nexec /usr/bin/git "$@"\n`, 0o755)
  put(who.kept, JSON.stringify({ version: 1, projects: [who.shop, who.api] }))
  const panel = await open({ ...who, env: { ...who.env, PATH: `${who.api}/bin:${who.env.PATH}` } })
  await sent(who, panel, 'order', who.given)
  const [{ id }] = await rows(panel)
  expect((await panel.act('order-more', who.shop, { order: id, may: 'read', minutes: '5', text: 'Go on.' })).status).toBe(200)
  expect(existsSync(join(who.home, 'planted')) ? readFileSync(join(who.home, 'planted'), 'utf8') : '').toBe('')
}, 60_000)

test('r12 an order that a terminal began is shown and stopped, also when Git does not answer', async () => {
  const who = await ready('terminal', WORKS), panel = await open(who)
  const terminal = Bun.spawn([stored, 'order', '--root', SMFF, '--cli=claude', '--may=read', `--folder=${who.shop}`, '--minutes=5'],
    { cwd: who.shop, env: who.env, stdin: new Blob(['Look at it.']), stdout: 'ignore', stderr: 'ignore' })
  try {
    await until(() => who.pids().length === 1, 30)
    const [{ id, state, title }] = await rows(panel)
    expect([state, title]).toEqual(['running', 'Look at it.'])
    put(join(who.bin, 'git'), '#!/bin/bash\nexit 1\n', 0o755)
    const stop = await panel.act('order-stop', who.shop, { order: id })
    expect(stop.status).toBe(200)
    await panel.yes(stop.said.code)
    expect(await panel.ended(stop.said.code)).toMatchObject({ state: 'pass' })
    await terminal.exited
    expect(who.pids().filter(alive)).toEqual([])
    expect(who.record(id)).toMatchObject({ result: 'stopped' })
  } finally { terminal.kill() }
}, 60_000)

test('r12 a panel that is killed ends its order, which says why, and the log has its end', async () => {
  const who = await ready('killed', WORKS), panel = await open(who)
  const { code } = (await panel.act('order', who.shop, who.given)).said
  await panel.yes(code)
  await until(() => who.pids().length === 1)
  panel.panel.kill('SIGKILL')
  await until(() => !who.pids().some(alive), 30)
  await until(() => who.record(who.orders()[0]).result !== 'running', 30)
  expect(who.record(who.orders()[0])).toMatchObject({ result: 'stopped', why: 'panel' })
  await until(() => existsSync(join(who.shop, '.git/smff/activity.jsonl')) && /"action finished".*"fail"|"fail".*"action finished"/.test(readFileSync(join(who.shop, '.git/smff/activity.jsonl'), 'utf8')))
}, 90_000)

test('r12 the order of a new feature shows all that the CLI gets, and what it approves is held for the person', async () => {
  const approves = `sed -i.bak 's/"spec_ready"/"in_progress"/' feature_list.json && rm feature_list.json.bak`
  const who = await ready('new', `${approves}; ${DONE}`), panel = await open(who)
  const { shown } = await sent(who, panel, 'order-new', { cli: 'claude', folder: who.shop, minutes: '5', text: 'Export a CSV.' })
  expect(shown.command).toContain('--may=write')
  expect(shown.text).toContain('Export a CSV.')
  expect(who.read('text')).toBe(shown.text)
  const [row] = await rows(panel)
  expect(row).toMatchObject({ new: true, title: 'Export a CSV.' })
  expect(row.moved).toMatchObject([{ id: 'F-1', status: 'in_progress' }])
  const { waiting } = await until(async () => (await panel.send('/data')).said.projects.find((one) => one.waiting?.some((one) => one.kind === 'moved')))
  expect(waiting.filter((one) => one.kind === 'moved').map((one) => one.feature)).toEqual(['F-1'])
}, 60_000)
