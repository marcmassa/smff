// FEAT-029, phase 4: the gate of a talk, with an invented Claude Code.
import { expect, test } from 'bun:test'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { at, bash, begin, person, ran, read, shop, talk, until, write } from './talk-invented.js'

begin()

test('R4, R5: a rule of the person that allows, their hooks turned off and their sandbox let nothing pass', async () => {
  const all = ['Bash', 'Edit', 'Write', 'Read', 'WebFetch']
  person({ disableAllHooks: true, permissions: { allow: all }, sandbox: { enabled: true, autoAllowBashIfSandboxed: true } })
  const one = await talk('write', [bash('touch made'), write('.agents/x'), write('src/x'), { tool: 'WebFetch', input: { url: 'https://example.invalid' } }, { tool: 'Read', input: { file_path: '/etc/hosts' } }])
  const first = await one.asked()
  expect(first).toMatchObject({ tool: 'Bash', command: 'touch made', folder: shop, talk: false, danger: [] })
  expect(existsSync(join(shop, 'made'))).toBe(false)
  one.answer(first, false, { text: 'use another name' })
  const second = await one.asked(first.digest)
  expect(second).toMatchObject({ tool: 'Write', file: join(shop, '.agents/x'), change: { gone: '', new: 'new' } })
  one.answer(second, false)
  const third = await one.asked(second.digest)
  expect([third.tool, read(join(shop, 'src/x'))]).toEqual(['WebFetch', 'new']) // what its permission covers was not asked
  one.answer(third, false)
  const last = await one.asked(third.digest)
  expect(last.tool).toBe('Read')
  one.answer(last, true)
  await one.is('ended')
  expect(ran().map((line) => line.no)).toEqual(['The person said no: use another name', 'The person said no: without a reason', undefined, 'The person said no: without a reason', undefined])
  expect(existsSync(join(shop, 'made'))).toBe(false)
  const { args, given, env } = JSON.parse(read(join(at, 'given')))
  expect(args.join(' ')).toContain('--permission-prompt-tool stdio --permission-mode manual --setting-sources user --strict-mcp-config')
  expect(given).toMatchObject({ disableAllHooks: false, hooks: { PreToolUse: [{ matcher: '*', hooks: [{ timeout: 10, onFailure: 'block' }] }] } })
  expect(env.CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR).toBe('1')
  expect(await one.end()).toBe(0)
}, 60_000)

test('R4: an answer of another question, one used twice and one that is not a yes do nothing; what is allowed runs once', async () => {
  const one = await talk('write', [bash('echo a >> made'), bash('echo a >> made')])
  const first = await one.asked()
  one.answer({ digest: '0'.repeat(64) }, true)
  one.answer(first, 'yes')
  one.answer(first, true, { talk: true })
  expect(await until(() => one.lines('note').length === 3)).toBe(true)
  expect(ran()).toEqual([])
  one.answer(first, true); one.answer(first, true)
  const second = await one.asked(first.digest)
  expect(await until(() => one.lines('note').length === 4)).toBe(true)
  expect([second.command, read(join(shop, 'made'))]).toEqual([first.command, 'a\n'])
  one.tell({ do: 'stop' })
  await one.is('ended')
  expect(one.record().question).toBe(null)
  one.answer(second, true)
  await until(() => one.lines('note').at(-1).text.includes('over'))
  expect([read(join(shop, 'made')), one.lines('answer').map((line) => line.yes)]).toEqual(['a\n', [true, false]])
  await one.end()
}, 60_000)

test('R4: nobody answers in time, and it is refused; the talk goes on', async () => {
  const one = await talk('write', [bash('touch made')], 1500)
  await one.asked()
  await one.is('ended')
  expect(ran()).toMatchObject([{ no: 'Nobody answered in time, so it is refused' }])
  await one.end()
}, 60_000)

test('R5: with `checks` those of the beginning run; one that changed is asked with its difference', async () => {
  const one = await talk('checks', [bash('bash run.sh'), write('run.sh', 'echo other\n'), bash('bash run.sh')])
  const asked = await one.asked()
  expect(asked.changed).toEqual([{ what: join(shop, 'run.sh'), before: 'echo checked\n', after: 'echo other\n' }])
  expect(ran().map((line) => line.text)).toEqual(['checked\n', 'well'])
  one.answer(asked, false)
  await one.is('ended')
  one.use(write('.agents/agentic.json', '{"quality_checks": []}'), bash('bash run.sh; ls'))
  const list = await one.asked(asked.digest)
  expect(list).toMatchObject({ tool: 'Write', change: { new: '{"quality_checks": []}' } })
  one.answer(list, true)
  const joined = await one.asked(list.digest)
  expect(joined).toMatchObject({ command: 'bash run.sh; ls', changed: [] })
  one.answer(joined, false)
  await one.is('ended')
  await one.end()
}, 60_000)

test('R4, R6: what takes the mark away, a proof and what cannot be seen are asked and marked', async () => {
  const one = await talk('checks', [bash('env -u SMFF_ORDER ./.agents/bootstrap.sh workflow-approve F-1'), write('progress/proofs/F-1.json'), bash('ls \u202e\u200b')])
  let before
  for (const like of [{ danger: ['smff_order', 'env -u', 'approve', 'workflow'], talk: false }, { file: join(shop, 'progress/proofs/F-1.json') }, { command: 'ls <U+202E><U+200B>', hidden: 2, talk: false }]) {
    const asked = await one.asked(before)
    expect(asked).toMatchObject(like)
    before = asked.digest
    one.answer(asked, false)
  }
  await one.is('ended')
  expect(existsSync(join(shop, 'progress'))).toBe(false)
  await one.end()
}, 60_000)

test('R4: a known command can be allowed for the rest of the talk, and a question with options gets its answer', async () => {
  const questions = [{ question: 'Red or blue?', options: [{ label: 'Red' }, { label: 'Blue' }], multiSelect: false }]
  const one = await talk('write', [bash('ls .agents'), bash('ls .agents'), bash('ls .agents | wc'), { tool: 'AskUserQuestion', input: { questions } }])
  const first = await one.asked()
  expect(first.talk).toBe(true)
  one.answer(first, true, { talk: true })
  const joined = await one.asked(first.digest)
  expect(joined).toMatchObject({ command: 'ls .agents | wc', talk: false })
  one.answer(joined, false)
  const asks = await one.asked(joined.digest)
  expect(asks.input.questions).toEqual(questions)
  one.answer(asks, true, { answers: { 'Red or blue?': 'Blue' } })
  await one.is('ended')
  expect(ran().map((line) => line.no ?? line.text)).toEqual(['agentic.json\n', 'agentic.json\n', 'The person said no: without a reason', '{"Red or blue?":"Blue"}'])
  await one.end()
}, 60_000)

test('R4: the hook refuses without its follower, in another folder, with another mode and with what is no question', async () => {
  const one = await talk('write', [bash('touch made', { cwd: '/' }), bash('touch made', { mode: 'acceptEdits' }), write('x', 'x', { mode: 'bypassPermissions' }), { tool: 'mcp__x__y', input: {} }])
  await one.is('ended')
  expect(ran().every((line) => line.no)).toBe(true)
  expect([ran().length, one.lines('question').length]).toEqual([4, 0]) // the hook alone
  const { command, args } = JSON.parse(read(join(at, 'given'))).given.hooks.PreToolUse[0].hooks[0]
  const hook = (input, words = args) => { const ran = Bun.spawnSync([command, ...words], { stdin: Buffer.from(input), cwd: shop }); return [ran.exitCode, `${ran.stdout}`] }
  const good = JSON.stringify({ tool_name: 'Write', cwd: shop, tool_input: write('y').input })
  expect(hook(good)[1]).toContain('"allow"')
  for (const bad of ['', '{', '[]', '{}']) expect(hook(bad)[0]).toBe(2)
  expect(hook(good, args.slice(0, 3))[0]).toBe(2)
  await one.end()
  expect(hook(good)).toEqual([2, ''])
}, 60_000)

test('R4: with what the person has, a command that ran without its question ends the talk, and what its permission covers does not', async () => {
  person({ lets: true })
  const one = await talk('write', [write('src/x'), bash('touch made')])
  expect(await one.child.exited).toBe(0)
  expect(one.record().why).toBe('wrong')
  expect(one.lines('note').at(-1).text).toContain('Bash ran, and it was not asked here')
  expect(read(join(shop, 'src/x'))).toBe('new')
}, 60_000)

test('R4, R5: one that reads gets no tool that changes, and none is asked', async () => {
  const one = await talk('read', [bash('touch made'), write('x'), { tool: 'Read', input: { file_path: join(shop, 'run.sh') } }, { tool: 'Read', input: { file_path: '/etc/hosts' } }])
  await one.is('ended')
  expect(ran().map((line) => Boolean(line.no))).toEqual([true, true, false, true])
  const { args } = JSON.parse(read(join(at, 'given')))
  expect(args[args.indexOf('--tools') + 1]).toBe('Read,Grep,Glob,AskUserQuestion')
  await one.end()
}, 60_000)
