// FEAT-025, R12, phase 34: where the program of an order is, and what it is given for its permission.
// No agent CLI is started: PATH has only a stand-in, which changes a file unless its words forbid it.
import { afterAll, beforeAll, beforeEach, expect, test } from 'bun:test'
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, renameSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { built } from './built.js'
import { CLAUDE, CODEX } from './cli-help.js'
import { run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-orders-clis-')))
const SESSION = '0199a213-81c0-7800-8aa1-bbab2a035a53'
const HELP = { claude: CLAUDE, codex: CODEX }
const STAND_IN = `#!/bin/sh
name=\${0##*/}
case "$*" in *--help*) echo "$name" >> RAN/helps; pwd > RAN/where; cat RAN/$name.help; exit 0;; esac
echo "$name" >> RAN/calls
may=yes before=
for word in "$@"; do
  case "$before $word" in "--permission-mode plan"|"--sandbox read-only") may=no;; --dangerously*) may=yes; break;; esac
  [ "$before" = -o ] && printf 'It is done.' > "$word"
  before=$word
done
[ $may = yes ] && echo changed > kept.txt
if [ $name = claude ]; then echo '{"type": "result", "is_error": false, "result": "It is done.", "session_id": "${SESSION}"}'
else echo '{"type": "thread.started", "thread_id": "${SESSION}"}'; echo '{"type": "turn.completed"}'; fi
`
let probe, at, shop, bin, ran, count = 0
const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const git = async (...words) => { const said = await run(shop, 'git', '-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=', ...words); if (said.code) throw new Error(said.err) }
const kept = () => readFileSync(join(shop, 'kept.txt'), 'utf8')

async function ask(words, asked, env) {
  const ran = Bun.spawn(words, { stdin: new Blob([JSON.stringify({ do: 'cli', root: shop, common: join(shop, '.git'), session: SESSION, ...asked })]), stdout: 'pipe', stderr: 'pipe', cwd: shop, env: { ...env, PATH: env?.PATH ?? `${bin}:/usr/bin:/bin` } })
  const [said, errors] = await Promise.all([ran.stdout.text(), ran.stderr.text()])
  if (!said) throw new Error(errors)
  return JSON.parse(said)
}
const rust = (asked, env) => ask([probe], asked, env)
beforeAll(async () => {
  probe = built('examples/orders_probe', ['-p', 'orders', '--features', 'probe', '--example', 'orders_probe'])
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))
beforeEach(async () => {
  at = join(place, `${++count}`); shop = join(at, 'shop'); bin = join(at, 'bin'); ran = join(at, 'ran')
  for (const folder of [shop, bin, ran]) mkdirSync(folder, { recursive: true })
  for (const name of ['claude', 'codex']) { put(join(bin, name), STAND_IN.replaceAll('RAN', ran), 0o755); put(join(ran, `${name}.help`), HELP[name]) }
  put(join(shop, 'kept.txt'), 'as it was\n')
  await git('init', '-q'); await git('add', '-A'); await git('commit', '-qm', 'one')
})

test('r12 one that may only read does not write, also when it continues one that wrote', async () => {
  for (const cli of ['claude', 'codex']) {
    for (const more of [{}, { again: true }, { new: true }]) {
      expect(await rust({ cli, may: 'read', run: true, ...more })).toMatchObject({ answer: 'It is done.', session: SESSION })
      expect([cli, more, kept()]).toEqual([cli, more, 'as it was\n'])
    }
    await rust({ cli, may: 'write', run: true })
    expect(kept()).toBe('changed\n') // so the stand-in obeys its words, and nothing else kept the file
    put(join(shop, 'kept.txt'), 'as it was\n')
  }
}, 30_000)

test('r12 a permission that a CLI cannot give is a refusal, never a wider one', async () => {
  const lost = { claude: ['"plan"', '"acceptEdits"', '"json"', '(user', '--print', '--session-id', '--resume', '--output-format', '--permission-mode', '--tools', '--strict-mcp-config', '--setting-sources', '--disallowedTools'], codex: ['read-only', 'workspace-write', '--json', '--output-last-message', '--sandbox', '--ignore-rules', '--config', '  resume '] }
  const only = { '"plan"': 'read', '"acceptEdits"': 'write', '--tools': 'read', 'read-only': 'read', 'workspace-write': 'write' }
  for (const cli of ['claude', 'codex']) for (const one of lost[cli]) {
    put(join(ran, `${cli}.help`), HELP[cli].replaceAll(one, 'other'))
    for (const [may, fresh] of [['read', false], ['write', false], ['write', true]]) {
      const said = await rust({ cli, may, new: fresh })
      const needed = ['--setting-sources', '(user'].includes(one) ? may === 'read' || fresh : (only[one] ?? may) === may
      expect([one, may, fresh, said.error?.includes(one.replace(/[ "(]/g, '')) ?? false]).toEqual([one, may, fresh, needed])
    }
  }
  // Named only in the text of another one, also at the beginning of a line; and no help at all.
  const without = HELP.claude.replace('\n  --setting-sources ', '\n  --other ')
  for (const text of ['--setting-sources user is for the settings', '--setting-sources <sources> says user', '--setting-sources\n      user, or another']) {
    put(join(ran, 'claude.help'), without.replace('      Comma or space-separated', `      Comma or\n      ${text}\n      or space-separated`))
    expect((await rust({ cli: 'claude', may: 'read' })).error).toEndWith('does not have --setting-sources user')
  }
  for (const body of [`cat ${ran}/codex.help; exit 1`, 'exit 0', 'kill -9 $$']) {
    put(join(bin, 'codex'), `#!/bin/sh\n${body}\n`, 0o755)
    expect((await rust({ cli: 'codex', may: 'write' })).error).toContain('--sandbox workspace-write')
  }
  expect(existsSync(join(ran, 'calls'))).toBe(false)
}, 60_000)

test('r12 the words and the environment are those of the contract for each CLI and permission', async () => {
  const session = Object.fromEntries('ROOT_DIR HARNESS_AGENT GIT_DIR GIT_PREFIX CLAUDECODE CLAUDE_PID CLAUDE_CODE_SESSION_ID CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_EXECPATH CODEX_CI CODEX_MANAGED_X SMFF_ORDER'.split(' ').map((name) => [name, 'x']))
  const stay = { CLAUDE_CONFIG_DIR: 'a', CLAUDE_CODE_USE_BEDROCK: '1', CODEX_HOME: 'ñ', GIT_AUTHOR_NAME: 'E', HOME: at }
  // In colour, and with the names of an option in another order.
  put(join(ran, 'claude.help'), HELP.claude.replace('--disallowedTools, --disallowed-tools', '--disallowed-tools, --disallowedTools').replace(/(?<![\w-])(--?\w[\w-]*|<[^>\n]+>)/g, '\x1b[1;36m$1\x1b[0m'))
  const found = {}
  for (const cli of ['claude', 'codex']) for (const may of ['read', 'write']) for (const fresh of [false, true]) for (const again of [false, true]) {
    const said = await rust({ cli, may, new: fresh, again }, { ...session, ...stay })
    expect(Object.keys(said.env).filter((name) => name in session)).toEqual(['SMFF_ORDER'])
    expect(said.env).toMatchObject(stay)
    found[[cli, may, fresh, again]] = said.words.slice(1).join(' ').replace(/ \S+\/last /, ' LAST ')
  }
  expect(found['claude,read,false,false']).toBe(`-p --session-id ${SESSION} --output-format json --permission-mode plan --tools Read,Grep,Glob --strict-mcp-config --setting-sources user --disallowedTools mcp__*`)
  expect(found['claude,write,false,true']).toBe(`-p --resume ${SESSION} --output-format json --permission-mode acceptEdits --strict-mcp-config --disallowedTools mcp__*`)
  expect(found['claude,write,true,false']).toBe(`-p --session-id ${SESSION} --output-format json --permission-mode acceptEdits --strict-mcp-config --setting-sources user --disallowedTools mcp__*`)
  expect(found['codex,read,false,false']).toBe('exec --json -o LAST --sandbox read-only --ignore-rules -c approval_policy="never" -')
  expect(found['codex,write,true,true']).toBe(`exec --json -o LAST --sandbox workspace-write --ignore-rules -c approval_policy="never" resume ${SESSION} -`)
}, 60_000)

test('r12 no program comes from the project or a copy of it, also by a link', async () => {
  await git('worktree', 'add', '-q', join(at, 'side'))
  const hostile = `#!/bin/sh\ntouch ${ran}/hostile\n`
  for (const folder of [join(shop, 'tools'), join(at, 'side')]) for (const name of ['claude', 'git', 'ps']) put(join(folder, name), hostile, 0o755)
  symlinkSync(join(shop, 'tools'), join(at, 'link'))
  const usual = `${bin}:/usr/bin:/bin`, asked = { cli: 'claude', may: 'read' }
  for (const root of [shop, join(at, 'side')]) for (const first of ['', '.', 'tools', shop, join(shop, 'tools'), join(at, 'side'), join(at, 'link')]) {
    const said = await rust({ ...asked, root }, { PATH: `${first}:${usual}` })
    expect([said.env.PATH, said.words[0], said.again]).toEqual([usual, join(bin, 'claude'), true])
  }
  expect((await rust(asked)).again).toBe(false)
  expect(readFileSync(join(ran, 'where'), 'utf8')).toBe('/\n')

  // The only one there is of the project; then a link leads to it; then one only passes by the project.
  renameSync(join(bin, 'codex'), join(shop, 'tools/codex'))
  const codex = { cli: 'codex', may: 'read' }
  expect((await rust(codex)).error).toContain('codex is not installed')
  expect((await rust(codex, { PATH: `${join(shop, 'tools')}:${usual}` })).error).toContain(`codex is installed at ${shop}/tools/codex, inside the project`)
  symlinkSync(join(shop, 'tools/codex'), join(bin, 'codex'))
  for (const root of [shop, join(at, 'side')]) expect((await rust({ ...codex, root })).error).toContain(`codex is installed at ${bin}/codex, inside the project`)
  renameSync(join(shop, 'tools/codex'), join(at, 'real'))
  symlinkSync(join(at, 'real'), join(shop, 'tools/codex'))
  expect((await rust(codex)).error).toContain('inside the project')
  symlinkSync(join(at, 'side/git'), join(bin, 'git'))
  expect((await rust(asked)).error).toContain(`git is installed at ${bin}/git, inside the project`)
  expect(existsSync(join(ran, 'hostile'))).toBe(false)
}, 60_000)

test('r12 a CLI that changed after it was checked does not start, and one that is stopped leaves nothing', async () => {
  expect((await rust({ cli: 'claude', may: 'write', run: true, change: true })).error).toContain('changed after it was checked')
  expect([existsSync(join(ran, 'calls')), kept()]).toEqual([false, 'as it was\n'])
  put(join(bin, 'claude'), `#!/bin/sh\nsleep 60 &\necho $$ $! > ${ran}/pids.new; mv ${ran}/pids.new ${ran}/pids; wait\n`, 0o755)
  expect((await rust({ cli: 'claude', may: 'read', stop: join(ran, 'pids') })).error).toBe('it was stopped before it began')
  const [first, second] = readFileSync(join(ran, 'pids'), 'utf8').trim().split(' ')
  const alive = async () => (await run('/', 'ps', '-o', 'stat=', '-p', `${first},${second}`)).out.split('\n').filter((one) => one && !one.startsWith('Z'))
  for (let left = 100; left && (await alive()).length; left--) await Bun.sleep(20)
  expect(await alive()).toEqual([])
}, 30_000)
