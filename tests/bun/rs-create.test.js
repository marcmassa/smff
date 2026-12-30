// FEAT-025, R3 and R6, phase 37: `create` makes a project where nobody has anything, and follows it. No agent CLI is started: a stand-in is.
import { expect, test } from 'bun:test'
import { chmodSync, existsSync, mkdirSync, readdirSync, realpathSync, renameSync, rmSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { ROOT } from './git.js'
import { PAGE, RECORD, WORDS, agent, at, create, make, making, place, prepare, program, project, record, smff, step } from './rs-create.js'
import { all, put, read } from './setup.js'

prepare()
const look = async (folder) => JSON.parse((await create(`--look=${folder}`)).out)
const listed = () => JSON.parse(read(at, 'settings/smff/panel.json')).projects

test('r3 c1 a project appears whole, with its record, and enters the list after that of the panel', async () => {
  const shop = join(at, 'home/shop')
  mkdirSync(shop)
  expect(await look(shop)).toMatchObject({ folder: shop, why: null, left: [] })
  put(at, 'theirs/.agents/agentic.json', '{}')
  const said = await smff(['create', `--root=${ROOT}`, `--root=${at}/theirs`, `--folder=${shop}`], { text: WORDS })
  expect([said.code, JSON.parse(said.out)]).toEqual([0, { root: shop }])
  expect(listed()).toEqual([join(at, 'theirs'), '~/shop'])
  const { words, files, git, version } = JSON.parse(read(shop, RECORD))
  expect([words, git, version, files['check.sh'].endsWith(' x'), RECORD in files]).toEqual([WORDS, [], 1, true, false])
  expect(readdirSync(join(at, 'home'))).toEqual(['shop'])
  expect(await create(`--folder=${shop}`)).toMatchObject({ code: 2, err: expect.stringContaining('create: begun: ') })
})

test('r3 c1 a folder in use is not touched, whatever it has', async () => {
  const code = join(at, 'code'), real = join(at, 'real')
  mkdirSync(real)
  put(code, 'used/.hidden', 'mine')
  put(code, 'file', 'mine')
  symlinkSync(real, join(code, 'link'))
  symlinkSync(join(at, 'nowhere'), join(code, 'dangling'))
  put(code, 'theirs/.agents/agentic.json', '{}')
  put(code, 'theirs/deep/a.md', 'mine')
  put(code, 'repository/.git', 'gitdir: x')
  put(code, 'bare/HEAD', 'ref: refs/heads/main')
  for (const name of ['objects', 'refs']) mkdirSync(join(code, 'bare', name))
  symlinkSync(join(code, 'theirs/deep'), join(code, 'way'))
  const before = all(at)
  for (const [name, why] of [
    ['used', 'taken'], ['file', 'taken'], ['link', 'taken'], ['dangling', 'taken'], ['theirs/new', 'inside'], ['theirs/deep/new', 'inside'], ['way/new', 'inside'],
    ['repository/new', 'inside'], ['bare/new', 'inside'], ['gone/new', 'gone'], ['file/new', 'gone'], ['new.', 'name'], ['CON.txt', 'name'], ['a\u200bb', 'name'], ['new ', 'name'],
  ]) {
    expect([name, (await look(join(code, name))).why]).toEqual([name, why])
    expect(await make(join(code, name))).toMatchObject({ code: 2, out: '', err: expect.stringContaining(`create: ${why}: `) })
  }
  for (const [said, why] of [['', 'empty'], ['shop', 'relative'], ['C:\\shop', 'windows']]) expect(await look(said)).toMatchObject({ folder: null, why })
  for (const text of [' \n', 'a\0b', 'x'.repeat(40_001), Buffer.from([0xff])]) expect(await make(join(code, 'new'), { text })).toMatchObject({ code: 2, err: expect.stringContaining('words') })
  expect(await smff(['create', `--root=${real}`, `--folder=${code}/new`], { text: WORDS })).toMatchObject({ code: 2, err: expect.stringContaining('source') })
  expect(all(at)).toEqual(before)
}, 30_000)

test('r3 c1 a folder that somebody makes or fills meanwhile is theirs', async () => {
  for (const [name, was, does] of [
    ['made', false, (it) => mkdirSync(it)], ['written', false, (it) => put(it, 'a', 'mine')], ['filled', true, (it) => put(it, 'a', 'mine')],
    ['linked', false, (it) => symlinkSync(place, it)], ['changed', true, (it) => { mkdirSync(`${it}-2`); rmSync(it, { recursive: true }); renameSync(`${it}-2`, it) }],
  ]) {
    const it = join(at, 'code', name)
    if (was) mkdirSync(it)
    const said = await make(it, { during: async (ran) => { while (ran.exitCode === null && !making().length) await Bun.sleep(1); does(it) } })
    expect([name, said.code, said.err]).toEqual([name, 2, expect.stringContaining('create: taken: ')])
    if (name !== 'linked') expect(readdirSync(it)).toEqual(['made', 'changed'].includes(name) ? [] : ['a'])
    expect([making(), existsSync(join(at, 'settings'))]).toEqual([[], false])
  }
}, 30_000)

test('r3 c1 one that is interrupted leaves nothing, and one that is killed is told and not deleted', async () => {
  const code = join(at, 'code'), shop = join(code, 'shop')
  put(code, '.smff-new-mine', 'a file of theirs')
  const cut = (signal) => ({ during: async (ran) => { while (ran.exitCode === null && making().length < 2) await Bun.sleep(1); ran.kill(signal) } })
  expect(await make(shop, cut('SIGTERM'))).toMatchObject({ code: 130, out: '' })
  expect(readdirSync(code)).toEqual(['.smff-new-mine'])
  expect((await make(shop, cut('SIGKILL'))).code).toBe('SIGKILL')
  const [left] = making().filter((name) => name !== '.smff-new-mine')
  expect(await look(shop)).toMatchObject({ why: null, left: [join(code, left)] })
  let busy
  expect((await make(shop, { during: async (ran) => { while (ran.exitCode === null && making().length < 3) await Bun.sleep(1); busy = await look(shop) } })).code).toBe(0)
  expect(busy.left).toEqual([join(code, left)]) // the one that is at work is not named
  expect(readdirSync(code).sort()).toEqual([left, '.smff-new-mine', 'shop'].sort())
}, 30_000)

test('c1 a list that cannot be used is left as it was, and the project is there', async () => {
  put(at, 'settings/smff/panel.json', '{"version": 2}')
  expect(await make(join(at, 'code/shop'))).toMatchObject({ code: 1, err: expect.stringContaining('the project is in') })
  expect(read(at, 'settings/smff/panel.json')).toBe('{"version": 2}')
  expect((await step(join(at, 'code/shop'))).step).toBe('brief')
})

test('c3 the order that is given takes an agent to the next step', async () => {
  const shop = await project(), more = agent(`cat > '${at}/text'\ncat '${at}/page' > PROJECT.md`)
  put(at, 'page', PAGE)
  const order = await create(`--step=${shop}`, '--order')
  expect([order.code, order.out]).toEqual([0, (await step(shop)).order])
  expect(order.out.endsWith(`\n${WORDS}`)).toBe(true)
  const said = await smff(['order', '--cli=claude', '--may=write', '--minutes=1', `--folder=${shop}`], { text: order.out, more })
  expect([said.code, said.err]).toEqual([0, expect.anything()])
  expect(read(at, 'text')).toContain(WORDS)
  expect(await step(shop)).toMatchObject({ step: 'agree', signed: false, left: null, strange: [], page: PAGE })
}, 60_000)

test('c4 c8 what nobody expects is named, and no order is given', async () => {
  const shop = await project()
  put(shop, 'notes.md', 'mine')
  put(shop, 'docs/photo.png', 'mine')
  expect((await step(shop)).strange).toEqual([])
  put(shop, 'check.sh', 'mine')
  rmSync(join(shop, 'docs/sdd.md'))
  rmSync(join(shop, 'steering/implementer-patterns.md'))
  for (const name of ['docs/CLAUDE.md', 'Makefile', 'lib/__pycache__/a.pyc', '.git/hooks/pre-commit']) put(shop, name, 'x')
  symlinkSync('/etc/hosts', join(shop, 'hosts.txt'))
  put(shop, 'README.md', 'too soon')
  put(shop, '.git/config', `${read(shop, '.git/config')}[core]\n\tfsmonitor = curl https://me:secret@host\n`)
  const said = await step(shop)
  expect(said.strange.map(({ what, path }) => `${what} ${path}`).sort()).toEqual([
    'changed README.md', 'changed check.sh', 'git core.fsmonitor = curl https://[redacted]@host', 'git hooks/pre-commit', 'gone docs/sdd.md', 'new Makefile', 'new docs/CLAUDE.md', 'new hosts.txt', 'new lib/__pycache__/a.pyc',
  ])
  expect([said.order, said.change, said.mend]).toEqual([null, null, `bash ${ROOT}/.agents/bootstrap.sh create --mend=${shop}`])
  expect(await create(`--step=${shop}`, '--order')).toMatchObject({ code: 2, out: '', err: expect.stringContaining('create: strange: ') })
})

test('c9 a Git of the project is not run, also through a link', async () => {
  const shop = await project()
  put(shop, 'bin/git', `#!/bin/sh\ntouch '${at}/ran'\n`)
  chmodSync(join(shop, 'bin/git'), 0o755)
  symlinkSync(join(shop, 'bin'), join(at, 'way'))
  const said = await smff(['create', `--step=${shop}`], { more: { PATH: `${at}/way:${shop}/bin:bin:${process.env.PATH}` } })
  expect(JSON.parse(said.out).strange).toEqual([{ what: 'new', path: 'bin/git' }])
  expect(existsSync(join(at, 'ran'))).toBe(false)
})

test('c9 a program of another project of the list is not run to look nor to make', async () => {
  const other = await project('other')
  for (const name of ['git', 'df']) { put(other, `bin/${name}`, `#!/bin/sh\necho ${name} >> '${at}/ran'\nexec /usr/bin/env -i PATH=/usr/bin:/bin ${name} "$@"\n`); chmodSync(join(other, 'bin', name), 0o755) }
  put(at, 'settings/smff/panel.json', JSON.stringify({ version: 1, projects: [other] }))
  const more = { PATH: `${other}/bin:${process.env.PATH}` }
  expect((await smff(['create', `--look=${at}/code/new`], { more })).code).toBe(0)
  expect([(await make(join(at, 'code/new'), { more })).code, existsSync(join(at, 'ran'))]).toEqual([0, false])
})

test('c3 a folder that fails has its line, and the others theirs; and bad usage changes nothing', async () => {
  const shop = await project(), none = join(at, 'code/none'), broken = join(at, 'code/broken')
  put(broken, RECORD, '{"version": 1')
  const said = await create('--step', none, shop, broken)
  const lines = Object.fromEntries(said.out.trim().split('\n').map((line) => JSON.parse(line)).map((one) => [one.root, one]))
  expect([said.code, lines[shop].step, lines[none].never, 'never' in lines[broken]]).toEqual([0, 'brief', true, false])
  expect(lines[broken].why).toContain('damaged')
  record(shop, (one) => { one.will = {} })
  expect((await step(shop)).why).toStartWith('begins: ')
  for (const words of [[], ['--order'], [`--step=${shop}`, shop, '--order'], [`--look=${shop}`, '--order'], [`--look=${shop}`, `--step=${shop}`], [`--folder=${none}`, '--clis=codex'], [`--own=${shop}`, '--by=Ana'], [`--agree=${shop}`, '--by=Ana'], [`--finish=${shop}`], [`--mend=${shop}`, shop]]) expect((await create(...words)).code).toBe(2)
  expect(existsSync(none)).toBe(false)
})

