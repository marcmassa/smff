// What the suites of `create` share: a home and a folder for each test, a project that was just made, and a stand-in of an agent CLI.
import { afterAll, beforeAll, beforeEach, expect } from 'bun:test'
import { chmodSync, cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from './built.js'
import { CLAUDE } from './cli-help.js'
import { ROOT } from './git.js'
import { put, read } from './setup.js'

export const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-create-'))), RECORD = '.git/smff/create.json', WORDS = 'A shop {rules} for my «street»\n'
export const SIGN = read(ROOT, '.agents/skeletons/PROJECT.md').split('\n').find((line) => line.includes('Who agreed'))
export const PAGE = `# Shop\n\nA shop.\n\n${SIGN}\n`
export let program, at
let env, first, count = 0
/** Each suite calls it once. */
export function prepare() {
  beforeAll(() => { program = build(); first = undefined }, 280_000)
  beforeEach(() => {
    at = join(place, `t${count++}`)
    mkdirSync(join(at, 'code'), { recursive: true })
    mkdirSync(join(at, 'home'))
    env = { PATH: process.env.PATH, HOME: join(at, 'home'), TMPDIR: process.env.TMPDIR ?? '/tmp', XDG_CONFIG_HOME: join(at, 'settings'), XDG_CACHE_HOME: join(at, 'cache'), GIT_CONFIG_NOSYSTEM: '1' }
  })
  afterAll(() => rmSync(place, { recursive: true, force: true }))
}

export async function smff(words, { text = '', more = {}, during } = {}) {
  const ran = Bun.spawn([program, ...words], { cwd: ROOT, env: { ...env, ...more }, stdin: Buffer.from(text), stdout: 'pipe', stderr: 'pipe' })
  const [out, err, code] = await Promise.all([ran.stdout.text(), ran.stderr.text(), ran.exited, during?.(ran)])
  return { out, err, code: ran.signalCode ?? code }
}
export const create = (...words) => smff(['create', ...words])
export const make = (folder, more) => smff(['create', `--folder=${folder}`], { text: WORDS, ...more })
export const step = async (folder) => JSON.parse((await create(`--step=${folder}`)).out)
export const making = () => readdirSync(join(at, 'code')).filter((name) => name.startsWith('.smff-new-'))
export const record = (folder, how) => { const said = JSON.parse(read(folder, RECORD)); how(said); put(folder, RECORD, JSON.stringify(said)) }
/** A project of one creation, for the tests that change it. */
export async function project(name = 'shop') {
  const shop = join(at, 'code', name)
  if (!first) { const said = await make(shop); expect(said.code).toBe(0); first = join(place, 'first'); cpSync(shop, first, { recursive: true }) } else cpSync(first, shop, { recursive: true })
  return shop
}

/** The environment with a `claude` that does this in the folder of its order. */
export function agent(does) {
  const bin = join(at, 'bin')
  put(at, 'help', CLAUDE)
  put(bin, 'claude', `#!/bin/bash\ncase "$*" in *--help*) cat '${at}/help'; exit;; esac\n${does}\necho '{"type": "result", "is_error": false, "result": "Done."}'\n`)
  chmodSync(join(bin, 'claude'), 0o755)
  return { PATH: `${bin}:/usr/bin:/bin` }
}
