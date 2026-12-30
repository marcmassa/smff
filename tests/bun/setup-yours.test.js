// FEAT-025, phase 18. R3: `--check`, `clean`, `prune` and `--list-orphans`, by the contract setup.md. What a person changed is never
// deleted nor written over, and is told; and no link takes them out of the project.
import { expect, test } from 'bun:test'
import { appendFileSync, cpSync, existsSync, readdirSync, renameSync, rmSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { all, change, CLIS, place, prepare, program, project, put, read, render } from './setup.js'

prepare()
const record = (root) => JSON.parse(read(root, '.harness/generated.json'))
async function rendered(root, ...clis) {
  for (const cli of clis) expect([cli, (await render(root, cli)).code]).toEqual([cli, 0])
  return root
}
const ROLE = '.agents/subagents/implementer'
/** The implementer is in no list of the manifest any more, and its files are as SMFF installed them. */
const orphan = (root) => change(root, (m) => { for (const part of ['subagents', '_template_subagents_examples']) m[part] = m[part].filter((one) => one.name !== 'implementer') })

test('r3 a check says what a render would change, and writes nothing', async () => {
  const root = await rendered(project(), ...CLIS), before = all(root)
  expect(await render(root, '--check')).toMatchObject({ code: 0, out: expect.not.stringContaining('DRIFT') })
  for (const cli of CLIS) expect([cli, (await render(root, cli, '--check')).code]).toEqual([cli, 0])
  expect(all(root)).toEqual(before)

  appendFileSync(join(root, '.claude/agents/painter.md'), 'my edit\n')
  appendFileSync(join(root, 'opencode.json'), ' ')
  rmSync(join(root, 'GEMINI.md'))
  // Its hooks are the project's once they are changed: that is no drift. And no render makes the runner again.
  appendFileSync(join(root, '.agents/hooks.json'), ' ')
  rmSync(join(root, 'hooks/run-hooks.sh'))
  change(root, (m) => { m.commands = m.commands.filter((one) => one.name !== 'gone') })
  const changed = all(root), said = await render(root, '--check')
  expect(said.code).toBe(1)
  for (const one of ['DRIFT: ' + join(root, '.claude/agents/painter.md'), 'MISSING: ' + join(root, 'GEMINI.md'), join(root, '.claude/commands/gone.md') + ' (no longer in']) expect(said.out).toContain(one)
  expect(said.out).not.toContain('.agents/hooks.json')
  // The check of today does not look at it, so this one says it and does not fail for it.
  expect(said.out).not.toContain('opencode.json')
  expect(said.err).toContain('WARN: DRIFT: ' + join(root, 'opencode.json'))
  expect((await render(root, 'opencode', '--check')).code).toBe(1)
  expect(said.err).toContain("hooks.json is the project's own file")
  expect(said.err).toContain('hooks/run-hooks.sh is missing')
  expect((await render(root, '--check', 'antigravity')).code).toBe(0)
  expect((await render(root, '--check', 'antigravity', 'no-such')).code).toBe(1)
  expect(all(root)).toEqual(changed)
}, 60_000)

test('s8 a check of all looks only at the CLIs that are here', async () => {
  const root = await rendered(project(), 'opencode')
  put(root, '.claude/settings.json', '{"mine": 1}')
  appendFileSync(join(root, 'opencode.json'), ' ')
  expect(await render(root, '--check')).toMatchObject({ code: 0, err: expect.stringContaining('WARN: DRIFT') })
  expect((await render(root, '--check', 'opencode')).code).toBe(1)
  expect((await render(root, '--check', 'claude-code')).code).toBe(1)
})

test('s4 clean takes away the other CLIs, and what was changed stays and is told', async () => {
  const root = await rendered(project(), ...CLIS)
  put(root, '.claude/commands/mine.md', 'mine')
  appendFileSync(join(root, '.claude/agents/painter.md'), 'my edit\n')
  const edited = read(root, '.claude/agents/painter.md'), before = all(root)
  // Without names nor `target_clis` it would delete all.
  change(root, (m) => { delete m.target_clis })
  expect(await render(root, 'clean')).toMatchObject({ code: 1, err: expect.stringContaining('no target_clis') })
  expect((await render(root, 'clean', '--al')).code).toBe(1)
  expect(Object.keys(all(root))).toEqual(Object.keys(before))

  change(root, (m) => { m.target_clis = ['opencode'] })
  const said = await render(root, 'clean')
  expect(said.code).toBe(0)
  for (const one of ['removed: .gemini\n', 'removed: GEMINI.md\n', 'kept: .claude/agents/painter.md (changed since it was generated)', 'kept: .claude/commands/mine.md (not generated)']) expect(said.out).toContain(one)
  expect(read(root, '.claude/agents/painter.md')).toBe(edited)
  expect(said.out).not.toContain('kept: .agents')
  expect(readdirSync(join(root, '.claude'), { recursive: true }).sort()).toEqual(['agents', 'agents/painter.md', 'commands', 'commands/mine.md'])
  for (const gone of ['.gemini', '.cursor', '.codex', '.agents/hooks.json']) expect([gone, existsSync(join(root, gone))]).toEqual([gone, false])
  expect(existsSync(join(root, 'opencode.json'))).toBe(true)
  expect(record(root).clis['claude-code']).toEqual({})
  expect(Object.keys(record(root).kept)).toEqual(['.claude/agents/painter.md'])

  // It is of the team now: the next clean leaves it, and a render does not write over it.
  expect((await render(root, 'clean', '--all')).code).toBe(0)
  expect((await render(root, 'claude-code')).code).toBe(1)
  expect(read(root, '.claude/agents/painter.md')).toBe(edited)
}, 60_000)

test('s3 without a record, clean moves aside a generated file that has an edit', async () => {
  const root = await rendered(project({ old: true }), 'claude-code')
  appendFileSync(join(root, '.claude/agents/painter.md'), 'my edit\n')
  rmSync(join(root, '.harness/generated.json'))
  // Nor a manifest that no render takes stops it.
  change(root, (m) => { delete m.subagents.at(-1).name })
  const said = await render(root, 'clean', '--all')
  expect([said.code, said.err]).toEqual([0, expect.stringContaining('a render is not possible')])
  expect(read(root, '.harness/cleaned/.claude/agents/painter.md')).toEndWith('my edit\n')
})

test('s4 s7 no link is followed, to delete or to look', async () => {
  const root = await rendered(project({ old: true }), 'claude-code', 'cursor'), outside = join(place, 'theirs')
  renameSync(join(root, '.claude'), outside)
  symlinkSync(outside, join(root, '.claude'))
  // A file of the record that is now a link to the same bytes.
  const rule = '.cursor/rules/harness-sdd.mdc'
  renameSync(join(root, rule), join(outside, 'rule'))
  symlinkSync(join(outside, 'rule'), join(root, rule))
  orphan(root)
  cpSync(join(root, ROLE), join(outside, 'role'), { recursive: true })
  rmSync(join(root, ROLE), { recursive: true })
  symlinkSync(join(outside, 'role'), join(root, ROLE))
  const before = all(outside), check = await render(root, '--check')
  expect([check.code, check.out]).toEqual([1, expect.stringContaining('.claude (a link)')])
  const clean = await render(root, 'clean', '--all')
  expect([clean.code, clean.out]).toEqual([0, expect.stringContaining('kept: .claude (a link)')])
  expect(clean.out).toContain(`kept: ${rule} (a link)`)
  expect(await render(root, 'prune')).toMatchObject({ code: 0, out: expect.stringContaining(`Left there, because they are not SMFF's or somebody changed them: ${ROLE}`) })
  expect(all(outside)).toEqual(before)
  for (const link of ['.claude', rule, ROLE]) expect([link, existsSync(join(root, link))]).toEqual([link, true])
})

test('s6 prune deletes only what the inventory has as it is', async () => {
  const root = project(), edited = project(), bare = project()
  expect(await render(root, '--list-orphans')).toMatchObject({ code: 0, out: '' })
  for (const one of [root, edited, bare]) orphan(one)
  expect(await render(root, '--list-orphans')).toMatchObject({ code: 0, out: 'implementer\n' })
  expect((await render(root, 'prune')).code).toBe(0)
  expect(existsSync(join(root, ROLE))).toBe(false)
  expect(existsSync(join(root, '.agents/subagents/reviewer'))).toBe(true)

  appendFileSync(join(edited, ROLE, 'SUBAGENT.md'), 'my edit\n')
  expect(await render(edited, 'prune')).toMatchObject({ code: 0, out: expect.stringContaining(`${ROLE}/SUBAGENT.md`) })
  expect(read(edited, `${ROLE}/SUBAGENT.md`)).toEndWith('my edit\n')

  rmSync(join(bare, '.harness/installed.json'))
  const before = all(join(bare, ROLE))
  expect((await render(bare, 'prune')).code).toBe(0)
  expect(all(join(bare, ROLE))).toEqual(before)
})
