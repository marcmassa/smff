// FEAT-025, R3 and R6, phase 38: what is signed is what was seen, nobody signs for the person, and what is set up is what passed.
import { expect, test } from 'bun:test'
import { chmodSync, existsSync, mkdirSync, readdirSync, renameSync, rmSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { ROOT, run } from './git.js'
import { PAGE, RECORD, SIGN, agent, at, create, prepare, program, project, record, smff, step } from './rs-create.js'
import { all, put, read } from './setup.js'

prepare()
const FEATURE = { id: 'F-1', name: 'list', status: 'pending', agent: 'implementer', sdd: true, description: 'A list.', acceptance: ['It is there.'] }
const DOCUMENTS = { 'README.md': '# Shop\n\nA shop.\n', 'DESIGN.md': '# Design\n\nOne page.\n', 'steering/global-conventions.md': '---\nname: global-conventions\ndescription: "How"\n---\n\n# How\n\nShort names.\n', 'feature_list.json': JSON.stringify({ project: 'shop', features: [FEATURE] }) }
const agree = (shop, digest, by = 'Ana  Pi', more) => smff(['create', `--agree=${shop}`, `--digest=${digest}`, `--by=${by}`], { more })
const finish = (shop, more, clis = 'claude-code,codex') => smff(['create', `--finish=${shop}`, `--clis=${clis}`], more)
const refused = (word, code = 2) => ({ code, out: '', err: expect.stringContaining(`create: ${word}: `) })
const write = (shop) => { for (const [name, text] of Object.entries(DOCUMENTS)) put(shop, name, text) }
/** All but the Git folder and what a check keeps for itself. */
const files = (shop) => Object.fromEntries(Object.entries(all(shop)).filter(([name]) => !/^(\.git|\.harness\/check-cache\.json)(\/|$)/.test(name)).map(([name, said]) => [name, said.split(' ').at(-1)]))
const signed = async (shop) => { put(shop, 'PROJECT.md', PAGE); expect((await agree(shop, (await step(shop)).digest)).code).toBe(0); return shop }
/** One that waits only for its setting up. */
const ready = async (name) => { const shop = await signed(await project(name)); write(shop); expect((await step(shop)).step).toBe('finish'); return shop }
/** Does something when the command got to a moment. */
const when = (is, does) => ({ during: async (ran) => { while (ran.exitCode === null && ran.signalCode === null && !is()) await Bun.sleep(1); await does(ran) } })
const began = (shop) => () => 'will' in JSON.parse(read(shop, RECORD))

test('c2 what is signed is what was seen, by its digest, and a later change is told', async () => {
  const shop = await project()
  put(shop, 'PROJECT.md', PAGE)
  const { digest } = await step(shop), other = PAGE.replace('A shop.', 'A bank.')
  put(shop, 'PROJECT.md', other)
  const before = read(shop, RECORD)
  expect(await agree(shop, digest)).toEqual(refused('changed', 3))
  expect([read(shop, 'PROJECT.md'), read(shop, RECORD)]).toEqual([other, before])
  const said = await agree(shop, (await step(shop)).digest)
  expect([said.code, JSON.parse(said.out)]).toEqual([0, { root: shop }])
  const page = read(shop, 'PROJECT.md')
  expect(page.replace(/\d{4}-\d\d-\d\d/, 'DAY')).toBe(other.replace(SIGN, 'Ana Pi · DAY'))
  expect(await step(shop)).toMatchObject({ step: 'rest', signed: false, page })
  expect(await agree(shop, (await step(shop)).digest)).toEqual(refused('step'))
  // One word more, and it has to be signed again; then the rest was written for the page of before.
  write(shop)
  put(shop, 'PROJECT.md', page.replace('A bank.', 'A big bank.'))
  expect(await step(shop)).toMatchObject({ step: 'agree', signed: false })
  expect(await finish(shop)).toEqual(refused('step'))
  expect((await agree(shop, (await step(shop)).digest)).code).toBe(0)
  expect(await step(shop)).toMatchObject({ step: 'finish', old: true, order: expect.any(String) })
}, 60_000)

test('c2 nobody signs for the person: neither an order, nor who writes a name in the page', async () => {
  const shop = await project()
  put(shop, 'PROJECT.md', PAGE)
  const { digest } = await step(shop)
  const more = agent(`'${program}' create --root '${ROOT}' --agree="$PWD" --digest=${digest} --by=Ana 2> '${at}/said'; echo $? >> '${at}/said'`)
  expect((await smff(['order', '--cli=claude', '--may=write', '--minutes=1', `--folder=${shop}`], { text: 'Sign it.', more })).code).toBe(0)
  expect(read(at, 'said')).toMatch(/^create: order: .*\n2\n$/)
  expect(await agree(shop, digest, 'Ana', { SMFF_ORDER: '' })).toEqual(refused('order'))
  for (const by of [' ', '-Ana', 'a'.repeat(201), 'A <b>', 'Ana\nPi', 'Ana\u200bPi', 'Ana\u2028Pi']) expect(await agree(shop, digest, by)).toEqual(refused('by'))
  expect(read(shop, 'PROJECT.md')).toBe(PAGE)
  put(shop, 'PROJECT.md', PAGE.replace(SIGN, 'Ana Pi · 2026-01-01'))
  const said = await step(shop)
  expect(said).toMatchObject({ step: 'agree', signed: true })
  expect(await agree(shop, said.digest)).toEqual(refused('signed'))
}, 60_000)

test('r3 from two orders to a project that passes its checks, and nothing is committed', async () => {
  const shop = await project()
  put(at, 'draft/PROJECT.md', PAGE)
  const send = async (more) => expect((await smff(['order', '--cli=claude', '--may=write', '--minutes=1', `--folder=${shop}`], { text: (await step(shop)).order, more })).code).toBe(0)
  await send(agent(`cp '${at}/draft/PROJECT.md' .`))
  await agree(shop, (await step(shop)).digest)
  write(join(at, 'rest'))
  await send(agent(`cp -R '${at}/rest/.' .`))
  put(shop, 'notes.md', 'mine')
  const said = await finish(shop)
  expect([said.err, said.code, said.out && JSON.parse(said.out)]).toEqual(['', 0, { root: shop, step: 'done' }])
  const now = await step(shop), manifest = JSON.parse(read(shop, '.agents/agentic.json'))
  expect(now).toMatchObject({ step: 'done', order: null, strange: [], commit: expect.stringContaining('git -C') })
  expect([manifest.target_clis, manifest.subagents.map((one) => one.name), manifest.steering.map((one) => one.file)]).toEqual([['claude-code', 'codex'], ['architect-qa', 'implementer'], ['steering/global-conventions.md']])
  expect([existsSync(join(shop, '.git/smff/ready')), existsSync(join(shop, 'steering/implementer-patterns.md')), read(shop, 'notes.md'), read(shop, 'progress/current.md').includes('/init')]).toEqual([false, false, 'mine', false])
  expect(Object.entries(files(shop)).filter(([, text]) => atob(/^\d+$/.test(text) ? '' : text).includes('smff/ready'))).toEqual([])
  expect((await run(shop, program, 'check', '--root', shop, '--quiet')).code).toBe(0)
  expect((await run(shop, 'git', 'rev-parse', '--verify', '-q', 'HEAD')).code).not.toBe(0)
  const before = files(shop)
  expect((await finish(shop, {}, 'codex')).code).toBe(0)
  expect(files(shop)).toEqual(before)
  for (const words of [['--own'], ['--mend'], ['--agree', '--digest=x', '--by=Ana']]) expect(await create(`${words[0]}=${shop}`, ...words.slice(1))).toEqual(refused('over'))
}, 120_000)

test('c5 what fails, or changes meanwhile, leaves the project as it was', async () => {
  const shop = await ready(), before = files(shop), copy = join(shop, '.git/smff/ready')
  /** When the copy of this run, not that of the one before, has a file. */
  const during = (name, does) => { rmSync(copy, { recursive: true, force: true }); return finish(shop, when(() => existsSync(join(copy, name)), does)) }
  expect(await finish(shop, {}, 'nope')).toMatchObject({ code: 1, err: expect.stringContaining('unknown CLI') })
  expect(await during('.git', () => put(shop, 'README.md', '# Mine\n\nYes.\n'))).toEqual(refused('moved'))
  expect(files(shop)).toEqual({ ...before, 'README.md': btoa('# Mine\n\nYes.\n') })
  const ran = join(at, 'ran')
  expect(await during('.git', () => { put(shop, 'check.sh', `touch '${ran}'\n`); put(shop, '.git/hooks/post-checkout', `touch '${ran}'\n`) })).toEqual(refused('strange'))
  expect([existsSync(ran), existsSync(join(shop, '.claude')), read(shop, 'check.sh')]).toEqual([false, false, `touch '${ran}'\n`])
  // A signal ends the checks too, and frees the folder.
  rmSync(join(shop, '.git/hooks/post-checkout'))
  expect((await create(`--mend=${shop}`)).code).toBe(0)
  expect((await during('.claude', (one) => one.kill('SIGTERM'))).code).toBe(130)
  mkdirSync(join(shop, '.claude/settings.json'), { recursive: true })
  expect(await finish(shop)).toMatchObject({ code: 1, err: expect.stringContaining('.claude/settings.json: take out') })
  rmSync(join(shop, '.claude/settings.json'), { recursive: true })
  expect((await finish(shop)).code).toBe(0)
  expect(read(shop, 'README.md')).toBe('# Mine\n\nYes.\n')
}, 180_000)

test('c6 one that is killed goes on with the same command, and what was planted meanwhile stops it', async () => {
  const whole = await ready('whole')
  expect((await finish(whole)).code).toBe(0)
  const shop = await ready(), kill = (ran) => ran.kill('SIGKILL')
  // A check of it goes on alone, and keeps the folder.
  expect((await finish(shop, when(() => Bun.spawnSync(['pgrep', '-f', `check --root ${join(shop, '.git/smff/ready')} `]).exitCode === 0, kill))).code).toBe('SIGKILL')
  expect(await finish(shop)).toMatchObject({ code: 1, err: expect.stringContaining('an order already runs') })
  while ((await create(`--mend=${shop}`)).err.includes('an order already runs')) await Bun.sleep(50)
  const moments = [[() => existsSync(join(shop, '.git/smff/ready/check.sh')), false], [began(shop), true], [() => existsSync(join(shop, '.codex')), true]]
  for (const [is, known] of moments) {
    expect((await finish(shop, when(is, kill))).code).toBe('SIGKILL')
    while ((await create(`--mend=${shop}`)).err.includes('an order already runs')) await Bun.sleep(50)
    expect(await step(shop)).toMatchObject({ step: 'finish', strange: [], clis: known ? 'claude-code,codex' : null, order: null })
  }
  expect(await finish(shop, {}, 'codex')).toEqual(refused('clis'))
  expect(await create(`--step=${shop}`, '--order')).toEqual(refused('begins'))
  put(shop, 'a.py', 'x')
  expect(await finish(shop)).toEqual(refused('strange'))
  rmSync(join(shop, 'a.py'))
  const copy = join(shop, '.git/smff/ready'), check = read(copy, 'check.sh')
  put(copy, 'check.sh', 'x')
  expect(await finish(shop)).toEqual(refused('lost'))
  put(copy, 'check.sh', check)
  renameSync(copy, join(at, 'away'))
  symlinkSync(join(at, 'away'), copy)
  const away = all(join(at, 'away'))
  expect(await finish(shop)).toEqual(refused('lost'))
  expect(all(join(at, 'away'))).toEqual(away)
  rmSync(copy)
  renameSync(join(at, 'away'), copy)
  // The person wrote more: it is checked again, in a copy without what was planted there.
  put(shop, 'notes.md', 'mine')
  put(copy, '.git/config', `[core]\n\trepositoryformatversion = 0\n\tfsmonitor = touch ${at}/ran\n`)
  put(copy, 'planted.py', 'x')
  const said = await finish(shop)
  expect([said.err, said.code, existsSync(join(at, 'ran'))]).toEqual(['', 0, false])
  expect(files(shop)).toEqual({ ...files(whole), 'notes.md': btoa('mine') })
}, 240_000)

test('c10 c7 the files of SMFF come back, the old ones are kept, and nothing else changes', async () => {
  const shop = await signed(await project()), before = files(shop), away = join(at, 'away')
  put(shop, 'check.sh', 'mine')
  rmSync(join(shop, 'docs/sdd.md'))
  renameSync(join(shop, 'AGENTS.md'), join(shop, 'agents.md'))
  // Where capitals are a difference, it is another file, and it is theirs.
  const other = existsSync(join(shop, 'AGENTS.md')) ? {} : { 'agents.md': before['AGENTS.md'] }
  put(shop, 'notes.md', 'mine')
  renameSync(join(shop, 'specs'), away)
  symlinkSync(away, join(shop, 'specs'))
  const theirs = all(away)
  expect(await create(`--mend=${shop}`)).toMatchObject({ code: 1, err: expect.stringContaining('specs') })
  expect(all(away)).toEqual(theirs)
  rmSync(join(shop, 'specs'))
  renameSync(away, join(shop, 'specs'))
  const busy = agent(`'${program}' create --root '${ROOT}' --mend="$PWD" 2> '${at}/said'`)
  await smff(['order', '--cli=claude', '--may=write', '--minutes=1', `--folder=${shop}`], { text: 'x', more: busy })
  expect(read(at, 'said')).toContain('an order already runs')
  const said = await create(`--mend=${shop}`)
  expect([said.code, JSON.parse(said.out || '{}').root]).toEqual([0, shop])
  expect(files(shop)).toEqual({ ...before, ...other, 'notes.md': btoa('mine') })
  const kept = join(shop, '.git/smff/mended')
  expect(readdirSync(kept).some((one) => existsSync(join(kept, one, 'check.sh')) && read(join(kept, one), 'check.sh') === 'mine')).toBe(true)
  expect(JSON.parse((await create(`--mend=${shop}`)).out).mended).toEqual([])
}, 60_000)

test('c12 with the files of another version, or a record that says so, nothing is run nor put back', async () => {
  const shop = await ready(), ran = join(at, 'ran')
  put(shop, 'check.sh', `touch '${ran}'\n`)
  chmodSync(join(shop, 'check.sh'), 0o755)
  const mark = `${new Bun.CryptoHasher('sha256').update(read(shop, 'check.sh')).digest('hex')} x`
  record(shop, (one) => { one.files['check.sh'] = mark })
  expect((await step(shop)).strange).toEqual([])
  const before = files(shop)
  expect((await finish(shop)).err).toMatch(/^create: version: .*--own.*another folder/)
  record(shop, (one) => { Object.assign(one, { will: {}, checked: {}, clis: 'codex' }) })
  expect(await finish(shop, {}, 'codex')).toEqual(refused('version'))
  expect(await create(`--mend=${shop}`)).toEqual(refused('version'))
  expect([files(shop), existsSync(ran), existsSync(join(shop, '.git/smff/again'))]).toEqual([before, false, false])
  // The way that is left: their own agent, for good.
  const own = JSON.parse((await create(`--own=${shop}`)).out).own
  expect([own, (await step(shop)).own, JSON.parse((await create(`--own=${shop}`)).out).own]).toEqual([expect.stringContaining('«street»'), own, own])
  for (const words of [['--mend'], ['--finish', '--clis=codex'], ['--agree', '--digest=x', '--by=Ana']]) expect(await create(`${words[0]}=${shop}`, ...words.slice(1))).toEqual(refused('own'))
}, 60_000)

