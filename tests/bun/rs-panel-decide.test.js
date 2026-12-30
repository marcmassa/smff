// FEAT-025, phase 43: what a person decides in the panel, in a project of before and in one whose commands are in the program.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { SMFF, begin, end, git, open, person, program } from './rs-panel.js'

beforeAll(begin, 280_000)
afterAll(end)

const put = (file, value, isText) => { mkdirSync(join(file, '..'), { recursive: true }); writeFileSync(file, isText ? value : JSON.stringify(value)) }
const read = (file) => JSON.parse(readFileSync(file, 'utf8'))
/** The project of `person` with commands that work. */
function real(name, isNew) {
  const who = person(name), { shop } = who
  // One of before has the file of its states, and nothing in its catalogue about the program.
  if (isNew) rmSync(join(shop, '.agents/lib'), { recursive: true })
  writeFileSync(join(shop, '.agents/schemas/modules.json'), `{"format_version": 1, ${isNew ? '"gates": 1, ' : ''}"modules": {}}`)
  writeFileSync(join(shop, '.agents/bootstrap.sh'), `echo "$1" >> "$HOME/ran"; name="$1"; shift; exec "${program}" "$name" --root "${shop}" "$@"\n`)
  put(join(shop, '.agents/program/source'), Bun.spawnSync(['bash', 'rs/source.sh'], { cwd: SMFF }).stdout.toString(), true)
  put(join(shop, 'rs/smff/Cargo.toml'), '', true) // as a checkout, which has no record of what was installed
  const list = join(shop, 'feature_list.json')
  writeFileSync(list, '{"features": [{"id": "F-1", "name": "sample", "status": "spec_ready", "sdd": true}, {"id": "F-2", "name": "other", "status": "pending"}]}\n')
  writeFileSync(join(shop, 'specs/F-1-sample/requirements.md'), '# R\n## Open questions\n- **Q1** One?\n- **Q2** Two?\n')
  git(who, shop, 'add', '-A')
  git(who, shop, 'commit', '-qm', 'one')
  return { ...who, list, feature: () => read(list).features[0] }
}
const ANSWERS = '{"Q1": true, "Q2": "  in\\n May "}'

for (const [name, isNew] of [['before', false], ['now', true]]) {
  test(`r3 a person approves what was read and begins it, in a project of ${name}`, async () => {
    const who = real(name, isNew), { shop, kept, feature } = who
    const ledger = join(shop, '.git/smff/orders/.approvals')
    put(kept, { version: 1, projects: [shop], other: 'stays' })
    put(ledger, { open: {}, left: {}, person: {} })
    const { act, approve, yes, ended } = await open(who)
    const begins = () => act('start', shop, { feature: 'F-1' })
    expect((await begins()).said).toEqual({ why: 'unapproved' })
    for (const [more, why] of [[{}, 'unanswered'], [{ answers: '{"Q1": true}' }, 'unanswered'], [{ answers: '{"Q1": true, "Q2": " "}' }, 'unanswered'],
      [{ answers: ANSWERS, read: 'requirements' }, 'unread'], [{ answers: ANSWERS, reviewer: 'Jo\u202e' }, 'sign'], [{ answers: ANSWERS, reviewer: ' ' }, 'value'],
      [{ answers: ANSWERS, digest: 'a'.repeat(64) }, 'name'], [{ answers: ANSWERS, feature: 'F-2' }, 'stage']]) {
      expect([more, (await approve(shop, more)).said]).toEqual([more, { why }])
    }
    // The text that was read is another when its turn comes.
    const design = join(shop, 'specs/F-1-sample/design.md'), was = readFileSync(design, 'utf8')
    const late = (await approve(shop, { answers: ANSWERS })).said.code
    writeFileSync(design, 'another\n')
    await yes(late)
    expect(await ended(late)).toMatchObject({ state: 'refused' })
    expect(feature().spec_approval).toBeUndefined()
    writeFileSync(design, was)

    const shown = (await approve(shop, { answers: ANSWERS, reviewer: '  Jo   Li ' })).said
    expect(shown).toMatchObject({ runs: true, open: [], minutes: 2, tasks: expect.stringMatching(/^[0-9a-f]{64}$/) })
    expect(shown.command).toStartWith(`bash ${shop}/.agents/bootstrap.sh workflow-approve --feature-id=F-1 '--reviewer=Jo Li' '--evidence-ref=panel, `)
    await yes(shown.code)
    expect(await ended(shown.code)).toMatchObject({ state: 'pass', recorded: true, feature: 'F-1' })
    expect(feature().spec_approval).toMatchObject({ reviewer: 'Jo Li', task_digest: shown.tasks,
      evidence_ref: expect.stringMatching(/^panel, \d{4}-\d\d-\d\d: requirements and design read to the end; Q1: as proposed; Q2: in May$/) })
    expect(read(ledger).person['F-1']).toHaveLength(1)
    expect(read(kept)).toEqual({ version: 1, projects: [shop], other: 'stays', name: 'Jo Li' })
    expect((await approve(shop, { answers: ANSWERS })).said).toEqual({ why: 'approved' })
    const { code } = (await begins()).said
    await yes(code)
    expect(await ended(code)).toMatchObject({ state: 'pass', recorded: true })
    expect(feature().status).toBe('in_progress')
  }, 120_000)
}

test('r3 no order approves, and what the command says is not what counts', async () => {
  const who = real('liar', true), { shop, feature } = who
  const inside = await open({ ...who, env: { ...who.env, SMFF_ORDER: 'o-1' } })
  const { code } = (await inside.approve(shop, { answers: ANSWERS })).said
  await inside.yes(code)
  expect(await inside.ended(code)).toMatchObject({ state: 'refused', why: 'order' })
  expect(who.ran()).toBe('')
  // A command that ends well and does nothing.
  writeFileSync(join(shop, '.agents/bootstrap.sh'), 'echo approved\n')
  const { approve, yes, ended } = await open(who)
  const said = (await approve(shop, { answers: ANSWERS })).said
  await yes(said.code)
  expect(await ended(said.code)).toMatchObject({ state: 'pass', recorded: false })
  expect(feature().spec_approval).toBeUndefined()
  expect(existsSync(who.kept)).toBe(false)
}, 90_000)

test('r3 the main line is verified at the commit that was shown', async () => {
  const who = real('verify', true), { shop } = who
  writeFileSync(join(shop, '.agents/bootstrap.sh'), 'echo "$@" >> "$HOME/ran"\n')
  writeFileSync(join(shop, '.agents/schemas/modules.json'), '{"format_version": 1, "gates": 1, "modules": {"factory": {"purpose": "To verify", "paths": ["check.sh"], "settings": [], "commands": ["verify"]}}}')
  const { send, act, yes, ended } = await open(who)
  const tip = async () => (await send(`/tip?project=${encodeURIComponent(shop)}`)).said
  const { commit, why } = await tip()
  expect(why).toBeNull()
  expect((await act('verify', shop, { commit: 'b'.repeat(40) })).said).toEqual({ why: 'name' })
  expect((await act('verify-again', shop, { commit })).said).toEqual({ why: 'unverified' })
  const { code } = (await act('verify', shop, { commit })).said
  git(who, shop, 'commit', '-qm', 'two', '--allow-empty')
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'tip' })
  expect(who.ran()).toBe('')
  const now = await tip(), next = (await act('verify', shop, { commit: now.commit })).said
  await yes(next.code)
  expect((await ended(next.code)).state).toBe('pass')
  put(join(now.words.verify, '../verified.json'), { [now.commit]: { result: 'pass' } })
  const again = (await act('verify-again', shop, { commit: now.commit })).said
  await yes(again.code)
  expect((await ended(again.code)).state).toBe('pass')
  expect(who.ran()).toBe(`verify --queue --start ${now.commit}\nverify --fresh ${now.commit}\n`)
  expect(existsSync(now.words['verify-again'])).toBe(true)
}, 90_000)

test('r3 the question of a report is answered once, with the text that was shown, and never by an order', async () => {
  const who = real('answer', false), { shop } = who, folder = join(shop, '.git/smff/reports'), id = '1700000000000-ask'
  const report = join(folder, `${id}.md`), said = join(folder, `${id}.answer.md`), text = 'Yes; $(touch ran)\n\u202eno'
  put(report, '---\ntitle: T\nask: Which one?\nfeature: F-1\n---\nbody\n', true)
  const find = async (panel) => (await panel.send('/data')).said.projects[0].reports.find((one) => one.ask).id
  const inside = await open({ ...who, env: { ...who.env, SMFF_ORDER: 'o-1' } })
  const { code } = (await inside.act('answer', shop, { report: await find(inside), text })).said
  await inside.yes(code)
  expect(await inside.ended(code)).toMatchObject({ state: 'refused', why: 'order' })
  const panel = await open(who), name = await find(panel), ask = async (more) => (await panel.act('answer', shop, { report: name, text, ...more })).said
  expect(await ask({ text: ' \n' })).toEqual({ why: 'value' })
  expect(await ask({ report: '../x' })).toEqual({ why: 'name' })
  const late = (await ask()).code
  writeFileSync(report, readFileSync(report, 'utf8').replace('Which', 'What other'))
  await panel.yes(late)
  expect(await panel.ended(late)).toMatchObject({ state: 'refused', why: 'changed' })
  expect(existsSync(said)).toBe(false)
  const shown = await ask()
  expect(shown).toMatchObject({ runs: false, minutes: 2, hidden: 1 })
  expect(shown.command).toEndWith(`report --answer=${id} --project=${shop}`)
  await panel.yes(shown.code)
  expect(await panel.ended(shown.code)).toMatchObject({ state: 'pass', feature: 'F-1' })
  expect(readFileSync(said, 'utf8')).toContain(text)
  expect(await ask()).toEqual({ why: 'answered' })
}, 90_000)
