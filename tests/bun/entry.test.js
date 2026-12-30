// FEAT-025 T47. Only the test program sees the new catalogue.
import { beforeAll, afterAll, expect, test } from 'bun:test'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from './built.js'
import { ROOT, run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'entry-')))
const whole = join(place, 'whole'), core = join(place, 'core')
const MANIFEST = '.agents/agentic.json', MODULES = '.agents/schemas/modules.json', INVENTORY = '.harness/installed.json'
const text = (root, file) => readFileSync(join(root, file), 'utf8')
const read = (root, file) => JSON.parse(text(root, file))
const write = (root, file, value) => writeFileSync(join(root, file), JSON.stringify(value))
let program
const ask = (root, name, ...args) => run(place, program, name, '--root', root, ...args)

beforeAll(async () => {
  program = build()
  for (const [at, ...options] of [[whole], [core, '--modules', 'none']]) {
    const made = await run(ROOT, program, 'export', '--root', ROOT, at, ...options)
    if (made.code) throw new Error(made.err)
  }
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))

function project(from = whole) {
  const root = mkdtempSync(join(place, 'p-'))
  cpSync(from, root, { recursive: true })
  const catalogue = read(root, MODULES)
  write(root, MODULES, catalogue)
  return root
}

test('r1 every live route has exactly one help line, with all four ways of asking', async () => {
  const table = [...text(ROOT, 'rs/smff/src/entries.rs').matchAll(/\("([^"]+)", \w+, (\w+)\)/g)]
  const names = table.filter(([, , group]) => group !== 'Team').map(([, name]) => name).sort()
  for (const args of [[], ['help'], ['-h'], ['--help']]) {
    const { code, out, err } = await run(place, program, ...args)
    expect([code, err]).toEqual([0, ''])
    expect(out.trimEnd().split('\n').slice(2).map(line => line.match(/^  (\S+) +\S/)?.[1]).sort()).toEqual(names)
  }
  expect((await run(place, program, '--version')).out).toMatch(/^smff [a-f0-9]{64}\n$/)
})

test('r3 retired commands have a remedy, unknown words name the available CLIs', async () => {
  for (const name of ['profile', 'workflow-handoff', 'pilot-validate', '--list-renderers']) {
    const { code, err } = await run(place, program, name)
    expect([code, err]).toEqual([1, expect.stringMatching(/was retired\. .+\n$/)])
    expect(err.trim().split('\n')).toHaveLength(1)
  }
  const { code, err } = await run(place, program, 'absent\nword')
  expect(code).toBe(1)
  for (const word of ['no CLI', 'opencode', 'gemini-cli', 'claude-code', 'cursor', 'codex', 'antigravity', 'BOOTSTRAP.md']) expect(err).toContain(word)
  expect(err.trim().split('\n')).toHaveLength(1)
})

test('r3 a module needs every page and schema, and an omitted module cannot run', async () => {
  const root = project()
  expect((await ask(root, 'digest', '--help')).code).toBe(0)
  expect((await ask(root, 'verify', '--help')).code).toBe(0)
  rmSync(join(root, '.agents/commands/fix.md'))
  expect(await ask(root, 'verify', '--help')).toMatchObject({ code: 2, err: expect.stringContaining('fix.md') })
  rmSync(join(root, '.agents/schemas/activity.json'))
  for (const at of [root, project(core)]) {
    const { code, err } = await ask(at, 'digest', '--help')
    expect(code).toBe(2)
    for (const word of ['insight', 'export --modules', 'update-apply --modules', 'activity.json']) expect(err).toContain(word)
  }
})

test('r3 a required directory needs contents, and an invalid path cannot stand in for a file', async () => {
  const root = project()
  const catalogue = read(root, MODULES)
  const paths = catalogue.modules.insight.paths
  paths.push('docs/maps/')
  mkdirSync(join(root, 'docs/maps'))
  write(root, MODULES, catalogue)
  expect(await ask(root, 'digest', '--help')).toMatchObject({ code: 2, err: expect.stringContaining('docs/maps/') })
  writeFileSync(join(root, 'docs/maps/log.md'), 'log')
  expect((await ask(root, 'digest', '--help')).code).toBe(0)
  paths.push('../outside')
  write(root, MODULES, catalogue)
  expect(await ask(root, 'digest', '--help')).toMatchObject({ code: 2, err: expect.stringContaining('invalid module path') })
})

test('r3 a missing catalogue and an invalid module list stop a write', async () => {
  const root = project()
  for (const [modules, reason] of [[false, 'not a list'], [['pace', 'pace'], 'repeats'], [['absent'], 'valid modules'], [['measures'], 'without']]) {
    write(root, MANIFEST, { modules })
    expect(await ask(root, 'opencode')).toMatchObject({ code: 1, err: expect.stringContaining(reason) })
  }
  rmSync(join(root, MODULES))
  expect(await ask(root, 'digest', '--help')).toMatchObject({ code: 2, err: expect.stringContaining(MODULES) })
  expect(existsSync(join(root, 'opencode.json'))).toBe(false)
})

test('r3 an enabled setting or a selector cannot silently lose its module before a write', async () => {
  const root = project()
  const manifest = read(root, MANIFEST)
  rmSync(join(root, 'docs/telemetry.md'))
  rmSync(join(root, 'docs/check-plan.md'))
  for (const [settings, need] of [
    [{ telemetry: { posthog: {} } }, 'telemetry'],
    [{ quality_checks: [{ command: ['cargo', '{affected:cargo}'] }] }, 'pace'],
    [{ modules: ['pace'] }, 'check-plan.md'],
  ]) {
    write(root, MANIFEST, { ...manifest, ...settings })
    const { code, err } = await ask(root, 'opencode')
    expect([code, err]).toEqual([1, expect.stringContaining(need)])
    expect(existsSync(join(root, 'opencode.json'))).toBe(false)
  }
  write(root, MANIFEST, { ...manifest, modules: ['team'], telemetry: { posthog: false } })
  expect(await ask(root, 'opencode')).toMatchObject({ code: 0, err: expect.stringContaining('team') })
})

test('r3 unknown formats stop before a write, while readers can still inspect the project', async () => {
  const root = project(), log = 'progress/sample.md'
  writeFileSync(join(root, log), 'kept')
  for (const [name, key] of [[MANIFEST, 'version'], [INVENTORY, 'format_version'], [MODULES, 'format_version']]) {
    const saved = read(root, name)
    write(root, name, { ...saved, [key]: 999 })
    const request = await run(place, program, 'archive-log', log, '--root=' + root)
    expect(request.code).toBe(name === MODULES ? 2 : 1)
    expect(request.err).toContain('format_version')
    expect(text(root, log)).toBe('kept')
    expect(existsSync(join(root, 'progress/archive'))).toBe(false)
    for (const gate of ['check', 'workflow-transition', 'verify', 'integrate', 'phase-checks']) {
      expect(await ask(root, gate)).toMatchObject({ code: 2, err: expect.stringContaining('format_version') })
    }
    expect((await ask(root, 'help')).code).toBe(0)
    expect((await ask(root, 'detect', '--clis')).code).toBe(0)
    if (name !== MODULES) {
      expect((await ask(root, 'digest', '--help')).code).toBe(0)
      expect(await ask(root, 'spec-check')).toMatchObject({ code: 1, err: expect.stringContaining('[FAIL] versions:') })
    }
    write(root, name, saved)
  }
  expect((await ask(root, 'archive-log', log)).code).toBe(0)
  expect(text(root, log)).toContain('progress/archive/')
})

test('r3 version counts inventory states and distinguishes a missing, newer or linked inventory', async () => {
  const root = project()
  const data = read(root, INVENTORY)
  const file = 'docs/telemetry.md'
  data.files = { [file]: data.files[file], [MANIFEST]: { ownership: 'seed', sha256: null }, missing: data.files[file], 'docs/orders.md': { ownership: 'framework', sha256: null } }
  write(root, INVENTORY, data)
  expect((await ask(root, 'version')).out).toContain('1 unchanged, 1 modified, 1 missing, 1 uncertain')
  write(root, INVENTORY, { ...data, format_version: 99 })
  expect(await ask(root, 'version')).toMatchObject({ code: 1, out: '', err: expect.stringContaining('[FAIL] versions: unsupported inventory') })
  rmSync(join(root, INVENTORY))
  expect(await ask(root, 'version')).toMatchObject({ code: 0, out: expect.stringContaining('installed: no .harness/installed.json') })
  symlinkSync(join(core, INVENTORY), join(root, INVENTORY))
  expect(await ask(root, 'version')).toMatchObject({ code: 1, out: '', err: expect.stringContaining('symlink') })
})

test('r10 while an update is cut an order can be stopped, and none can begin', async () => {
  const root = project(), at = join(root, '.harness/backups/one')
  mkdirSync(at, { recursive: true })
  writeFileSync(join(at, 'journal.json'), '{"state": "started"}')
  const cut = expect.stringContaining('was cut and not finished')
  expect(await ask(root, 'order', '--cli=codex', '--may=read')).toMatchObject({ code: 2, err: cut })
  const said = await ask(root, 'order', '--stop=o-1798569501402-7b9084')
  expect([said.code === 0, said.err]).toEqual([false, expect.not.stringContaining('was cut')])
  expect(said.err).not.toBe('')
})
