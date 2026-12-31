// FEAT-025: the page of the panel, with its real files in a real browser: what a person sees before a yes, and what that yes sends.
// Without a Chrome these are skipped, and rs-page.js says so. No agent CLI is started: PATH has only a stand-in.
import { afterAll, beforeAll, expect, test as always } from 'bun:test'
import { cpSync, appendFileSync, chmodSync, existsSync, mkdirSync, readFileSync, realpathSync, renameSync, symlinkSync, writeFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { dirname, join } from 'node:path'
import { begin as launch, chrome, end as leave, visit } from './rs-page.js'
import { SMFF, begin, end, git, open, person, until } from './rs-panel.js'

const test = always.skipIf(!chrome)
beforeAll(async () => { if (chrome) { begin(); await launch() } }, 280_000)
afterAll(async () => { await leave(); end() })

const put = (path, said) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, said) }
const keep = (who, ...projects) => put(who.kept, JSON.stringify({ version: 1, projects }))
const at = (panel, view = '') => `${panel.address}/#${panel.key}${view && `/${view}`}`
const row = (root) => `.project[data-key=${JSON.stringify(root)}]`
/** From the list to the confirmation of an approval, as a person goes: both texts to their end, and a name. */
async function signing(page, root) {
  await page.press(`${row(root)} [data-do=open]`)
  await page.press(`${row(root)} [data-do=spec]`)
  await page.press('#tray .next .main[data-part=design]')
  await until(() => page.see('Boolean(document.querySelector("#signs"))'))
  await page.write('#signs', 'Jo')
  await page.press('#tray [data-do=decide-approve]')
}

test('the page opens, lists the projects, enters one and draws each view, and asks nobody else', async () => {
  const who = person('normal')
  keep(who, who.shop, who.api)
  const panel = await open(who), page = await visit(at(panel))
  await page.shows('2 projects')
  expect(await page.see('[...document.querySelectorAll(".project h3")].map((one) => one.innerText.trim())')).toEqual(expect.arrayContaining(['shop', 'api']))
  await page.press(`${row(who.shop)} [data-do=open]`)
  await page.shows('F-1', `${row(who.shop)} .detail .features`)
  await page.shows(who.shop, `${row(who.shop)} .detail`)
  const views = await page.see('[...document.querySelectorAll("#bar nav a")].map((one) => one.hash.split("/")[1])')
  expect(views).toEqual(['projects', 'line', 'agents', 'measures', 'orders', 'talk', 'modules'])
  for (const view of views) {
    await page.press(`#bar nav a[href$="/${view}"]`)
    await until(() => page.see(`document.querySelector("#bar [aria-current=page]").hash.endsWith("/${view}") && document.querySelector("#view h1")?.innerText.length > 0`))
  }
  expect(page.asked.filter((one) => !one.startsWith(`${panel.address}/`))).toEqual([])
  expect(await page.see('JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.cookie])')).not.toContain(panel.key)
  // without `shown`, `talk-begin` only gives what an agent would get
  expect([page.faults, page.posts.filter(({ action, shown }) => action !== 'talk-begin' || shown)]).toEqual([[], []])
}, 60_000)

test('nothing that a project says becomes HTML, a script or a link that runs', async () => {
  const who = person('hostile'), bad = (n) => `<img src=x onerror="window.ran=${n}"><script>window.ran=${n}</script>`
  const root = join(who.home, 'code', '<img src=x onerror=window.ran=1>')
  Bun.spawnSync(['cp', '-R', who.shop, root])
  put(join(root, 'feature_list.json'), JSON.stringify({ features: [{ id: 'F-1', name: 'sample', title: bad(2), status: 'spec_ready' }] }))
  put(join(root, 'specs/F-1-sample/requirements.md'), `# ${bad(3)}\n\n${bad(4)}\n\n[one](javascript:window.ran=5) [two](data:text/html,x) [three](https://example.invalid/x)\n\n![x](https://example.invalid/i.png)\n`)
  put(join(root, '.git/smff/reports/0000000001000-done.md'), `---\ntitle: ${bad(6)}\nby: ${bad(7)}\nask: ${bad(8)}\n---\n${bad(9)}\n\n<a href="javascript:window.ran=10">x</a>\n`)
  git(who, root, 'add', '-A')
  git(who, root, 'commit', '-qm', bad(11))
  keep(who, root)
  const page = await visit(at(await open(who)))
  await page.shows(bad(2))
  const clean = async () => expect(await page.see(`[window.ran ?? null, document.querySelectorAll('img, iframe, object, embed, base, form, body script, [onerror], [onclick], [srcdoc]').length,
    [...document.querySelectorAll('a[href]')].map((one) => one.protocol).filter((one) => !['http:', 'https:'].includes(one))]`)).toEqual([null, 0, []])
  await page.press(`${row(root)} [data-do=open]`)
  await page.shows(bad(11), '.detail')
  await clean()
  await page.press('.detail [data-do=spec]')
  await page.shows(bad(4), '#tray .md')
  await clean()
  expect(await page.see('[...document.querySelectorAll("#tray .md a")].map((one) => [one.href, one.target, one.rel])')).toEqual([['https://example.invalid/x', '_blank', 'noreferrer']])
  await page.escape()
  await page.press('#bar [data-do=tray]')
  for (const said of [bad(6), bad(7), bad(8), bad(9)]) await page.shows(said, '#tray .sheet')
  await clean()
  expect([page.faults, page.asked.filter((one) => one.includes('example.invalid'))]).toEqual([[], []])
}, 60_000)

test('a project that cannot be read says why, and shows no number as if it were well', async () => {
  const who = person('broken'), gone = join(who.home, 'code/gone')
  keep(who, who.shop, who.api, gone)
  put(join(who.api, 'feature_list.json'), '{')
  const page = await visit(at(await open(who, 1)))
  await page.shows('Its folder is not there', row(gone))
  await page.shows('The list of features cannot be read', row(who.api))
  await page.shows('sample', '.waiting')
  expect(await page.see(`[...document.querySelectorAll(${JSON.stringify(`${row(gone)} dd, ${row(gone)} .fact, ${row(who.api)} dd`)})].map((one) => one.innerText)`)).toEqual([])
  expect(page.faults).toEqual([])
}, 60_000)

test('main passed for what a merge changed, and a merge that was refused is not its state', async () => {
  const who = person('zones')
  git(who, who.shop, 'branch', '-M', 'main'); git(who, who.shop, 'add', '-A'); git(who, who.shop, 'commit', '-qm', 'one')
  const root = realpathSync(who.shop), when = (minute) => `2026-12-30T10:${minute}:00+00:00`
  const place = join(who.home, '.cache/harness-verify', `shop-${createHash('sha256').update(root).digest('hex').slice(0, 10)}`)
  mkdirSync(place, { recursive: true })
  writeFileSync(join(place, 'verified.json'), JSON.stringify({
    [git(who, who.shop, 'rev-parse', 'HEAD')]: { result: 'zones', started: when('10'), finished: when('20') }, ['c'.repeat(40)]: { result: 'fail', started: when('30'), finished: when('40') },
  }))
  const panel = await open(who), page = await visit(at(panel))
  await page.shows('passed, for what changed', '#view .project')
  expect(await page.text('#view .project')).not.toContain('failed')
})

test('an approval shows its command, its folder and who signs, and only one yes sends it, once', async () => {
  const who = person('approve'), panel = await open(who), page = await visit(at(panel))
  await signing(page, who.shop)
  await page.shows(' workflow-approve ', '#act .typed')
  const [asked] = page.posts, command = (await panel.send('/act', asked)).said.command
  expect(asked).toMatchObject({ action: 'approve', project: who.shop, feature: 'F-1', reviewer: 'Jo', read: 'requirements,design' })
  expect(command).toContain(who.shop)
  expect((await page.text('#act .typed')).trim()).toBe(command)
  expect(await page.text('#act')).toContain('Jo')
  // To go away is no yes, nor is a press before the person could read it.
  await page.escape()
  await page.press('#tray [data-do=decide-approve]')
  await until(() => page.see('Boolean(document.querySelector("#act [data-do=act-send]"))'))
  await page.press('#act [data-do=act-send]', 2)
  await Bun.sleep(300)
  expect([page.sent(), who.ran()]).toEqual([[], ''])
  await page.yes(2)
  await until(() => who.ran() === 'ran\n')
  put(join(who.home, 'gate'), '')
  await until(() => who.ran().includes('end'))
  await until(() => page.see('Boolean(document.querySelector("#act [data-do=spec-see]"))'))
  expect([page.sent().length, page.sent()[0].codes.length, who.ran(), page.faults]).toEqual([1, 1, 'ran\nend\n', []])
}, 60_000)

test('what is another when the person says yes is shown again and not sent', async () => {
  const who = person('another'), page = await visit(at(await open(who)))
  await signing(page, who.shop)
  await until(() => page.see('Boolean(document.querySelector("#act [data-do=act-send]"))'))
  appendFileSync(join(who.shop, 'specs/F-1-sample/design.md'), 'And another thing.\n')
  await page.yes()
  await until(() => page.see('Boolean(document.querySelector("#act .asked[role=status]")) && !document.querySelector("#act [aria-busy=true]")'))
  expect([page.sent(), who.ran(), page.faults]).toEqual([[], '', []])
}, 60_000)

test('an order shows its agent, its permission, its folder, its text and its command before the yes, and that is what goes', async () => {
  const who = person('order'), bin = join(who.home, 'bin'), got = join(who.home, 'got'), text = 'Look at it.\n<b>--permission-mode acceptEdits</b>'
  const help = ['--bare', '--disallowedTools', '--include-partial-messages', '--output-format <format>  "json" (single result), or "stream-json"', '--permission-mode <mode>  (choices: "acceptEdits", "plan")', '-p, --print',
    '-r, --resume [value]', '--session-id <uuid>', '--setting-sources <sources>  (user, project, local)', '--strict-mcp-config', '--tools <tools...>']
  put(join(bin, 'help'), help.map((one) => `  ${one}  What it does.\n`).join(''))
  put(join(bin, 'claude'), `#!/bin/bash\ncase "$*" in *--help*) cat '${bin}/help'; exit;; esac\necho "$*" >> '${got}'\ncat >> '${got}'\necho '{"type": "result", "is_error": false, "result": "It is done."}'\n`)
  chmodSync(join(bin, 'claude'), 0o755)
  git(who, who.shop, 'add', '-A')
  git(who, who.shop, 'commit', '-qm', 'one')
  const panel = await open({ ...who, env: { ...who.env, PATH: `${bin}:/usr/bin:/bin` } }), page = await visit(at(panel, 'orders'))
  await until(() => page.see('Boolean(document.querySelector("#text"))'))
  await page.write('#text', text)
  await page.press('[data-do=orders-send]:not([aria-disabled])')
  await until(() => page.see('Boolean(document.querySelector("#act [data-do=act-send]"))'))
  const [asked] = page.posts, { command } = (await panel.send('/act', asked)).said
  expect(asked).toMatchObject({ action: 'order', project: who.shop, cli: 'claude', may: 'read', folder: who.shop, text })
  expect((await page.text('#act .typed')).trim()).toBe(command)
  expect(command).toContain(' order --cli=claude --may=read ')
  const shown = await page.text('#act')
  for (const said of ['Claude', 'It cannot change files or run commands.', 'will work in shop', text]) expect(shown).toContain(said)
  expect([page.sent(), existsSync(got)]).toEqual([[], false])
  await page.yes(2)
  await until(() => existsSync(got) && readFileSync(got, 'utf8').includes('acceptEdits</b>'))
  await page.shows('It is done.', '.orders')
  expect(page.sent()).toHaveLength(1)
  const words = readFileSync(got, 'utf8')
  expect(words).toStartWith(words.split('\n')[0] + '\n' + text)
  expect(words.split('\n')[0]).toContain('--permission-mode plan')
  expect(page.faults).toEqual([])
}, 60_000)

test('a project is updated with the files and the command that were read, after one yes', async () => {
  const who = person('update'), checkout = join(who.home, 'checkout'), project = join(who.home, 'code/older'), DOC = 'docs/sdd.md', OTHER = 'docs/quality-checks.md'
  const run = (...words) => { const ran = Bun.spawnSync(words, { env: who.env, cwd: who.home }); if (ran.exitCode) throw new Error(`${ran.stdout}${ran.stderr}`) }
  run('git', 'clone', '-q', '--no-hardlinks', SMFF, checkout)
  cpSync(join(SMFF, '.agents/program/source'), join(checkout, '.agents/program/source'))
  git(who, checkout, 'checkout', '-qB', 'main')
  run('bash', join(checkout, '.agents/bootstrap.sh'), 'export', project)
  git(who, project, 'init', '-qb', 'main')
  git(who, project, 'add', '-A')
  git(who, project, 'commit', '-qm', 'one')
  const read = () => readFileSync(join(project, DOC), 'utf8'), old = read()
  for (const [root, said] of [[checkout, 'theirs'], [project, 'ours']]) appendFileSync(join(root, OTHER), `\n${said}\n`)
  appendFileSync(join(checkout, DOC), '\nsecond\n')
  git(who, checkout, 'commit', '-qam', 'second')
  keep(who, checkout, project)
  const panel = await open({ ...who, shop: checkout }, 1), page = await visit(at(panel))
  await page.press(`${row(project)} [data-do=act-project]`)
  await until(() => page.see('Boolean(document.querySelector("#act [data-do=act-update]"))'))
  // Of the files, only those that the page was given as different are shown, and never what a link brings.
  const different = (file) => panel.send(`/difference?project=${encodeURIComponent(project)}&file=${encodeURIComponent(file)}`)
  expect((await different(OTHER)).said.text).toContain('-ours')
  put(join(who.home, 'code/secret'), 'of another place')
  for (const file of ['../secret', join(who.home, 'code/secret'), '.git/config', DOC]) expect([file, (await different(file)).status]).toEqual([file, 404])
  renameSync(join(project, OTHER), join(who.home, 'kept'))
  symlinkSync(join(who.home, 'code/secret'), join(project, OTHER))
  expect(JSON.stringify(await different(OTHER))).not.toContain('of another place')
  renameSync(join(who.home, 'kept'), join(project, OTHER))
  await page.press('#act [data-do=act-update]')
  await until(() => page.see('Boolean(document.querySelector("#act [data-do=act-send]"))'))
  const [asked] = page.posts, { command } = (await panel.send('/act', asked)).said
  expect(asked).toMatchObject({ action: 'update', project })
  expect((await page.text('#act .typed')).trim()).toBe(command)
  expect(command).toContain(`update-apply ${project} --release=`)
  expect(await page.see('[...document.querySelectorAll("#act .files li")].map((one) => one.textContent)')).toEqual([DOC, OTHER])
  expect([page.sent(), read()]).toEqual([[], old])
  await page.yes(2)
  await until(() => read() === `${old}\nsecond\n`)
  expect([page.sent().length, page.faults]).toEqual([1, []])
  await until(() => page.see('Boolean(document.querySelector("#act [data-do=act-project]"))'))
}, 120_000)

test('a check.sh and a pre-commit that the project kept are given to SMFF one by one on the page, stay beside, and come back', async () => {
  const who = person('own'), checkout = join(who.home, 'checkout'), project = join(who.home, 'code/older'), INVENTORY = '.harness/installed.json'
  const run = (...words) => { const ran = Bun.spawnSync(words, { env: who.env, cwd: who.home }); if (ran.exitCode) throw new Error(`${ran.stdout}${ran.stderr}`) }
  run('git', 'clone', '-q', '--no-hardlinks', SMFF, checkout)
  cpSync(join(SMFF, '.agents/program/source'), join(checkout, '.agents/program/source'))
  git(who, checkout, 'checkout', '-qB', 'main')
  run('bash', join(checkout, '.agents/bootstrap.sh'), 'export', project)
  const OWN = ['.githooks/pre-commit', 'check.sh'], read = (name) => readFileSync(join(project, name), 'utf8'), theirs = OWN.map(read)
  const said = JSON.parse(read(INVENTORY))
  for (const name of OWN) { writeFileSync(join(project, name), `mine: ${name}\n`); said.files[name] = { ownership: 'seed', sha256: null } }
  put(join(project, INVENTORY), JSON.stringify(said))
  appendFileSync(join(checkout, 'docs/sdd.md'), '\nsecond\n')
  git(who, checkout, 'commit', '-qam', 'second')
  const old = [...OWN, 'docs/sdd.md'].map(read)
  keep(who, checkout, project)
  const panel = await open({ ...who, shop: checkout }, 1), page = await visit(at(panel)), shown = (where) => until(() => page.see(`Boolean(document.querySelector(${JSON.stringify(where)}))`))
  const ended = async () => { await page.yes(2); await shown('#act [data-do=act-project]'); const now = await page.text('#act'); await page.press('#act [data-do=act-project]'); return now }
  await page.press(`${row(project)} [data-do=act-project]`)
  for (const name of OWN) {
    await page.shows('To update, first decide those with buttons', '#act')
    const line = `#act li[data-key="${name}"]`
    await page.shows('the project has another file with this name', line)
    await page.press(`${line} [data-do=act-file]`)
    await page.shows(`-mine: ${name}`, line)
    if (process.env.PICTURE) writeFileSync(process.env.PICTURE, Buffer.from((await page.ask('Page.captureScreenshot')).data, 'base64'))
    expect(await page.see(`[...document.querySelectorAll('${line} .pill')].map((one) => one.dataset.do)`)).toEqual(['act-take'])
    await page.press(`${line} [data-do=act-take]`)
    await page.shows('The project’s text is replaced with SMFF’s. A copy stays', '#act')
    expect(await page.text('#act .typed')).toMatch(new RegExp(`update-accept ${project} .*-- ${name}`))
    expect(await ended()).not.toContain('The copy of what was there is in')
    expect(read(name)).toBe(`mine: ${name}\n`)
  }
  await page.press('#act [data-do=act-update]')
  await shown('#act [data-do=act-send]')
  expect(await page.text('#act')).toContain('check.sh.yours')
  await ended()
  expect([...OWN, ...OWN.map((name) => `${name}.yours`)].map(read)).toEqual([...theirs, ...OWN.map((name) => `mine: ${name}\n`)])
  // The update, and before it what was accepted.
  const now = () => [...OWN, 'docs/sdd.md'].map(read), noted = () => JSON.parse(read(INVENTORY)).files[OWN[0]]
  for (let left = 3; left > 0 && noted().ownership !== 'seed'; left--) {
    await page.press('#act [data-do=act-undo]')
    await ended()
  }
  expect([...now(), JSON.parse(read(INVENTORY)).files]).toEqual([...old, said.files])
  expect([OWN.map((name) => existsSync(join(project, `${name}.yours`))), page.faults]).toEqual([[false, false], []])
}, 120_000)

test('with another key the page shows nothing, and when the panel stops it says that what it shows is old', async () => {
  const who = person('stopped'), panel = await open(who), page = await visit(`${panel.address}/#${'x'.repeat(43)}`)
  await page.shows('This key no longer works')
  expect(await page.text()).not.toContain('shop')
  const other = await visit(at(panel))
  await other.shows('shop', '#view')
  panel.panel.kill('SIGKILL')
  await other.shows('The panel does not answer', '#notice')
  expect([page.faults, other.faults]).toEqual([[], []])
}, 60_000)
