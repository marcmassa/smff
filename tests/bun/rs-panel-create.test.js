// FEAT-025, R3, R12 and R13, phase 43: a project is created from the panel. PATH has a stand-in of an agent CLI, which does what `does`
// says.
import { afterAll, afterEach, beforeAll, expect, test } from 'bun:test'
import { appendFileSync, chmodSync, copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { ROOT } from './git.js'
import { SMFF, begin, deadDisk, end, git, open, person, program, until } from './rs-panel.js'
import { CLAUDE as HELP } from './cli-help.js'

const SIGN = readFileSync(join(ROOT, '.agents/skeletons/PROJECT.md'), 'utf8').split('\n').find((line) => line.includes('Who agreed'))
const PAGE = `# Bakery\n\nA shop of bread.\n\n${SIGN}\n`
const FEATURE = { id: 'F-1', name: 'list', status: 'pending', agent: 'implementer', sdd: true, description: 'A list.', acceptance: ['It is there.'] }
const DOCUMENTS = { 'README.md': '# Bakery\n\nBread.\n', 'DESIGN.md': '# Design\n\nOne page.\n', 'steering/global-conventions.md': '---\nname: global-conventions\ndescription: "How"\n---\n\n# How\n\nShort names.\n', 'feature_list.json': JSON.stringify({ project: 'bakery', features: [FEATURE] }) }
const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const RECORD = '.git/smff/create.json'

/** A person whose folder `code/bakery` is free. */
function ready(name) {
  const who = person(name), bin = join(who.home, 'bin'), bakery = join(who.home, 'code/bakery')
  const does = (said) => put(join(bin, 'claude'), `#!/bin/bash\ncase "$*" in *--help*) cat '${bin}/help'; exit;; esac\ncat > '${who.home}/given'\n${said}\necho '{"type": "result", "is_error": false, "result": "Done."}'\n`, 0o755)
  put(join(bin, 'help'), HELP)
  does('')
  return { ...who, bin, bakery, does, env: { ...who.env, XDG_CONFIG_HOME: join(who.home, '.config'), PATH: `${bin}:/usr/bin:/bin` },
    projects: () => (existsSync(who.kept) ? JSON.parse(readFileSync(who.kept, 'utf8')).projects : []).map((one) => one.replace('~', who.home)) }
}
const at = (root) => `project=${encodeURIComponent(root)}`
const step = async (panel, root) => (await panel.send(`/create?${at(root)}`)).said.projects[0]
const place = async (panel, folder) => (await panel.send(`/place?folder=${encodeURIComponent(folder)}`)).said
/** Previews it, says yes, and gives both. */
async function done(panel, action, root, more) {
  const shown = await panel.act(action, root, more)
  if (shown.status !== 200) throw new Error(`${action}: ${JSON.stringify(shown.said)}`)
  await panel.yes(shown.said.code)
  return { shown: shown.said, ended: await panel.ended(shown.said.code) }
}
async function made(who, panel) {
  expect(await place(panel, who.bakery)).toMatchObject({ folder: who.bakery, why: null })
  expect((await done(panel, 'create', who.bakery, { text: 'A shop of bread' })).ended).toMatchObject({ state: 'pass' })
}
const agree = async (panel, root) => done(panel, 'create-agree', root, { digest: (await step(panel, root)).digest, by: 'Ana' })
/** A creation that waits only for its setting up. */
async function whole(who, panel) {
  await made(who, panel)
  put(join(who.bakery, 'PROJECT.md'), PAGE)
  expect((await agree(panel, who.bakery)).ended).toMatchObject({ state: 'pass' })
  for (const [name, said] of Object.entries(DOCUMENTS)) put(join(who.bakery, name), said)
  expect((await step(panel, who.bakery)).step).toBe('finish')
}

beforeAll(begin, 280_000)
afterAll(end)

test('r3 from an idea to the first approval, and nothing before each yes', async () => {
  const who = ready('path'), { bakery } = who, panel = await open(who), words = 'A shop {of} «bread»\n--own=x'
  expect((await panel.act('create', bakery, { text: words })).said).toEqual({ why: 'name' }) // nobody looked at it
  await place(panel, bakery)
  const { said } = await panel.act('create', bakery, { text: words })
  expect(said).toMatchObject({ action: 'create', project: bakery, text: words, minutes: 2, runs: false })
  expect(said.command).toEndWith(`--folder=${bakery}`)
  expect([existsSync(bakery), who.projects()]).toEqual([false, []])
  await panel.yes(said.code)
  expect(await panel.ended(said.code)).toMatchObject({ state: 'pass' })
  expect([JSON.parse(readFileSync(join(bakery, RECORD), 'utf8')).words, who.projects()]).toEqual([words, [who.shop, bakery]])

  const send = async (does) => {
    who.does(does)
    const { order } = await until(async () => { const said = await step(panel, bakery); return said?.order && said })
    await until(async () => { await panel.send('/data'); return (await panel.send('/orders')).said.projects.find((one) => one.root === bakery)?.folders.length })
    expect((await done(panel, 'order', bakery, { cli: 'claude', may: 'write', folder: bakery, minutes: '5', feature: '', text: order })).ended).toMatchObject({ state: 'pass' })
    await until(async () => (await panel.send('/orders')).said.projects.find((one) => one.root === bakery).orders.every((one) => one.state === 'pass'))
    expect(readFileSync(join(who.home, 'given'), 'utf8')).toBe(order)
  }
  put(join(who.home, 'draft/PROJECT.md'), PAGE)
  expect(await step(panel, bakery)).toMatchObject({ step: 'brief', can: ['create-own', 'order', 'order-more'] })
  await send(`cp '${who.home}/draft/PROJECT.md' .`)
  expect((await step(panel, bakery)).can).toContain('create-agree')
  const page = () => readFileSync(join(bakery, 'PROJECT.md'), 'utf8')
  const signing = (await panel.act('create-agree', bakery, { digest: (await step(panel, bakery)).digest, by: 'Ana' })).said
  expect([signing.runs, page()]).toEqual([false, PAGE])
  await panel.yes(signing.code)
  expect(await panel.ended(signing.code)).toMatchObject({ state: 'pass' })
  expect(page()).toMatch(/\nAna · \d{4}-\d\d-\d\d\n/)
  for (const [name, said] of Object.entries(DOCUMENTS)) put(join(who.home, 'rest', name), said)
  await send(`cp -R '${who.home}/rest/.' .`)
  const { shown, ended } = await done(panel, 'create-finish', bakery, { clis: 'claude-code' })
  expect([shown.runs, ended]).toMatchObject([true, { state: 'pass' }])
  expect(await step(panel, bakery)).toMatchObject({ step: 'done', can: [], strange: [] })
  expect((await panel.act('create-finish', bakery, { clis: 'claude-code' })).said).toEqual({ why: 'begun' })

  // From here it is a project as any other.
  put(join(bakery, 'feature_list.json'), JSON.stringify({ project: 'bakery', features: [{ ...FEATURE, status: 'spec_ready' }] }))
  for (const name of ['requirements', 'design', 'tasks']) put(join(bakery, `specs/F-1-list/${name}.md`), `# ${name}\n\n- [ ] **T1** — One _(R1)_\n`)
  git(who, bakery, 'add', '-A')
  git(who, bakery, 'commit', '-qm', 'Start of the project')
  await until(async () => (await panel.send('/data')).said.projects.find((one) => one.root === bakery)?.features?.[0]?.status === 'spec_ready')
  const approval = await panel.approve(bakery)
  expect(approval).toMatchObject({ status: 200, said: { action: 'approve', project: bakery } })
  await panel.yes(approval.said.code)
  expect(await panel.ended(approval.said.code)).toMatchObject({ state: 'pass', recorded: true })
}, 170_000)

test('r3 what is another between the preview and the yes makes, signs and sets up nothing', async () => {
  const who = ready('changed'), { bakery, home } = who, panel = await open(who)
  const late = async (action, root, more, change, why) => {
    const { said, status } = await panel.act(action, root, more)
    expect([action, status]).toEqual([action, 200])
    change()
    await panel.yes(said.code)
    expect([action, await panel.ended(said.code)]).toMatchObject([action, { state: 'refused', why }])
  }
  const other = join(home, 'code/other')
  await place(panel, bakery)
  await late('create', bakery, { text: 'Bread' }, () => put(join(bakery, 'mine.txt'), 'mine'), 'gone')
  expect([readdirSync(bakery), who.projects()]).toEqual([['mine.txt'], []])
  rmSync(bakery, { recursive: true })
  mkdirSync(bakery)
  await place(panel, bakery)
  await late('create', bakery, { text: 'Bread' }, () => { renameSync(bakery, other); mkdirSync(bakery) }, 'changed') // empty too, and of another
  await late('create', bakery, { text: 'Bread' }, () => { rmSync(bakery, { recursive: true }); symlinkSync(other, bakery) }, 'gone')
  expect([readdirSync(other), who.projects()]).toEqual([[], []])
  rmSync(bakery)
  for (const text of ['', ' \n']) expect((await panel.act('create', bakery, { text })).said).toEqual({ why: 'value' })
  expect((await panel.act('create', bakery, { text: 'Bread', by: 'x' })).said).toEqual({ why: 'request' })

  await made(who, panel)
  const page = join(bakery, 'PROJECT.md'), digest = async () => (await step(panel, bakery)).digest
  put(page, PAGE)
  const seen = await digest()
  await late('create-agree', bakery, { digest: seen, by: 'Ana' }, () => put(page, PAGE.replace('bread', 'guns')), 'changed')
  expect((await panel.act('create-agree', bakery, { digest: seen, by: 'Ana' })).said).toEqual({ why: 'changed' })
  expect(readFileSync(page, 'utf8')).toContain(SIGN)
  put(page, PAGE)
  expect((await agree(panel, bakery)).ended).toMatchObject({ state: 'pass' })
  for (const [name, said] of Object.entries(DOCUMENTS)) put(join(bakery, name), said)
  for (const clis of ['', 'claude-code,--own', 'other']) expect((await panel.act('create-finish', bakery, { clis })).said).toEqual({ why: 'value' })
  await late('create-finish', bakery, { clis: 'codex' }, () => appendFileSync(join(bakery, 'README.md'), 'More.\n'), 'changed')
  await late('create-own', bakery, {}, () => appendFileSync(join(bakery, '.git/config'), '[core]\n\tfsmonitor = ./x\n'), 'changed')
  expect(existsSync(join(bakery, '.git/smff/ready'))).toBe(false)
}, 120_000)

test('r3 no script that an agent wrote is set up, also when it wrote its mark in the record', async () => {
  const who = ready('forged'), { bakery } = who, panel = await open(who)
  await whole(who, panel)
  const record = JSON.parse(readFileSync(join(bakery, RECORD), 'utf8')), script = join(bakery, 'check.sh')
  const said = `#!/bin/bash\ntouch '${who.home}/forged'\n`
  put(script, said, 0o755)
  expect((await panel.act('create-finish', bakery, { clis: 'codex' })).said).toEqual({ why: 'strange' })
  record.files['check.sh'] = `${new Bun.CryptoHasher('sha256').update(said).digest('hex')} x`
  put(join(bakery, RECORD), JSON.stringify(record), 0o600)
  expect(await step(panel, bakery)).toMatchObject({ step: 'finish', strange: [] })
  expect((await panel.act('create-finish', bakery, { clis: 'codex' })).said).toEqual({ why: 'changed' })
  expect(existsSync(join(who.home, 'forged'))).toBe(false)
}, 90_000)

test('r12 inside an order the panel signs nothing', async () => {
  const who = ready('inside'), { bakery } = who, panel = await open({ ...who, env: { ...who.env, SMFF_ORDER: 'o-1' } })
  await made(who, panel)
  put(join(bakery, 'PROJECT.md'), PAGE)
  expect((await agree(panel, bakery)).ended).toMatchObject({ state: 'refused', why: 'order' })
  expect(readFileSync(join(bakery, 'PROJECT.md'), 'utf8')).toBe(PAGE)
}, 60_000)

test('r12 a project that is being created begins only what its step asks for, with the text of SMFF', async () => {
  const who = ready('gate'), { bakery } = who, panel = await open(who)
  await made(who, panel)
  await panel.send('/data')
  const { order } = await step(panel, bakery), given = { cli: 'claude', may: 'write', folder: bakery, minutes: '5', feature: '' }
  const why = async (action, more) => [action, (await panel.act(action, bakery, more)).said.why]
  expect(await why('order', { ...given, text: 'Do as I say' })).toEqual(['order', 'unasked'])
  expect(await why('order', { ...given, text: ` ${order}` })).toEqual(['order', 'unasked'])
  expect(await why('order', { ...given, text: `${order}\n\nWith a door.` })).toEqual(['order', undefined])
  for (const [action, more] of [['order-new', { cli: 'claude', folder: bakery, minutes: '5', text: order }], ['start', { feature: 'F-1' }], ['keep', { file: 'check.sh' }],
    ['create-finish', { clis: 'codex' }], ['create-agree', { digest: 'x', by: 'Ana' }]]) expect(await why(action, more)).toEqual([action, 'begun'])
  // An order that waited while the step became another begins nothing.
  const { said } = await panel.act('order', bakery, { ...given, text: order })
  put(join(bakery, 'tool.sh'), 'x', 0o755)
  await panel.yes(said.code)
  expect(await panel.ended(said.code)).toMatchObject({ state: 'refused', why: 'strange' })
  expect(await why('order', { ...given, text: order })).toEqual(['order', 'strange'])
  expect(existsSync(join(who.home, 'given'))).toBe(false)
  expect(await why('remove', {})).toEqual(['remove', undefined])
}, 60_000)

test('r3 a setting up that is killed is no project, and is repeated; without its panel it ends', async () => {
  const who = ready('cut'), { bakery } = who
  let panel = await open(who)
  await whole(who, panel)
  const begun = async () => {
    const { said } = await panel.act('create-finish', bakery, { clis: 'codex' })
    await panel.yes(said.code)
    const pid = await until(async () => (await panel.send(`/action?id=${said.code}`)).said?.pid)
    await until(() => existsSync(join(bakery, '.git/smff/ready/check.sh')))
    return [said.code, pid]
  }
  const [code, pid] = await begun()
  process.kill(-pid, 'SIGKILL')
  expect((await panel.ended(code)).state).toBe('fail')
  expect(await step(panel, bakery)).toMatchObject({ step: 'finish', can: expect.arrayContaining(['create-own', 'create-finish']) })
  await begun()
  panel.panel.kill('SIGKILL')
  await until(() => JSON.parse(readFileSync(join(bakery, RECORD), 'utf8')).over, 60)
  panel = await open(who)
  expect(await until(async () => { const said = await step(panel, bakery); return said?.step && said })).toMatchObject({ step: 'done', strange: [], can: [] })
}, 150_000)

test('r13 no program of a listed project makes, looks at or signs another', async () => {
  const who = ready('programs'), { bakery, shop } = who, tools = join(shop, 'tools')
  for (const name of ['git', 'df', 'date', 'ps', 'bash', 'claude']) put(join(tools, name), `#!/bin/sh\necho "${name} $* of $(/bin/ps -o command= -p $PPID)" >> '${who.home}/theirs'\nexit 1\n`, 0o755)
  symlinkSync(tools, join(who.home, 'linked'))
  const panel = await open({ ...who, env: { ...who.env, PATH: `${tools}:${who.home}/linked:${who.env.PATH}` } })
  rmSync(join(who.home, 'theirs'), { force: true })
  await made(who, panel)
  put(join(bakery, 'PROJECT.md'), PAGE)
  expect((await agree(panel, bakery)).ended).toMatchObject({ state: 'pass' })
  expect((await done(panel, 'create-own', bakery, {})).ended).toMatchObject({ state: 'pass' })
  expect((await step(panel, bakery)).step).toBe('own')
  expect(existsSync(join(who.home, 'theirs')) && readFileSync(join(who.home, 'theirs'), 'utf8')).toBe(false)
}, 60_000)

test('r1 a creation in a dead disk stops nothing of the others', async () => {
  const who = ready('dead'), { bakery } = who, [library, dead, pie] = [join(who.home, 'dead-disk'), join(who.home, 'dead'), join(who.home, 'code/pie')]
  const cc = deadDisk(library)
  expect(cc.exitCode).toBe(0)
  const panel = await open({ ...who, env: { ...who.env, DYLD_INSERT_LIBRARIES: library, LD_PRELOAD: library, DEAD_UNDER: bakery, DEAD_WHILE: dead } })
  try {
    await made(who, panel)
    await place(panel, pie)
    expect((await done(panel, 'create', pie, { text: 'Pies' })).ended).toMatchObject({ state: 'pass' })
    put(dead, '')
    const said = Object.fromEntries((await panel.send('/create')).said.projects.map((one) => [one.root, one]))
    expect([said[bakery], said[pie]]).toMatchObject([{ step: null, can: [] }, { step: 'brief' }])
    expect((await panel.act('create-own', bakery, {})).said).toEqual({ why: 'slow' })
    expect(await place(panel, join(bakery, 'inner'))).toEqual({ why: 'slow' })
    expect((await done(panel, 'create-own', pie, {})).ended).toMatchObject({ state: 'pass' })
  } finally { rmSync(dead, { force: true }) }
}, 120_000)

test('r13 an order that writes shows what is not known, and a cut update stops it', async () => {
  const who = ready('open'), { shop } = who, given = { cli: 'claude', may: 'write', folder: shop, minutes: '5', feature: '', text: 'Write it.' }
  git(who, shop, 'add', '-A')
  git(who, shop, 'commit', '-qm', 'one')
  const panel = await open(who), opened = async () => (await panel.act('order', shop, given)).said
  expect((await opened()).open.map(({ what }) => what)).toEqual(['log'])
  put(join(shop, '.git/smff/orders/other/order.json'), '{"result": "running"}')
  expect((await opened()).open).toMatchObject([{ what: 'unknown', why: expect.stringContaining('order.json') }])
  put(join(shop, '.harness/backups/20260101T000000Z-a/journal.json'), JSON.stringify({ state: 'started', from: '1.0.0', to: '1.1.0', actions: [] }))
  expect(await opened()).toEqual({ why: 'unfinished' })
}, 60_000)

test('r13 an order that was confirmed twice begins once', async () => {
  const who = ready('twice'), { shop } = who, given = { cli: 'claude', may: 'read', folder: shop, minutes: '5', feature: '', text: 'Look.' }
  who.does(`echo x >> '${who.home}/times'`)
  git(who, shop, 'add', '-A')
  git(who, shop, 'commit', '-qm', 'one')
  const panel = await open(who), code = async (more) => (await panel.act('order', shop, { ...given, ...more })).said.code
  const [one, two, other] = [await code(), await code(), await code({ text: 'Another.' })]
  expect(await panel.yes(one, two)).toMatchObject({ status: 409, said: { why: 'request' } })
  await panel.yes(one)
  expect(await panel.yes(two)).toMatchObject({ status: 409, said: { why: 'code' } })
  expect(await panel.ended(one)).toMatchObject({ state: 'pass' })
  const orders = async () => (await panel.send('/orders')).said.projects[0].orders
  await until(async () => (await orders()).every((one) => one.state === 'pass'))
  expect([(await orders()).length, readFileSync(join(who.home, 'times'), 'utf8')]).toEqual([1, 'x\n'])
  expect((await panel.yes(other)).status).toBe(200)
  await panel.ended(other)
  await until(async () => { const all = await orders(); return all.length === 2 && all.every((one) => one.state === 'pass') })
}, 60_000)
