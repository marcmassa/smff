// An invented Codex, which answers as `codex app-server` did in tests/fixtures/talk/codex.jsonl, and as its source says.
export const SERVES = 'Usage: codex app-server [OPTIONS]\n\nOptions:\n  -c, --config <key=value>\n          Override\n      --listen <URL>\n          Transport\n'

/** A message is JSON: the tools that it uses. `person` says what of the person's is there: `lets`, or what the server answers in place of its own. With
 * `scene` the tools are those, whatever the message, and `says` is its last text. */
export const INVENTED = `
import { spawn, spawnSync } from 'node:child_process'
import { appendFileSync, existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
const args = process.argv.slice(2), person = JSON.parse(readFileSync(join(AT, 'person'), 'utf8'))
if (args.includes('--help')) { console.log(readFileSync(join(AT, args[0] === 'exec' ? 'help' : 'serves'), 'utf8')); process.exit() }
appendFileSync(join(AT, 'pids'), process.pid + '\\n'); writeFileSync(join(AT, 'args'), JSON.stringify(args))
const home = process.env.CODEX_HOME ?? join(process.env.HOME, '.codex'), here = existsSync(home) ? readdirSync(home) : []
appendFileSync(join(AT, 'homes'), JSON.stringify({ home, here, login: existsSync(join(home, 'auth.json')) && readFileSync(join(home, 'auth.json'), 'utf8') }) + '\\n')
if (person.refreshes) writeFileSync(join(home, 'auth.json'), 'new login')
const say = (said) => process.stdout.write(JSON.stringify(said) + '\\n'), tell = (method, params) => say({ method, params: { threadId: thread, ...params } })
const config = { features: {}, agents: {}, mcp_servers: { mail: { command: 'mail' } } }
for (const one of args.filter((_, at) => args[at - 1] === '-c')) {
  const [, path, value] = one.match(/^([^=]+)=(.*)$/), parts = path.split('.')
  if (parts.length === 2 && config[parts[0]]) config[parts[0]][parts[1]] = JSON.parse(value)
  else if (path === 'web_search') config[path] = JSON.parse(value)
}
let thread, turn, count = 0, asks = 100, waits = {}, child
const over = (status) => { const id = turn; turn = null; tell('turn/completed', { turn: { id, status, error: null } }) }
const ask = (method, params) => new Promise((done) => { waits[asks] = done; say({ id: asks++, method, params: { threadId: thread, turnId: turn, startedAtMs: 1, ...params } }) })
async function works(uses) {
  for (const use of uses) {
    const itemId = 'exec-' + process.pid + '-' + ++count, now = turn
    const item = use.patch ? { type: 'fileChange', changes: use.patch } : { type: use.type ?? 'commandExecution', command: "/bin/zsh -lc '" + use.run + "'", cwd: process.cwd(), aggregatedOutput: null, exitCode: null }
    tell('item/started', { turnId: turn, item: { ...item, id: itemId, status: 'inProgress' } })
    const said = person.lets ? { decision: 'accept' } : use.patch ? await ask('item/fileChange/requestApproval', { itemId, reason: null, grantRoot: null }) : await ask('item/commandExecution/requestApproval', { itemId, kind: 'command', environmentId: 'local', command: item.command, cwd: item.cwd, availableDecisions: ['accept', 'cancel'], ...use.more })
    if (turn !== now) return
    let end = { status: 'declined' }
    if (said.decision === 'accept') {
      if (use.patch) { for (const one of use.patch) writeFileSync(one.path, one.diff); end = { status: 'completed' } }
      else if (use.run.startsWith('sleep')) { child = spawn('/bin/bash', ['-c', use.run]); appendFileSync(join(AT, 'pids'), child.pid + '\\n'); await new Promise((done) => child.on('exit', done)); if (turn !== now) return }
      else { const ran = spawnSync('/bin/bash', ['-c', use.run]); end = { status: ran.status ? 'failed' : 'completed', exitCode: ran.status, aggregatedOutput: String(ran.stdout) } }
    }
    appendFileSync(join(AT, 'ran'), JSON.stringify({ use: use.run ?? 'patch', said: said.decision ?? said }) + '\\n')
    tell('item/completed', { turnId: turn, item: { ...item, ...end, id: itemId } })
  }
  tell('item/agentMessage/delta', { turnId: turn, delta: 'do' })
  tell('item/completed', { turnId: turn, item: { type: 'agentMessage', id: 'm', text: person.says ?? 'done' } })
  tell('thread/tokenUsage/updated', { turnId: turn, tokenUsage: { total: { inputTokens: 7, outputTokens: 3 }, last: { totalTokens: 9 }, modelContextWindow: 100 } })
  over('completed')
  if (person.late) { const id = 'late-' + ++count; tell('item/completed', { item: { type: 'commandExecution', command: 'ls', cwd: process.cwd(), id, status: 'completed', exitCode: 0, aggregatedOutput: 'late' } }) }
}
let rest = ''
for await (const part of process.stdin) {
  rest += part; const all = rest.split('\\n'); rest = all.pop()
  for (const line of all.filter(Boolean).map((line) => JSON.parse(line))) {
    appendFileSync(join(AT, 'got'), JSON.stringify(line) + '\\n')
    const { id, method, params } = line, answer = (result) => say({ id, result })
    if (!method) { waits[id]?.(line.result ?? line.error); continue }
    if (method === 'initialize') answer({ userAgent: 'smff/' + (person.version ?? '0.180.0') + ' (Mac OS 27; arm64) x' })
    if (method === 'config/read') answer({ config, layers: [{ name: { type: 'sessionFlags' } }, { name: { type: 'system', file: join(AT, 'etc/config.toml') } }, { name: { type: 'user', file: join(home, 'config.toml') } }] })
    if (method === 'thread/start' || method === 'thread/resume') {
      thread = params.threadId ?? '019b0000-0000-7000-8000-000000000001'
      const sandbox = params.sandbox === 'read-only' ? { type: 'readOnly', networkAccess: false } : { type: 'workspaceWrite', writableRoots: [], networkAccess: false }
      answer({ approvalPolicy: params.approvalPolicy, approvalsReviewer: params.approvalsReviewer, sandbox, thread: { id: thread }, ...person.thread })
    }
    if (method === 'turn/start') { turn = 'turn-' + process.pid + '-' + id + ++count; answer({ turn: { id: turn } }); tell('turn/started', { turn: { id: turn } }); works(person.scene ?? JSON.parse(params.input[0].text)) }
    if (method === 'turn/steer') answer({ turnId: turn })
    if (method === 'turn/interrupt') { answer({}); child?.kill('SIGKILL'); over('interrupted') }
  }
}
`
