// What the suites of the update share: an export of this checkout, copies of it, and a program that says it is the one that it asks for.
import { afterAll, beforeAll, expect } from 'bun:test'
import { createHash } from 'node:crypto'
import { chmodSync, cpSync, mkdirSync, mkdtempSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from './built.js'
import { ROOT } from './git.js'
import { put, read } from './setup.js'

export const place = realpathSync(mkdtempSync(join(tmpdir(), 'update-'))), whole = join(place, 'whole'), empty = join(place, 'empty')
export const INVENTORY = '.harness/installed.json', BACKUPS = '.harness/backups', LIB = '.agents/lib'
export let program
let copies = 0

export async function smff(command, args, env = {}, during) {
  const ran = Bun.spawn([program, command, '--root', ROOT, ...args], { cwd: place, env: { ...process.env, ...env }, stdin: 'ignore', stdout: 'pipe', stderr: 'pipe' })
  const [out, err, code] = await Promise.all([ran.stdout.text(), ran.stderr.text(), ran.exited, during?.(ran)])
  return { out, err, code }
}
export const plan = async (root, release, env) => {
  const said = await smff('update-plan', [root, '--json', ...(release ? ['--release', release] : [])], env)
  expect([said.code, said.err]).toEqual([0, ''])
  const found = JSON.parse(said.out)
  return { ...found, of: (path) => found.actions.find((one) => one.path === path), notes: (found.notes ?? []).join('\n') }
}
export const refused = async (root, why, ...more) => expect(await smff('update-plan', [root, ...more])).toMatchObject({ code: 1, out: '', err: expect.stringContaining(why) })
export const copy = () => { const root = join(place, `p${copies++}`); cpSync(whole, root, { recursive: true }); return root }
export const sum = (text) => createHash('sha256').update(text).digest('hex')
export const record = (root, how) => { const said = JSON.parse(read(root, INVENTORY)); how(said.files, said); put(root, INVENTORY, JSON.stringify(said)) }
/** As if SMFF had left this file so. */
export const left = (root, name, text) => { put(root, name, text); record(root, (files) => { files[name] = { ownership: 'framework', sha256: sum(text) } }) }
/** A release without these files. */
export const without = (...names) => { const root = copy(); for (const name of names) rmSync(join(root, name)); record(root, (files) => names.forEach((name) => delete files[name])); return root }
/** A project that an earlier version left: files to replace, to add and to remove, one that the person changed and one that they keep. */
export function older() {
  const old = copy()
  for (const name of ['check.sh', '.agents/bootstrap.sh', '.agents/schemas/modules.json', 'docs/sdd.md', '.agents/program/source']) left(old, name, `${read(whole, name)}\n`)
  left(old, 'docs/gone/away.md', 'as it was')
  rmSync(join(old, 'docs/templates'), { recursive: true, force: true })
  rmSync(join(old, 'steering'), { recursive: true })
  rmSync(join(old, 'docs/create.md'))
  record(old, (files, said) => {
    said.framework_version = '0.9.0'
    delete files['docs/create.md']
    files['docs/telemetry.md'].ownership = 'seed'
  })
  put(old, 'docs/panel.md', 'mine')
  return old
}
/** A store with a program that only says its version, as the launcher asks. `refusals` are those of a plan without it. */
export function programs(refusals) {
  const store = join(place, 'store'), source = read(whole, '.agents/program/source').split('\n')[0]
  const text = `#!/bin/sh\necho smff ${source}\n`, target = refusals.match(/--pack=(\S+)/)[1]
  put(store, sum(text), text)
  chmodSync(join(store, sum(text)), 0o500)
  put(store, `${source}.${target}`, `${source}\n${target}\n${sum(text)}\n`)
}
export const store = () => { const at = join(place, 'store'); mkdirSync(at, { mode: 0o700, recursive: true }); return { SMFF_PROGRAMS: at } }

/** Each suite calls it once. */
export function prepare() {
  beforeAll(async () => {
    program = build()
    mkdirSync(empty, { recursive: true })
    expect(await smff('export', [whole])).toMatchObject({ code: 0, err: '' })
  }, 280_000)
  afterAll(() => rmSync(place, { recursive: true, force: true }))
}
