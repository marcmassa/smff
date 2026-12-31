// FEAT-025, T52: the functions of the panel are those of contracts/panel.functions.md, one by one. Each has words that only it says:
// they are in both languages, and the code of the page asks for them. What the contract lets go is in no text.
import { expect, test } from 'bun:test'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { ROOT } from './git.js'

const SAYS = {
  1: 'live.on live.stopped refused.title late', 2: 'theme.dark theme.light', 3: 'view.projects view.line view.agents view.modules view.measures view.orders view.create',
  4: 'tray act.changes', 5: 'choose', 6: 'say.projects say.waiting', 7: 'waiting.title waiting.approval waiting.blocked waiting.verification waiting.deduced waiting.moved',
  8: 'commit.last uncommitted working column.framework days.commits', 9: 'problem.absent late.first', 10: 'detail.features detail.verification.took detail.uncommitted detail.folder detail.skipped',
  11: 'act.name.remove', 12: 'add.look add.is.worktree add.is.none look.why.closed add.run.old', 13: 'add.search add.home add.end add.copies add.all add.first', 14: 'add.trust add.trust.some',
  15: 'add.left.places add.copy', 16: 'act.new act.gone act.different act.generated act.name.plan', 17: 'act.behind act.several act.owed', 18: 'act.name.take act.name.keep',
  19: 'act.undo act.repair', 20: 'act.partial note.command', 21: 'act.whole act.changed', 22: 'act.leave act.output act.now.same act.now.half act.now.unknown', 23: 'act.lost',
  24: 'decide.reached decide.wide decide.hidden', 25: 'decide.questions decide.take decide.all decide.name act.name.approve', 26: 'act.name.start act.how.hook', 27: 'decide.changed decide.moved',
  29: 'tip.none tip.running tip.queued tip.left', 30: 'tip.several act.name.verify-again tip.log', 31: 'tip.pass',
  32: 'tray.title tray.unread read.index', 33: 'read.answered reply.waits reply.go', 34: 'read.requirements read.design read.tasks', 35: 'line.say line.unplaced', 36: 'play.play play.pause now',
  37: 'source.log source.git source.deduced feed more', '37b': 'line.status', 38: 'busy session.order duty.phase duty.tasks born', 39: 'days table duty.over duty.more', 40: 'fact.who fact.length', 41: 'unseen unseen.missing',
  42: 'modules.core modules.projects modules.whole fact.project', 43: 'modules.commands modules.settings modules.needed modules.lacking', 44: 'act.put act.take act.also act.without', '44b': 'modules.update modules.stuck', 45: 'modules.table',
  46: 'moment.feature moment.phase moment.review moment.merge moment.fix', 47: 'm.lead m.approval m.rounds m.verification m.merges hours m.unstable m.faults m.requirements m.escaped m.rhythm m.agents', 48: 'record.since without see.table',
  49: 'write.order write.order-new write.minutes write.feature', 50: 'may.read may.write lacks.cli write.moved', 51: 'sure.text', 52: 'orders.list orders.running', 53: 'order.answer order.output order.files order.before',
  54: 'act.name.order-stop act.name.order-more', 55: 'order.spec.read order.mend order.moved', 56: 'create.name create.words create.warn.icloud create.cut', 57: 'create.step.folder create.step.brief create.step.agree create.step.rest create.step.finish',
  58: 'create.begins', 59: 'create.read create.raw create.change create.signed create.old', 60: 'create.faults create.strange create.again create.half', 61: 'create.clis act.name.create-finish', 62: 'create.own create.commit', 63: 'create.stays',
}
// Those of FEAT-027, which that contract does not have: the map, a piece from near, the tasks of an agent, and the title of what it was given.
const NEW = { map: 'map.how map.open map.declared map.why.broken map.none', piece: 'map.users map.used map.inside detail.commit map.working', tasks: 'duty.list duty.now duty.todo duty.lost duty.open', title: 'duty.unknown', chain: 'chain.next chain.sum.0 chain.for.person source.null map.changes agents.only', session: 'duty.work goal' }
const GONE = /^(decide\.(team|roles|people)|also\.team|lost\.team)/

const files = ['panel', 'measures', 'orders', 'create', 'room'].flatMap((folder) => readdirSync(join(ROOT, '.agents', folder)).filter((name) => name.endsWith('.js')).map((name) => [name, readFileSync(join(ROOT, '.agents', folder, name), 'utf8')]))
const texts = files.filter(([name]) => name.startsWith('text')).map(([, text]) => text).join('\n'), code = files.filter(([name]) => !/^text-/.test(name)).map(([, text]) => text).join('\n')
const words = new Set([...texts.matchAll(/^ {2}'([\w.-]+)': \['[^\n]+', '[^\n]+'\]/gm)].map((found) => found[1]))
const starts = [...code.matchAll(/`([\w.-]+)\$\{/g)].map((found) => found[1])
const asked = (word) => code.includes(`'${word}'`) || starts.some((start) => start.includes('.') && word.startsWith(start))

test('t52 the functions of the panel are those of the contract, but the card of team', () => {
  const contract = readFileSync(join(ROOT, 'specs/FEAT-025-all-rust/contracts/panel.functions.md'), 'utf8')
  const all = [...contract.matchAll(/^(\d+b?)\. (.*)/gm)], goes = all.filter(([, , said]) => said.startsWith('`G`')).map(([, number]) => number)
  expect(goes).toEqual(['28'])
  expect(Object.keys(SAYS).sort()).toEqual(all.map(([, number]) => number).filter((number) => !['28', '64'].includes(number)).sort())
  for (const [number, said] of Object.entries({ ...SAYS, ...NEW })) expect([number, said.split(' ').filter((word) => !words.has(word) || !asked(word))]).toEqual([number, []])
  // The last one is of the terminal.
  const terminal = readFileSync(join(ROOT, 'rs/panel/src/arguments.rs'), 'utf8')
  for (const option of ['--port', '--look', '--find', '--add', '--remove', '--json']) expect(terminal).toContain(`"${option}"`)
})

test('t52 nothing of the card of team is left, and a project with a policy is told why', () => {
  expect([...words].filter((word) => GONE.test(word))).toEqual([])
  expect(code).not.toMatch(/why === 'team'|decide\.team/)
  expect(words.has('act.why.retired') && words.has('unready.team')).toBe(true)
})

test('R8 room, the talks and the panel stay within their sizes (FEAT-031, FEAT-029 R13, FEAT-028 R8, FEAT-027 R10)', () => {
  const size = (folder) => readdirSync(folder).reduce((sum, name) => sum + readFileSync(join(folder, name)).length, 0)
  expect(size(join(ROOT, '.agents/room'))).toBeLessThanOrEqual(25_000)
  expect(size(join(ROOT, '.agents/talk'))).toBeLessThanOrEqual(70_000)
  expect(size(join(ROOT, '.agents/panel'))).toBeLessThanOrEqual(416_789)
})
