// FEAT-025, phase 40: a folder and the projects under one, by rs/look alone. Its door is rs/look/tests/probe.rs, as the panel will call it.
import { afterAll, beforeAll, beforeEach, expect, test } from 'bun:test'
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, renameSync, rmSync, symlinkSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { built } from './built.js'
import { ROOT } from './git.js'
import { put } from './setup.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-look-')))
let probe, at, env, count = 0
beforeAll(async () => {
  probe = built('examples/look-probe', ['-p', 'look', '--example', 'look-probe'])
}, 280_000)
beforeEach(() => {
  at = join(place, `t${count++}`)
  mkdirSync(join(at, 'home'), { recursive: true })
  env = { PATH: process.env.PATH, HOME: join(at, 'home'), TMPDIR: process.env.TMPDIR ?? '/tmp', XDG_CONFIG_HOME: join(at, 'settings'), PROBE_SMFF: ROOT }
})
afterAll(() => rmSync(place, { recursive: true, force: true }))

const start = (words, more) => Bun.spawn(words, { cwd: at, env: { ...env, ...more }, stdin: 'ignore', stdout: 'pipe', stderr: 'pipe' })
async function ran(words, more) {
  const child = start(words, more), [out, err, code] = await Promise.all([child.stdout.text(), child.stderr.text(), child.exited])
  return { out, err, code }
}
const lines = (out) => out.trim().split('\n').map((line) => JSON.parse(line))
const look = async (folder, more) => lines((await ran([probe, 'look', folder, '--json'], more)).out)[0]

function project(name, data = {}) {
  const root = join(at, name)
  put(root, '.agents/agentic.json', JSON.stringify({ subagents: ['one'], ...data }))
  put(root, '.harness/installed.json', '{}')
  return root
}
function repository(root, config = '') {
  put(root, '.git/HEAD', 'ref: refs/heads/main\n')
  put(root, '.git/config', config)
  for (const name of ['objects', 'refs', 'hooks']) mkdirSync(join(root, '.git', name), { recursive: true })
  return root
}
const from = (origin) => `[remote "origin"]\nurl = ${origin}\n`
const list = (...projects) => put(at, 'settings/smff/panel.json', JSON.stringify({ version: 1, projects }))
const script = (root, name, does) => { put(root, name, `#!/bin/sh\n${does}\n`); chmodSync(join(root, name), 0o755) }
const isAlive = (pid) => { try { process.kill(pid, 0); return true } catch { return false } }
async function gone(pid) {
  for (let turn = 0; turn < 60 && isAlive(pid); turn++) await Bun.sleep(50)
  return !isAlive(pid)
}
async function written(file) {
  for (let turn = 0; turn < 100 && !(existsSync(file) && readFileSync(file, 'utf8').endsWith('\n')); turn++) await Bun.sleep(50)
  return Number(readFileSync(file, 'utf8'))
}

/** One folder of each kind. */
function made() {
  const all = {
    listed: repository(project('code/listed'), from('https://host/shop.git')), clone: repository(project('code/clone'), from('https://me:secret@host/shop')),
    plain: project('code/plain'), examples: project('code/examples', { _template_subagents_examples: ['x'] }), old: project('code/old'), smff: project('code/smff'),
    broken: project('code/broken'), inside: join(at, 'code/plain/api'), none: join(at, 'code/none é $x'), tree: project('code/tree'), half: project('code/half'), copy: project('code/copy'),
    settings: repository(project('code/settings'), '[core]\npager = less\neditor = "vi \\u202e"\n[alias]\nst = status\nx = !ls\n[include]\npath = ../x\n'.replace('\\u202e', '\u202e')),
  }
  for (const one of ['old', 'smff']) rmSync(join(all[one], '.harness/installed.json'))
  mkdirSync(join(all.smff, '.agents/skeletons'))
  put(all.broken, '.agents/agentic.json', '{')
  for (const one of ['inside', 'none']) mkdirSync(all[one], { recursive: true })
  put(all.half, 'PROJECT.md', `# Sample\n<!-- smff:write Say \u202e what -->\n${'## Empty\n'.repeat(30)}`)
  put(all.half, 'feature_list.json', '{"project": "smff:write The name",\r\n"features": []}')
  put(all.tree, '.git', 'gitdir: ../listed/.git/worktrees/side\n')
  put(all.copy, '.harness/review-copy.json', JSON.stringify(all.plain))
  script(all.settings, '.git/hooks/pre-push', 'exit 1')
  put(all.settings, '.git/hooks/pre-commit.sample', '')
  symlinkSync(all.plain, join(at, 'code/link'))
  project('code/node_modules/no')
  list(all.listed)
  return all
}

test('a folder of each kind says what it is', async () => {
  const all = made(), kinds = {}
  for (const [name, folder] of Object.entries({ ...all, link: join(at, 'code/link'), gone: join(at, 'gone'), file: join(all.half, 'PROJECT.md'), root: '/', home: '~', quoted: ` "${all.plain}/../plain" `, relative: 'code' })) {
    const said = await look(folder)
    kinds[name] = said.is ?? said.why
  }
  expect(kinds).toEqual({ listed: 'listed', clone: 'project', plain: 'project', examples: 'half', old: 'old', smff: 'smff', broken: 'none', inside: 'inside', none: 'none', tree: 'worktree', half: 'half', copy: 'project', settings: 'project', link: 'project', gone: 'gone', file: 'file', root: 'root', home: 'home', quoted: 'project', relative: 'relative' })
}, 60_000)

test('a search says the projects, copies, what is closed, and the whole', async () => {
  const all = made()
  chmodSync(all.none, 0)
  try {
    const mine = lines((await ran([probe, 'find', join(at, 'code'), '--json'])).out)
    expect(mine.some((line) => Object.keys(line).join() === 'last,seen')).toBe(true)
    expect(mine.at(-1).copies.map((one) => [one.folder, one.of])).toEqual([[all.copy, all.plain], [all.tree, all.listed], [all.clone, all.listed]])
    expect(mine.at(-1).closed.map((one) => one.folder)).toEqual([all.broken, all.none])
    const words = await ran([probe, 'find', 'code'])
    expect([words.code, words.out.trim().split('\n')]).toEqual([0, mine.at(-1).found.map((one) => one.shown)])
  } finally { chmodSync(all.none, 0o755) }
}, 60_000)

test('nothing of the project runs, and no secret of an address is shown', async () => {
  const root = repository(project('shop'), `[core]\nfsmonitor = "touch ${at}/ran"\npager = https://me:se'cret@host/\n[filter "x"]\nclean = touch ${at}/ran\nprocess = touch ${at}/ran\n[credential "https://me:hidden@host"]\nhelper = x --url=https://host/?token=hidden\n[include]\npath = ${at}/other\n`)
  put(at, 'other', '[core]\neditor = trap\n')
  put(root, '.gitattributes', '* filter=x\n')
  put(root, 'PROJECT.md', '<!-- smff:write use https://me:a hidden word@host/ -->\n')
  for (const name of ['bin/git', '.git/hooks/post-checkout', '.git/hooks/reference-transaction']) script(root, name, `touch ${at}/ran`)
  mkdirSync(join(at, 'links'))
  symlinkSync(join(root, 'bin/git'), join(at, 'links/git'))
  const said = await look(root, { PATH: `${root}/bin:${at}/links:bin:${env.PATH}` })
  expect(existsSync(join(at, 'ran'))).toBe(false)
  expect(said.programs.map((one) => one.name)).toEqual(['core.fsmonitor', 'core.pager', 'filter.x.clean', 'filter.x.process', 'credential.https://[redacted]@host.helper', 'include.path'])
  expect(said.hooks).toEqual(['post-checkout', 'reference-transaction'])
  expect(said.left.places).toEqual([['PROJECT.md', 1, 'use https://[redacted]@host/']])
  expect(JSON.stringify(said)).not.toMatch(/hidden|se'cret|trap/)
})

test('no link leaves the project', async () => {
  const root = repository(project('shop')), outside = repository(project('outside'), '[core]\npager = SECRET\n')
  put(outside, 'PROJECT.md', '<!-- smff:write SECRET -->\n')
  put(root, 'PROJECT.md', 'x\n')
  mkdirSync(join(root, 'steering'))
  mkdirSync(join(outside, 'steering'))
  for (const name of ['PROJECT.md', 'steering', '.harness', '.agents', '.git/config', '.git/hooks', '.git/HEAD', '.git/objects', '.git']) {
    renameSync(join(root, name), join(root, 'kept'))
    symlinkSync(join(outside, name), join(root, name))
    const said = await look(root)
    expect([name, said.why]).toEqual([name, expect.stringContaining('link that leaves')])
    expect(JSON.stringify(said)).not.toContain('SECRET')
    rmSync(join(root, name))
    renameSync(join(root, 'kept'), join(root, name))
  }
  expect((await look(root)).why).toBe(null)
}, 30_000)

test('a git that does not answer hides no project, and is killed with all that it started', async () => {
  const root = repository(project('code/slow'), '[core]\npager = x\n')
  project('code/well')
  script(at, 'bin/git', `/bin/sleep 60 &\necho $! > ${at}/pid\nwait`)
  const began = Date.now(), said = await look(root, { PATH: `${at}/bin` })
  expect([said.is, said.programs, said.can]).toEqual(['project', null, 'add'])
  expect(said.why).toContain('git takes too long')
  expect(Date.now() - began).toBeLessThan(7000)
  expect(await gone(await written(join(at, 'pid')))).toBe(true)
  const found = lines((await ran([probe, 'find', join(at, 'code'), '--json'], { PATH: `${at}/bin` })).out).at(-1).found
  expect(found.map((one) => one.folder)).toEqual([root, join(at, 'code/well')])
}, 30_000)

test('what looks at the folder ends when who asked is killed', async () => {
  const root = repository(project('shop'), '[core]\npager = x\n')
  script(at, 'bin/git', `echo $PPID > ${at}/worker\necho $$ > ${at}/pid\nexec /bin/sleep 60`)
  const asked = start([probe, 'look', root, '--json'], { PATH: `${at}/bin` })
  const [worker, git] = [await written(join(at, 'worker')), await written(join(at, 'pid'))]
  expect(isAlive(worker)).toBe(true)
  asked.kill('SIGKILL')
  expect([await gone(worker), await gone(git)]).toEqual([true, true])
}, 20_000)

test('the page gets the words that it knows, and a list that cannot be used is said', async () => {
  const answer = async (asked) => lines((await ran([probe, 'answer', JSON.stringify(asked)])).out)[0]
  for (const asked of [{}, { folder: 1 }, { folder: 'x', search: '/' }, { place: 'x' }]) expect(await answer(asked)).toEqual([409, { why: 'request' }])
  for (const [folder, why] of [['', 'empty'], ['""', 'empty'], ['x', 'relative'], ['C:\\x', 'windows'], ['\\\\x', 'windows'], ['/a\0', 'text']]) {
    expect((await answer({ folder }))[1].why).toBe(why)
    expect((await answer({ search: folder }))[1]).toMatchObject({ why, found: [], end: 'silent' })
  }
  const root = project('shop')
  expect(await answer({ folder: root })).toMatchObject([200, { is: 'project', can: 'add', command: null }])
  put(at, 'settings/smff/panel.json', '{')
  expect((await answer({ folder: root }))[1]).toMatchObject({ is: null, can: null, why: expect.stringContaining('is not a list of projects') })
  expect(await ran([probe, 'look', root])).toMatchObject({ code: 1, err: expect.stringContaining('is not a list of projects') })
})
