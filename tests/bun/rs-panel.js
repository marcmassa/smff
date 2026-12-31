// What the tests of the panel share: a person with a home, a list and projects of its own, and a panel as its page uses it.
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from './built.js'
import { served } from './switch.js'

// The panel shows a day: at midnight what a test did a moment ago would be of yesterday. Here it is always noon.
const ahead = 12 - new Date().getUTCHours()
process.env.TZ = `Etc/GMT${ahead > 0 ? '-' : '+'}${Math.abs(ahead)}`

const place = realpathSync(mkdtempSync(join(tmpdir(), 'panel-'))), STORE = join(place, 'programs')
/** A checkout whose entries have the program: the panel starts them. */
export const SMFF = join(place, 'smff')
const panels = []
export let program
export const begin = () => { program = served(SMFF, STORE, build()) }
export const end = () => {
  for (const one of panels) one.kill('SIGKILL')
  rmSync(place, { recursive: true, force: true })
}

export const until = async (what, seconds = 15) => {
  for (let left = seconds * 20; left > 0; left--) {
    const found = await what()
    if (found) return found
    await Bun.sleep(50)
  }
  throw new Error(`it did not happen in ${seconds} s: ${what}`)
}

/** Git with the home of a person. */
export const git = ({ env }, root, ...words) => {
  const ran = Bun.spawnSync(['git', '-C', root, '-c', 'user.name=A', '-c', 'user.email=a@example.invalid', ...words], { env })
  if (ran.exitCode) throw new Error(ran.stderr.toString())
  return ran.stdout.toString().trim()
}

/** A person with a project whose spec waits for an approval, and whose command waits for the file `gate`. */
export function person(name) {
  const home = join(place, name), shop = join(home, 'code/shop'), api = join(home, 'code/api')
  const put = (file, text) => { mkdirSync(join(file, '..'), { recursive: true }); writeFileSync(file, text) }
  for (const root of [shop, api]) {
    put(join(root, '.agents/schemas/modules.json'), '{"format_version": 1, "modules": {}}')
    put(join(root, '.agents/schemas/versions.json'), readFileSync(join(SMFF, '.agents/schemas/versions.json')))
    put(join(root, '.agents/agentic.json'), '{"version": 1}')
    put(join(root, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "sample", "status": "spec_ready"}]}')
    put(join(root, '.agents/lib/workflow_cli.py'), "'--spec-digest'")
    put(join(root, '.agents/bootstrap.sh'), `echo ran >> "$HOME/ran"; while [ ! -e "$HOME/gate" ]; do sleep 0.05; done; echo end >> "$HOME/ran"`)
    for (const text of ['requirements', 'design', 'tasks']) put(join(root, `specs/F-1-sample/${text}.md`), '- [ ] X\n')
    Bun.spawnSync(['git', 'init', '-q', root], { env: { PATH: process.env.PATH, HOME: home, GIT_CONFIG_GLOBAL: '/dev/null' } })
  }
  const { XDG_CONFIG_HOME, XDG_CACHE_HOME, SMFF_ORDER, ...env } = process.env
  const ran = () => existsSync(join(home, 'ran')) ? readFileSync(join(home, 'ran'), 'utf8') : ''
  return { home, shop, api, ran, env: { ...env, HOME: home, GIT_CONFIG_GLOBAL: '/dev/null', SMFF_PROGRAMS: STORE }, kept: join(home, '.config/smff/panel.json') }
}

/** A panel of a person, and what its page does, once it read all the projects or `least` of them. */
export async function open({ home, shop, env }, least, exe = program) {
  const panel = Bun.spawn([exe, 'panel', '--root', SMFF, '--root', shop, '--port', '0'], { cwd: home, env, stdout: 'pipe', stderr: 'pipe' })
  panels.push(panel)
  let said = ''
  for await (const part of panel.stdout) if ((said += new TextDecoder().decode(part)).includes('\n')) break
  if (!said) throw new Error(await new Response(panel.stderr).text())
  const [, address, key] = said.match(/^panel: (http:\/\/127\.0\.0\.1:\d+)\/#(\S+)\n/)
  const send = async (path, body, headers = {}) => {
    const answer = await fetch(address + path, {
      method: body === undefined ? 'GET' : 'POST', body: body && JSON.stringify(body),
      headers: { 'X-Panel-Secret': key, ...(body && { Origin: address, 'Content-Type': 'application/json' }), ...headers },
    })
    return { status: answer.status, said: await answer.json().catch(() => null) }
  }
  const act = (action, project, more) => send('/act', { action, project, ...more })
  const ended = (code) => until(async () => {
    const { said } = await send(`/action?id=${code}`)
    return said && !['waiting', 'running'].includes(said.state) && said
  })
  await until(async () => { const { projects } = (await send('/data')).said; return projects.filter((one) => one.features?.length).length >= (least ?? projects.length) })
  const approve = async (project = shop, more = {}) => {
    const { digest, tasks } = (await send(`/spec?project=${encodeURIComponent(project)}&feature=F-1`)).said.decision
    return act('approve', project, { feature: 'F-1', digest, tasks, read: 'requirements,design', reviewer: 'Jo', answers: '{}', ...more })
  }
  return { panel, address, key, send, act, ended, approve, yes: (...codes) => send('/act', { codes }) }
}

/** Compiles `dead-disk.c`. The Git of Apple is arm64e, and ends at once with a library that is only of arm64. */
export function deadDisk(library) {
  const kind = process.platform !== 'darwin' ? ['-shared'] : ['-dynamiclib', ...(process.arch === 'arm64' ? ['-arch', 'arm64', '-arch', 'arm64e'] : [])]
  return Bun.spawnSync(['cc', ...kind, '-fPIC', '-w', '-o', library, join(import.meta.dir, 'dead-disk.c')])
}
