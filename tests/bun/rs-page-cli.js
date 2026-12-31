import { expect } from 'bun:test'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'
import { visit } from './rs-page.js'
import { open, person, program, until } from './rs-panel.js'

export async function crossProject(session, agent, built) {
  const who = person('other-root')
  mkdirSync(dirname(who.kept), { recursive: true })
  writeFileSync(who.kept, JSON.stringify({ version: 1, projects: [who.shop, who.api] }))
  const panel = await open(who), page = await visit(`${panel.address}/#${panel.key}`)
  await page.shows('2 projects')
  const cli = 'codex'
  const days = Array(14).fill(1)
  const agents = [session(who.shop, { cli }), agent(who.api, 'a', { ...built, cli })]
  const data = { projects: [{ root: who.shop, agents, days }, { root: who.api, agents: [], days }] }
  const reading = { copies: [], sessions: [{ cli, session: 's', cpu: 7, memory: 1048576, processes: 2 }], age: 1, total: 0, done: true }
  await page.see(`window.real = window.fetch; window.fetch = (url, opts) => url.startsWith('/agents') ? Promise.resolve(Response.json(${JSON.stringify(data)}))
    : url.startsWith('/room?') && decodeURIComponent(url).includes(${JSON.stringify(who.shop)}) ? Promise.resolve(Response.json(${JSON.stringify(reading)})) : real(url, opts)`)
  await page.press('#bar nav a[href$="/agents"]')
  await page.shows('The reader', '.duty')
  await page.press('[data-do=agents-choose][data-root$="/api"]')
  await page.press('.duty .aim')
  await page.shows('Phase 2 of F-1', '.aside')
  const details = await page.text('.aside')
  for (const value of ['implementer', 'api', 'shop', 'Codex', 'Started', 'Length', 'State', 'F-1', 'map', '2 of 4 done', 'The third']) expect(details).toContain(value)
  await page.press('.aside [data-do=room-open]')
  await page.shows('CPU 7% · 1 MiB memory', '.aside')
  await page.shows('2 processes', '.room .use')
  expect(page.faults).toEqual([])
}

export async function separateSessions() {
  const who = person('mixed-clis')
  const { HARNESS_AGENT, ...env } = who.env
  const insight = { purpose: 'x', paths: ['feature_list.json'], settings: [], commands: [], listeners: ['activity'] }
  writeFileSync(`${who.shop}/.agents/schemas/modules.json`, JSON.stringify({ format_version: 1, gates: 1, modules: { insight } }))
  for (const cli of ['claude-code', 'codex', 'third-cli']) {
    for (const hook_event_name of ['SessionStart', 'UserPromptSubmit', 'SubagentStart', 'PostToolUse']) {
      const input = JSON.stringify({ hook_event_name, session_id: 'same', agent_id: 'child', agent_type: cli + '-worker',
        tool_name: 'Agent', tool_input: { description: 'Task from ' + cli, prompt: 'private' }, tool_response: { agentId: 'child' } })
      const ran = Bun.spawnSync([program, 'on-agent', '--root', who.shop, '--agent', cli, '--hook-input'], { cwd: who.shop, env, stdin: Buffer.from(input) })
      expect(ran.exitCode).toBe(0)
    }
  }
  const panel = await open(who), page = await visit(`${panel.address}/#${panel.key}`)
  await page.shows('shop', '#view .project')
  await page.press('#bar nav a[href$="/agents"]')
  await until(() => page.see('document.querySelector(".cell .duty") !== null'))
  const cells = await page.see(`[...document.querySelectorAll('.cell')].map(cell =>
    [cell.querySelector('.host').innerText, [...cell.querySelectorAll('.duty .aim')].map(a => a.getAttribute('aria-label'))])`)
  expect(cells).toHaveLength(3)
  for (const [label, cli] of [['Claude Code', 'claude-code'], ['Codex', 'codex'], ['Third CLI', 'third-cli']]) {
    const [host, cards] = cells.find(([host]) => host.includes(label))
    expect(host).toContain('1 works')
    expect(cards).toEqual([expect.stringContaining(cli + '-worker')])
    expect(cards[0]).toContain('Task from ' + cli)
  }
  const sessionId = await page.see("document.querySelector('.cell').dataset.key.split('\\n')[1]")
  const sessions = ['claude-code', 'codex'].map((cli, i) => ({ cli, session: sessionId, cpu: 8 + i, memory: 1048576 * (i + 1), processes: i + 1 }))
  const copies = sessions.map(({ cli }) => ({ path: '/copies/' + cli, branch: cli, size: 12, builds: 0, joined: true, stays: 'session', keeps: 'session',
    changes: [], ignored: [], only: [], sessions: [cli + '/' + sessionId] }))
  const data = { copies, sessions, age: 1, total: 24, done: true }
  await page.see(`window.real = window.fetch; window.fetch = (url, opts) => url.startsWith('/room?') ? Promise.resolve(Response.json(${JSON.stringify(data)})) : real(url, opts)`)
  const codex = `.cell[data-key$="\\a codex"] .duty .aim`
  await page.press(codex)
  await page.shows('Task from codex', '.aside')
  await page.press('.aside [data-do=room-open]')
  await page.shows('CPU 9% · 2 MiB memory', '.aside')
  expect(await page.text('.aside')).toContain('/copies/codex')
  expect(await page.text('.aside')).not.toContain('/copies/claude-code')
  expect(await page.see('document.querySelectorAll(".room .use").length')).toBe(3)
  const row = cli => `.room .use[data-key="${cli}/${sessionId}"]`
  await page.shows('CPU 8% · 1 MiB memory', row('claude-code'))
  await page.shows('2 processes', row('codex'))
  await page.shows('Unknown process', row('third-cli'))
  expect(await page.text(row('third-cli'))).not.toContain('/copies/')
  expect(page.faults).toEqual([])
}
