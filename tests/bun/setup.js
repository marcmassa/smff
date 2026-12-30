// What the suites of the setup share: an exported project with roles and commands of its own, and copies of it.
import { cpSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { afterAll, beforeAll } from 'bun:test'
import { build } from './built.js'
import { ROOT, run } from './git.js'

export const CLIS = ['opencode', 'gemini-cli', 'claude-code', 'cursor', 'codex', 'antigravity']
export const place = realpathSync(mkdtempSync(join(tmpdir(), 'setup-'))), whole = join(place, 'whole'), fresh = join(place, 'fresh')
export let program
let copies = 0
/** Each suite calls it once. */
export function prepare() {
  beforeAll(async () => {
    program = build()
    mkdirSync(place, { recursive: true })
    const made = await run(ROOT, program, 'export', '--root', ROOT, whole)
    if (made.code) throw new Error(made.err)
    // As it is exported, before anybody answers what `init` asks.
    cpSync(whole, fresh, { recursive: true })
    change(whole, (m) => {
      m.subagents = m._template_subagents_examples.filter((one) => ['architect-qa', 'implementer'].includes(one.name)).map(({ _lifecycle, _intent, category, ...one }) => ({ ...one, default: true }))
      m.subagents.push({ name: 'painter', mode: 'subagent', description: 'Draws ñ "é" {{ item.name }}', role_file: '.agents/subagents/painter/SUBAGENT.md' })
      m.commands.push({ name: 'own', description: 'Tab\t and "quotes"', body_file: 'docs/own.md' }, { name: 'gone', description: 'x', body_file: 'docs/gone.md' })
      m.steering = [{ file: 'steering/a.md', applies_to: ['*'] }, { file: 'steering/b.md', applies_to: ['painter'] }]
    })
    writeFileSync(join(whole, 'docs/own.md'), "---\na: 1\n---\nIt has ''' and {{ x }}\r\nend\n")
    writeFileSync(join(whole, 'Cargo.toml'), '')
  }, 280_000)
  afterAll(() => rmSync(place, { recursive: true, force: true }))
}

export const change = (root, how) => {
  const at = join(root, '.agents/agentic.json'), manifest = JSON.parse(readFileSync(at, 'utf8'))
  how(manifest)
  writeFileSync(at, JSON.stringify(manifest))
}
/** A copy of the project. An old one was not installed with a brief. */
export function project({ old = false, from = whole } = {}) {
  const root = join(place, `p${copies++}`)
  cpSync(from, root, { recursive: true })
  if (old) {
    rmSync(join(root, 'PROJECT.md'))
    const at = join(root, '.harness/installed.json'), installed = JSON.parse(readFileSync(at, 'utf8'))
    delete installed.files['PROJECT.md']
    writeFileSync(at, JSON.stringify(installed))
  }
  return root
}
/** What an agent answers: a text in each place that `init --pending` names, the name of the project, and a first feature. */
export async function answer(root) {
  const { out } = await render(root, 'init', '--pending'), places = [...out.matchAll(/^\s*(\S+?):(\d+)\b/gm)]
  if (!places.length) throw new Error(`nothing is left to write: ${out}`)
  for (const [, name, line] of places.filter(([, name]) => name !== 'feature_list.json')) {
    const lines = read(root, name).split('\n')
    lines[line - 1] = 'Written for a test.'
    put(root, name, lines.join('\n'))
  }
  const feature = { id: 'FEAT-001', name: 'sample', title: 'Sample', description: 'A feature for a test.', type: 'feat', status: 'pending', sdd: true, priority: 'P0', agent: 'implementer', sprint: 'S1' }
  put(root, 'feature_list.json', JSON.stringify({ ...JSON.parse(read(root, 'feature_list.json')), project: 'sample', features: [feature] }, null, 2))
}
export const render = (root, cli, ...more) => run(root, program, cli, '--root', root, ...more)
export const put = (root, name, content) => { mkdirSync(dirname(join(root, name)), { recursive: true }); writeFileSync(join(root, name), content) }
export const read = (root, name) => readFileSync(join(root, name), 'utf8')
/** Every file and folder, with what says that it was touched. */
export const all = (root) => Object.fromEntries(readdirSync(root, { recursive: true }).sort().map((name) => {
  const info = lstatSync(join(root, name), { bigint: true })
  return [name, info.isFile() ? `${info.ino} ${info.mtimeNs} ${readFileSync(join(root, name)).toString('base64')}` : `${info.mode}`]
}))
