// R7 of FEAT-027: the short title of a sub-agent stays beside the activity log, and nothing else of what the hook of the tool `Agent` tells.
// The names of its fields are those of the documentation of Claude Code and of real sessions; what they hold is made here.
import { beforeAll, expect } from 'bun:test'
import { chmodSync, mkdirSync, readFileSync, readdirSync, statSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { beside, MANIFEST, ready } from './gates.js'
import { digest, INVENTORY, person } from './program.js'
import { ROOT } from './git.js'

let program
beforeAll(() => { program = ready() }, 280_000)

const FOLDER = '.git/smff', TITLES = `${FOLDER}/titles.jsonl`, LOG = `${FOLDER}/activity.jsonl`
const SECRET = 'a-secret-of-the-person', short = (id) => digest(id).slice(0, 12)
/** What the hook gives for a sub-agent in the background, and at the end of one in the foreground. */
const behind = (description = 'Read the maps', agentId = 'agent-1') => ({
  session_id: 'session-1', transcript_path: `/${SECRET}`, cwd: `/${SECRET}`, permission_mode: 'default', hook_event_name: 'PostToolUse', tool_name: 'Agent', tool_use_id: SECRET,
  tool_input: { description, prompt: SECRET, subagent_type: SECRET, model: SECRET },
  tool_response: { isAsync: true, status: 'async_launched', agentId, description, prompt: SECRET, outputFile: `/${SECRET}`, resolvedModel: SECRET },
})
const ahead = (...given) => ({ ...behind(...given), tool_response: { status: 'completed', agentId: given[1], prompt: SECRET, content: [{ type: 'text', text: SECRET }], totalTokens: 7 } })

async function session(settings = {}) {
  const at = person()
  await at.insight(digest('any'))
  at.write(MANIFEST, { version: 1, ...settings })
  return Object.assign(at, {
    /** It ends well and without a word. */
    async hook(event, more = {}) {
      const { out, err } = await at.run([program, 'on-agent', '--root', '.', '--hook-input', '--agent', 'claude-code'], { input: JSON.stringify(event), ...more })
      expect([out, err]).toEqual(['', ''])
    },
    titles: () => (at.has(TITLES) ? at.read(TITLES).trim().split('\n').map((line) => JSON.parse(line)) : []),
  })
}

beside('r7 only the title is kept, with the identifiers of the log, for the owner alone', async () => {
  await using at = await session()
  await at.hook({ hook_event_name: 'SubagentStart', session_id: 'session-1', agent_id: 'agent-1', agent_type: 'reviewer' })
  const log = at.read(LOG)
  await at.hook(behind())
  await at.hook({ ...ahead('Look at it', 'agent-2'), tool_name: 'Task' })
  const told = at.titles()
  expect(told).toEqual([['agent-1', 'Read the maps'], ['agent-2', 'Look at it']].map(([id, title]) => ({ at: expect.stringMatching(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/), session: short('session-1'), id: short(id), title })))
  const { session: one, id } = JSON.parse(log)
  expect([told[0].session, told[0].id]).toEqual([one, id])
  expect(at.read(LOG)).toBe(log)
  for (const name of readdirSync(at.path(FOLDER))) expect(at.read(`${FOLDER}/${name}`)).not.toContain(SECRET)
  expect([statSync(at.path(TITLES)).mode & 0o777, statSync(at.path(FOLDER)).mode & 0o777]).toEqual([0o600, 0o700])
})

beside('r7 a long title with line breaks and escapes is one line of 120 characters', async () => {
  await using at = await session()
  await at.hook(behind(`One\r\n\u001b[31mtwo\u2028\u202ethree ${'ñ'.repeat(300)}`))
  const [{ title }] = at.titles()
  expect(at.read(TITLES).split('\n')).toHaveLength(2)
  expect(title).toMatch(/^One \[31mtwo three ñ+$/)
  expect([...title].length).toBeLessThanOrEqual(120)
})

beside('r7 what is no title of a sub-agent is not kept', async () => {
  await using at = await session()
  for (const other of [{ tool_name: 'Bash' }, { tool_response: SECRET }, { tool_response: {} }, { tool_input: { prompt: SECRET } }, { tool_input: { description: ' \n' } }, { session_id: '' }]) await at.hook({ ...behind(), ...other })
  expect(at.has(FOLDER)).toBe(false)
})

beside('r7 switched off, with the log off, or without the module there is none', async () => {
  for (const activity of [{ titles: false }, { enabled: false }, { enabled: false, titles: true }, false]) {
    await using at = await session({ activity })
    await at.hook(behind())
    expect([activity, at.has(TITLES)]).toEqual([activity, false])
  }
  await using at = await session()
  await at.run(['rm', '.agents/schemas/activity.json'])
  await at.hook(behind())
  at.write('.agents/schemas/activity.json')
  at.write(MANIFEST, '{"activity": {"titles": ')
  await at.hook(behind())
  expect(at.has(TITLES)).toBe(false)
})

beside('r7 several sessions at once lose no title', async () => {
  await using at = await session()
  await Promise.all(Array.from({ length: 12 }, (_, one) => at.hook(behind(`Title ${one}`, `agent-${one}`))))
  expect(at.titles().map((one) => one.title).sort()).toEqual(Array.from({ length: 12 }, (_, one) => `Title ${one}`).sort())
})

beside('r7 what cannot be written says nothing, and a link is not followed', async () => {
  await using at = await session()
  mkdirSync(at.path(FOLDER), { mode: 0o700 })
  at.write('elsewhere', 'mine\n')
  symlinkSync(at.path('elsewhere'), at.path(TITLES))
  await at.hook(behind())
  expect(at.read('elsewhere')).toBe('mine\n')
  await at.run(['rm', TITLES])
  chmodSync(at.path(FOLDER), 0o500)
  await at.hook(behind())
  chmodSync(at.path(FOLDER), 0o700)
  expect(at.has(TITLES)).toBe(false)
})

beside('r7 telemetry never receives a title', async () => {
  const heard = []
  using server = Bun.serve({ port: 0, hostname: '127.0.0.1', async fetch(request) { heard.push(await request.text()); return new Response('{}') } })
  await using at = await session({ telemetry: { posthog: { host: `http://127.0.0.1:${server.port}` } } })
  const on = { POSTHOG_API_KEY: 'key', HARNESS_TELEMETRY: 'on', HARNESS_TELEMETRY_SYNC: '1' }
  await at.hook(behind(), on)
  expect([at.titles().length, heard]).toEqual([1, []])
  await at.run(['rm', INVENTORY]) // `emit` asks more of an installation than this one has
  await at.run([program, 'emit', '--root', '.', 'review recorded', '--feature-id', 'FEAT-001'], on) // it was listening
  expect(heard).toHaveLength(1)
  expect(heard[0]).not.toContain('Read the maps')
})

beside('r7 the adapter asks for the tool of the sub-agents alone', async () => {
  const hooks = JSON.parse(readFileSync(join(ROOT, '.agents/adapters/claude-code/agent-hooks.json.tmpl'), 'utf8'))
  expect(hooks.PostToolUse).toEqual([{ matcher: 'Agent|Task', hooks: hooks.SubagentStart[0].hooks }])
})
