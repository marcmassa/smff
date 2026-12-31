// An invented Claude Code for the tests of a talk (FEAT-029). No agent CLI is started: PATH has only this one, which does with its settings
// what Claude Code was seen to do, or says that it does: a hook refuses first, then a rule that asks, then a hook or a rule of the person.
import { afterAll, afterEach, beforeAll, beforeEach } from 'bun:test'
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { built } from './built.js'
import { CLAUDE } from './cli-help.js'
import { run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-talk-ask-')))
const probe = join(place, 'store', 'ab'.repeat(32))
export const put = (path, said, mode = 0o644) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
export const read = (path) => (existsSync(path) ? readFileSync(path, 'utf8') : '')
export const until = async (is, seconds = 15) => { for (const end = Date.now() + seconds * 1000; ; await Bun.sleep(20)) { const said = await is(); if (said || Date.now() > end) return said } }
export let at, shop
let begun = [], count = 0

/** A message is JSON: the tools that it uses, one after another. `person` is what the settings of the person say. With the file `later` it
 *  uses those tools once its turn ended; with `loose` it ends its turn with a question open, and keeps its answer in `heard`. */
const INVENTED = `
import { spawnSync } from 'node:child_process'
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
const args = process.argv.slice(2), word = (name) => args[args.indexOf(name) + 1]
if (args.includes('--help')) { console.log(readFileSync(join(AT, 'help'), 'utf8')); process.exit() }
const given = JSON.parse(word('--settings')), person = JSON.parse(readFileSync(join(AT, 'person'), 'utf8'))
writeFileSync(join(AT, 'given'), JSON.stringify({ args, given, env: process.env })); writeFileSync(join(AT, 'pid'), String(process.pid))
const settings = { ...person, ...given, sandbox: { ...person.sandbox, ...given.sandbox } }, session = args.includes('--resume') ? word('--resume') : word('--session-id')
const say = (said) => process.stdout.write(JSON.stringify(said) + '\\n')
const rule = (list, tool) => (list ?? []).includes(tool)
const answers = {}
const reader = (async function* () { let rest = ''; for await (const part of process.stdin) { rest += part; const lines = rest.split('\\n'); rest = lines.pop(); yield* lines.filter(Boolean).map((line) => JSON.parse(line)) } })()
function hook(use, mode) {
  if (settings.disableAllHooks) return {}
  const one = settings.hooks.PreToolUse[0].hooks[0]
  const input = { session_id: session, cwd: use.cwd ?? process.cwd(), permission_mode: mode ?? 'default', hook_event_name: 'PreToolUse', tool_name: use.tool, tool_input: use.input, tool_use_id: use.id }
  const ran = spawnSync(one.command, one.args, { input: JSON.stringify(input), timeout: one.timeout * 1000 })
  if (ran.status !== 0) return { permissionDecision: one.onFailure === 'block' || ran.status === 2 ? 'deny' : undefined, permissionDecisionReason: String(ran.stderr) }
  return String(ran.stdout).trim() ? JSON.parse(ran.stdout).hookSpecificOutput : {}
}
async function decide(use) {
  const said = hook(use, use.mode)
  if (said.permissionDecision === 'deny') return { no: said.permissionDecisionReason }
  if (person.lets) return {} // a PermissionRequest hook of the person, which answers before
  const sandboxed = settings.sandbox?.enabled && settings.sandbox.autoAllowBashIfSandboxed && use.tool === 'Bash'
  const asks = rule(settings.permissions?.ask, use.tool) || use.tool === 'AskUserQuestion'
  if (sandboxed || !asks && (said.permissionDecision === 'allow' || rule(person.permissions?.allow, use.tool))) return {}
  say({ type: 'control_request', request_id: 'r-' + use.id, request: { subtype: 'can_use_tool', tool_name: use.tool, input: use.input, tool_use_id: use.id } })
  for (;;) {
    const { value: line, done } = await reader.next()
    if (done) process.exit()
    if (line.type === 'control_request') return { stop: true }
    const got = line.response.response
    if (line.response.request_id === 'r-' + use.id) return got.behavior === 'allow' ? { input: got.updatedInput } : { no: got.message ?? line.response.error }
  }
}
let count = 0
say({ type: 'system', subtype: 'init', permissionMode: 'default', session_id: session })
async function work(uses) {
  for (const use of uses) {
    use.id = 'use-' + process.pid + '-' + ++count
    say({ type: 'assistant', message: { content: [{ type: 'tool_use', id: use.id, name: use.tool, input: use.input }] }, parent_tool_use_id: null })
    const said = await decide(use), input = said.input ?? use.input
    if (said.stop) break
    let text = said.no ?? 'well', failed = false
    if (!said.no && use.tool === 'Bash') { const ran = spawnSync('/bin/bash', ['-c', input.command]); failed = ran.status !== 0; text = (failed ? 'Exit code ' + ran.status + '\\n' : '') + ran.stdout }
    if (!said.no && use.tool === 'Write') { mkdirSync(dirname(input.file_path), { recursive: true }); writeFileSync(input.file_path, input.content) }
    if (!said.no && input.answers) text = JSON.stringify(input.answers)
    appendFileSync(join(AT, 'ran'), JSON.stringify({ tool: use.tool, no: said.no, text }) + '\\n')
    say({ type: 'user', message: { content: [{ type: 'tool_result', tool_use_id: use.id, content: text, is_error: Boolean(said.no) || failed }] }, parent_tool_use_id: null })
  }
}
const over = () => say({ type: 'result', subtype: 'success', is_error: false, usage: {} })
for await (const line of reader) {
  if (line.type !== 'user') continue
  await work(JSON.parse(line.message.content))
  if (existsSync(join(AT, 'loose'))) {
    say({ type: 'control_request', request_id: 'r-loose', request: { subtype: 'can_use_tool', tool_name: 'Bash', input: { command: 'touch made' }, tool_use_id: 'u-loose' } }); over()
    let heard
    do heard = (await reader.next()).value; while (heard?.type === 'user') // a message that came meanwhile is no answer
    writeFileSync(join(AT, 'heard'), JSON.stringify(heard ?? null))
  }
  over()
  if (existsSync(join(AT, 'later'))) { await new Promise((done) => setTimeout(done, 700)); await work(JSON.parse(readFileSync(join(AT, 'later'), 'utf8'))); over() }
}
`
export const bash = (command, more = {}) => ({ tool: 'Bash', input: { command }, ...more })
export const write = (name, content = 'new', more = {}) => ({ tool: 'Write', input: { file_path: join(shop, name), content }, ...more })
export const person = (said) => put(join(at, 'person'), JSON.stringify(said))
export const ran = () => read(join(at, 'ran')).split('\n').filter(Boolean).map((line) => JSON.parse(line))

/** `more`: `--resume=` of one that goes on. */
export async function talk(may, uses, rests = 1_800_000, more = '--cli=claude') {
  const child = Bun.spawn([probe, `${rests}`, 'talk', more, `--may=${may}`], { stdin: 'pipe', stdout: 'pipe', stderr: 'pipe', cwd: shop, env: { HOME: join(at, 'home'), TMPDIR: process.env.TMPDIR, GIT_CONFIG_NOSYSTEM: '1', PATH: `${at}/bin:/usr/bin:/bin` } })
  begun.push(child)
  let out = ''
  const errors = child.stderr.text()
  ;(async () => { for await (const part of child.stdout) out += Buffer.from(part) })()
  const one = {
    child,
    tell: (said) => { child.stdin.write(`${JSON.stringify(said)}\n`); child.stdin.flush() },
    use: (...all) => one.tell({ do: 'say', text: ` ${JSON.stringify(all)}` }),
    record: () => JSON.parse(read(join(shop, '.git/smff/talks', one.id, 'talk.json'))),
    lines: (kind) => read(join(shop, '.git/smff/talks', one.id, 'lines.jsonl')).split('\n').filter(Boolean).map((line) => JSON.parse(line)).filter((line) => line.kind === kind),
    /** The question that waits, other than one that was seen. */
    asked: async (not) => { const said = await until(() => { const { state, question } = one.record(); return state === 'asks' && question.digest !== not && question }); if (!said) throw new Error(`nothing is asked: ${JSON.stringify(ran())}`); return said },
    answer: (question, yes, more = {}) => one.tell({ do: 'answer', digest: question.digest, yes, ...more }),
    is: (state) => until(() => one.record().state === state),
    end: () => { child.stdin.end(); return child.exited },
  }
  one.use(...uses)
  await until(() => out.includes('\n') || child.exitCode !== null)
  if (!out) throw new Error(await errors)
  one.id = JSON.parse(out).id
  return one
}

/** Before the tests of a file. */
export function begin() {
  beforeAll(() => {
    mkdirSync(join(place, 'store'))
    copyFileSync(built('examples/talk_probe', ['-p', 'talk', '--features', 'probe', '--example', 'talk_probe']), probe)
  }, 280_000)
  afterAll(() => rmSync(place, { recursive: true, force: true }))
  beforeEach(async () => {
    at = join(place, `${++count}`); shop = join(at, 'a shop ñ')
    for (const folder of [shop, join(at, 'home'), join(at, 'bin')]) mkdirSync(folder, { recursive: true })
    put(join(at, 'help'), `${CLAUDE}  --input-format <format>  Input format (choices: "text", "stream-json")\n  --settings <file-or-json>  Settings\n  --verbose  Override\n`)
    put(join(at, 'invented.js'), INVENTED.replaceAll('AT,', `${JSON.stringify(at)},`))
    put(join(at, 'bin/claude'), `#!/bin/bash\nexec '${process.execPath}' '${at}/invented.js' "$@"\n`, 0o755)
    person({})
    put(join(shop, 'run.sh'), 'echo checked\n')
    put(join(shop, '.agents/agentic.json'), '{"quality_checks": [{"id": "own", "command": ["bash", "run.sh"]}]}')
    put(join(shop, 'feature_list.json'), '{"features": []}')
    await run(shop, 'git', 'init', '-q')
  })
  afterEach(() => {
    for (const child of begun) if (child.exitCode === null) child.kill('SIGKILL')
    begun = []
    const pid = Number(read(join(at, 'pid')))
    if (pid) try { process.kill(pid, 'SIGKILL') } catch (error) { if (error.code !== 'ESRCH') throw error } // it can have ended
  })
}
