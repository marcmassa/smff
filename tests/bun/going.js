// A real project of the version of before (FEAT-025, T49): made, used and closed with the commands in Python of that commit, and brought to
// this version, cut and taken back. That Python is the product of before at work, not a test of it.
import { afterAll } from 'bun:test'
import { lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, readlinkSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { MANIFEST, until } from './gates.js'
import { ROOT } from './git.js'
import { BOOT, ID, LIST, NAME, person, prepare, prepared, setup, start } from './story.js'
import { digest, put, script } from './program.js'
import { withoutPython } from './switch.js'

// The last version in Python that was published, which the tag `gates-python-last` names. By its number: a clone can lack the tag.
const BEFORE = '5c2d7fd', MODULES = 'factory,insight,orders,pace,program'
export const BACKUPS = '.harness/backups', INVENTORY = '.harness/installed.json', OLD = { id: 'FEAT-700', name: 'mooring' }
export const MINE = { 'DESIGN.md': '# Ours\n', 'docs/sdd.md': 'our way\n', 'steering/ours.md': 'ours\n', 'notes.txt': 'ours\n' }
/** What a person has besides the files of SMFF, and the records of what was done. */
export const THEIRS = [...Object.keys(MINE), LIST, MANIFEST, 'sail.txt', 'hooks/story.sh', `specs/${ID}-${NAME}`, `specs/${OLD.id}-${OLD.name}`, 'progress']

let place, before
const copy = (from, to) => { if (Bun.spawnSync(['cp', '-RPp', from, to]).exitCode) throw new Error(`${from} was not copied`) }
function git(cwd, ...words) {
  const { exitCode, stdout, stderr } = Bun.spawnSync(['git', '-C', cwd, ...words])
  if (exitCode) throw new Error(`git ${words.join(' ')}: ${stderr}`)
  return stdout.toString().trim()
}

/** Once in each suite: this version, the checkout of before, and a project of it with a feature done and another in progress. */
export async function prepareGoing() {
  if (Bun.spawnSync(['git', '-C', ROOT, 'cat-file', '-e', `${BEFORE}^{commit}`], { stderr: 'ignore' }).exitCode) {
    throw new Error(`this clone does not have ${BEFORE}, the version of before, and without it nothing is tried here. Bring it: git fetch --unshallow`)
  }
  await prepare()
  place = realpathSync(mkdtempSync(join(tmpdir(), 'going ')))
  before = join(place, 'smff of before')
  git(place, 'clone', '-q', '--shared', '--no-checkout', ROOT, before)
  git(before, '-c', 'advice.detachedHead=false', 'checkout', '-q', BEFORE)
  const at = person()
  try {
    mkdirSync(at.root)
    await at.call([join(before, BOOT), 'export', at.root, '--modules', MODULES])
    await at.g('init', '-q', '-b', 'main')
    await at.g('config', 'core.hooksPath', '.githooks')
    setup(at)
    for (const [name, text] of Object.entries(MINE)) at.write(name, text)
    at.write(LIST, { features: [{ id: ID, name: NAME, sdd: true, status: 'pending' }, { ...OLD, sdd: true, status: 'pending' }], rules: { maxConcurrent: 2 } })
    await at.call([BOOT, 'claude-code'])
    await at.save('pending')
    await first(at)
    await start(at)
    await at.g('switch', '-q', 'main')
    rmSync(at.env.STORY_LOG)
    copy(at.root, join(place, 'project'))
  } finally { await at[Symbol.asyncDispose]() }
}
afterAll(() => { if (place) rmSync(place, { recursive: true, force: true }) })

/** A feature of before, from its spec to its end. */
async function first(at) {
  const spec = `specs/${OLD.id}-${OLD.name}`, flow = (name, ...words) => at.call([BOOT, `workflow-${name}`, '--feature-id', OLD.id, ...words]), person = ['--reviewer', 'Ada', '--evidence-ref', 'meeting']
  at.write(`${spec}/requirements.md`, '### R1 — Moor\nThe boat SHALL moor.\n')
  at.write(`${spec}/design.md`, '# Design\nOne line.\n')
  at.write(`${spec}/tasks.md`, '## Phase 1\n- [ ] T1 — Moor (R1)\n')
  await flow('transition', '--target', 'spec_ready')
  await flow('approve', ...person, '--spec-digest', (await at.call([BOOT, 'spec-digest', spec])).out.trim())
  await at.save('approved')
  await flow('transition', '--target', 'in_progress')
  await at.save('start')
  await at.g('switch', '-qc', 'feat/mooring')
  at.write('sail.txt', 'wind\n')
  at.write(`${spec}/tasks.md`, '## Phase 1\n- [x] T1 — Moor (R1)\n')
  await at.save('moored')
  await flow('review', '--decision', 'approved', ...person)
  await at.save('review')
  await at.g('switch', '-q', 'main')
  await at.g('merge', '--no-ff', '-qm', 'receive', 'feat/mooring')
  await at.call(['./check.sh', '--full'])
  await flow('transition', '--target', 'done')
  at.write('sail.txt', 'dock\n')
  await at.save('done')
}

/** A copy of that project, of somebody who has this version too. The first python3 of their PATH is false, but when they go back. */
export async function project() {
  const at = person(), { from, made } = prepared()
  withoutPython(at)
  copy(join(place, 'project'), at.root)
  const smff = (checkout) => (name, ...words) => at.run([join(checkout, BOOT), name, at.root, ...words.filter((one) => typeof one === 'string')], words.find((one) => typeof one === 'object'))
  const real = { PATH: process.env.PATH }
  put(join(at.base, 'cli/help'), readFileSync(join(before, 'tests/orders_support.py'), 'utf8').split("CLAUDE_HELP = '''")[1].split("'''")[0])
  script(join(at.base, 'cli/claude'), `case "$*" in *--help*) cat '${at.base}/cli/help'; exit;; esac\nwhile :; do sleep 0.1; done`)
  Object.assign(at, {
    /** An order that a person begins, with an invented CLI that never ends. Gives its name and its end. */
    async order() {
      const job = at.start([BOOT, 'order', '--cli=claude', '--may=read'], { PATH: `${at.base}/cli:${process.env.PATH}` }), all = '.git/smff/orders'
      job.stdin.write('Do it.')
      job.stdin.end()
      const id = () => (at.has(all) ? readdirSync(at.path(all)).filter((one) => one.startsWith('o-')).sort().at(-1) : null)
      await until(() => id() && at.has(`${all}/${id()}/order.json`) && at.json(`${all}/${id()}/order.json`).child, () => 'the order did not begin')
      return { id: id(), ended: job.ended }
    },
    /** Kill a command at the first moment when `when` is so. False: it ended before. */
    async cut([name, ...words], when) {
      const job = at.start([prepared().program, name, '--root', from, at.root, ...words])
      job.stdin.end()
      for (let n = 0; job.exitCode === null && !when(); n++) if (n % 100 === 99) await Bun.sleep(0)
      job.kill('SIGKILL')
      await job.ended
      return job.signalCode === 'SIGKILL'
    },
    real, now: smff(from),
    before: (name, ...words) => smff(before)(name, ...words, real),
    plan: async () => JSON.parse((await at.now('update-plan', '--release', made, '--render', '--json')).out),
    applies: async () => ['update-apply', '--release', made, '--render', '--plan', (await at.plan()).plan_digest],
    async apply() { const said = JSON.parse((await at.now(...await at.applies())).out); at.untouched(); return said },
    /** Each file with its mode and bytes, but for what Git keeps, the copies and what Python leaves when it runs. */
    files(names = ['']) {
      const found = {}, away = ['.git', BACKUPS]
      const look = (name) => {
        const path = at.path(name), info = lstatSync(path)
        if (away.includes(name) || name.endsWith('__pycache__')) return
        if (info.isDirectory()) for (const one of readdirSync(path)) look(name ? `${name}/${one}` : one)
        else found[name] = `${(info.mode & 0o777).toString(8)} ${info.isFile() ? digest(readFileSync(path)) : readlinkSync(path)}`
      }
      names.forEach(look)
      return found
    },
    journals: () => (at.has(BACKUPS) ? readdirSync(at.path(BACKUPS)).filter((one) => !one.includes('.restored-')) : []),
    stage: () => { try { return at.json(`${BACKUPS}/${at.journals()[0]}/journal.json`).state } catch { return null } },
  })
  return at
}
