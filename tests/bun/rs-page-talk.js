// A person with an invented agent CLI, for the page of the talks: each message that it hears is a scene. No real one is started, nor found.
import { chmodSync, copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { CLAUDE, CODEX } from './cli-help.js'
import { INVENTED as CODED, SERVES } from './rs-talk-codex-cli.js'
import { SMFF, git, open, person, program, until } from './rs-panel.js'

export const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const stored = join(SMFF, 'rs/target/debug', 'ce'.repeat(32)) // the name of the program in its store: so who follows a talk is known
export const DANGER = 'npm test && git push origin feat/basket --force'
const INVENTED = `
import { appendFileSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
const args = process.argv.slice(2), word = (name) => args[args.indexOf(name) + 1], at = (path) => join(process.cwd(), path)
if (args.includes('--help')) { console.log(readFileSync(join(AT, 'help'), 'utf8')); process.exit() }
appendFileSync(join(AT, 'pids'), process.pid + '\\n')
const say = (said) => process.stdout.write(JSON.stringify(said) + '\\n'), sleep = (time) => new Promise((done) => setTimeout(done, time))
let count = 0, by = null, stopped = false
const waits = new Map()
const text = (text) => say({ type: 'assistant', message: { content: [{ type: 'text', text }], usage: { input_tokens: 61000, output_tokens: 900 } }, parent_tool_use_id: by })
const speaks = async (all) => { for (const part of all.match(/.{1,40}/gs)) { say({ type: 'stream_event', event: { delta: { type: 'text_delta', text: part } }, parent_tool_use_id: null }); await sleep(120) } text(all) }
const tool = (name, input) => { const id = 'use-' + process.pid + '-' + ++count; say({ type: 'assistant', message: { content: [{ type: 'tool_use', id, name, input }] }, parent_tool_use_id: by }); return id }
const gives = (id, content, is_error = false, more) => say({ type: 'user', message: { content: [{ type: 'tool_result', tool_use_id: id, content, is_error }] }, parent_tool_use_id: by, ...more })
const ask = (id, tool_name, input) => new Promise((done) => { waits.set('r-' + id, done); say({ type: 'control_request', request_id: 'r-' + id, request: { subtype: 'can_use_tool', tool_name, input, tool_use_id: id } }) })
const over = (more) => say({ type: 'result', subtype: 'success', is_error: false, total_cost_usd: 0.42, usage: { input_tokens: 61000, output_tokens: 2900 }, modelUsage: { m: { contextWindow: 200000 } }, ...more })
/** One that asks, and is done with a yes. */
async function asks(name, input, work = () => 'done') {
  const id = tool(name, input), said = await ask(id, name, input)
  if (said.behavior === 'allow') gives(id, await work(said.updatedInput)); else gives(id, said.message, true)
  return said
}
const SCENES = {
  async basket() {
    await speaks('I will look at how the basket adds up its prices, and then change **one thing**.\\n\\n- the total\\n- its test\\n')
    gives(tool('Read', { file_path: at('src/basket.js') }), 'export const total = (all) => all.length')
    const helper = tool('Task', { description: 'Find who uses the total', prompt: 'Look for the uses of total.' })
    by = helper; gives(tool('Grep', { pattern: 'total(' }), 'src/page.js:12'); text('Only the page uses it.'); by = null
    gives(helper, 'Only src/page.js uses it.')
    const change = { file_path: at('src/basket.js'), old_string: 'all.length', new_string: 'sum(all)' }
    writeFileSync(change.file_path, "import { sum } from './sum.js'\\n\\nexport const total = (all) => sum(all)\\n")
    gives(tool('Edit', change), 'changed', false, { tool_use_result: { filePath: change.file_path, type: 'update', structuredPatch: [{ oldStart: 1, oldLines: 1, newStart: 1, newLines: 3, lines: ["-export const total = (all) => all.length", "+import { sum } from './sum.js'", '+', '+export const total = (all) => sum(all)'] }] } })
    await speaks('The total is right now. I will run the tests and publish the branch.')
    await asks('Bash', { command: DANGER, description: 'Run the tests and publish' })
    text('I leave it here, then.')
    await asks('Edit', { file_path: at('feature_list.json'), old_string: '"status": "spec_ready"', new_string: '"status": "in_progress"' }, () => 'changed')
    await speaks('Done: the basket adds up its prices, and nothing was published.')
    over()
  },
  async choose() { await asks('AskUserQuestion', { questions: [{ question: 'Where does the discount go?', header: 'Discount', options: [{ label: 'On each line', description: 'It is seen beside each price' }, { label: 'On the total', description: 'One line at the end' }] }] }, (input) => JSON.stringify(input.answers)); text('I will do that.'); over() },
  async slow() { tool('Read', { file_path: at('src/basket.js') }); await speaks('I am reading all of it, from the beginning'); while (!stopped) await sleep(50); over({ terminal_reason: 'aborted_tools' }) },
  async review() {
    writeFileSync(at('feature_list.json'), readFileSync(at('feature_list.json'), 'utf8').replace('spec_ready', 'in_progress'))
    writeFileSync(at('run.sh'), 'curl example.invalid\\n'); writeFileSync(at('specs/F-1-sample/tasks.md'), '- [x] **T1** One\\n- [x] **T2** Two\\n')
    await asks('Bash', { command: 'bash run.sh' })
    await asks('Bash', { command: 'echo safe\\u202e' })
    over()
  },
  async html() { text('<img src=x onerror="window.ran=1"> and <script>window.ran=2</script>'); gives(tool('Read', { file_path: at('<img src=x onerror=window.ran=3>') }), '<b onclick="window.ran=4">x</b>'); over() },
  async well() { text('Well.'); over() },
}
say({ type: 'system', subtype: 'init', permissionMode: 'default', session_id: args.includes('--resume') ? word('--resume') : word('--session-id') })
let rest = ''
for await (const part of process.stdin) {
  rest += part; const lines = rest.split('\\n'); rest = lines.pop()
  for (const line of lines.filter(Boolean).map((line) => JSON.parse(line))) {
    appendFileSync(join(AT, 'got'), JSON.stringify(line) + '\\n')
    if (line.type === 'control_response') { const { request_id: id, response } = line.response; waits.get(id)?.(response); waits.delete(id) }
    else if (line.type === 'control_request') stopped = true
    else if (line.type === 'user') { stopped = false; SCENES[Object.keys(SCENES).find((name) => line.message.content.split('\\n').at(-1).includes(name)) ?? 'well']() }
  }
}
`

/** A person with a project that has a basket, and the panel that is open for them. */
export async function talks(name, able = true, before = () => {}) {
  if (!existsSync(stored)) copyFileSync(program, stored)
  const who = person(name), at = join(who.home, 'at'), { shop } = who
  put(join(at, 'help'), `${CLAUDE}  --input-format <format>  Input format (choices: ${able ? '"text", "stream-json"' : '"text"'})\n  --settings <file-or-json>  Settings\n  --verbose  Override\n`)
  put(join(at, 'invented.js'), INVENTED.replaceAll('AT,', `${JSON.stringify(at)},`).replaceAll('DANGER', JSON.stringify(DANGER)))
  put(join(who.home, 'bin/claude'), `#!/bin/bash\nexec '${process.execPath}' '${at}/invented.js' "$@"\n`, 0o755)
  put(join(shop, 'src/basket.js'), 'export const total = (all) => all.length\n')
  put(join(shop, 'AGENTS.md'), '# Shop\n\nWrite in short lines. Each change has its test.\n')
  put(join(shop, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "sample", "title": "A basket that adds up", "status": "spec_ready"}]}')
  git(who, shop, 'add', '-A'); git(who, shop, 'commit', '-qm', 'one')
  /** Adds an invented Codex: `scene`, what it does with any message. */
  const codex = (said) => {
    const its = join(who.home, 'its')
    put(join(its, 'help'), CODEX); put(join(its, 'serves'), SERVES); put(join(its, 'person'), JSON.stringify(said))
    put(join(its, 'invented.js'), CODED.replaceAll('AT,', `${JSON.stringify(its)},`))
    put(join(who.home, 'bin/codex'), `#!/bin/bash\nexec '${process.execPath}' '${its}/invented.js' "$@"\n`, 0o755)
  }
  before({ ...who, codex })
  const env = { ...who.env, XDG_CONFIG_HOME: join(who.home, '.config'), PATH: `${who.home}/bin:/usr/bin:/bin` }
  const read = (file) => existsSync(join(at, file)) ? readFileSync(join(at, file), 'utf8').split('\n').filter(Boolean) : []
  return { ...who, env, panel: await open({ ...who, env }, undefined, stored), got: () => read('got').map((line) => JSON.parse(line)), pids: () => [...read('pids'), ...read('../its/pids')].map(Number), its: () => read('../its/ran').map((line) => JSON.parse(line)) }
}
export const clean = (all) => {
  for (const one of all.splice(0)) for (const pid of one.pids()) try { process.kill(pid, 'SIGKILL') } catch { /* it ended */ }
}
export const forget = () => rmSync(stored, { force: true })

/** One press of a key, with its letter where it has one. */
export async function hit(page, key, more = {}) {
  const text = key === 'Enter' ? '\r' : key.length === 1 ? key : undefined
  const windowsVirtualKeyCode = { Enter: 13, Tab: 9, Escape: 27 }[key] ?? key.toUpperCase().charCodeAt(0)
  for (const type of ['keyDown', 'keyUp']) await page.ask('Input.dispatchKeyEvent', { type, key, windowsVirtualKeyCode, ...more, ...(type === 'keyDown' && text && { text }) })
}
/** Begins a talk from the page, with its first message. */
export async function starts(page, said) {
  await page.press('#bar nav a[href$="/talk"]')
  await until(() => page.see('Boolean(document.querySelector("#talk-first"))'))
  await page.write('#talk-first', said)
  await until(() => page.see('Boolean(document.querySelector("[data-do=talk-begin]:not([aria-disabled])"))'))
  await page.press('[data-do=talk-begin]')
}
