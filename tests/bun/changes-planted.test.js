// Remarks that somebody planted, that are in another place, or that nobody would see: `changes` says so (R6, R7). From the security review of
// phase 3.
import { appendFileSync, existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs'
import { basename, count, has, join, lacks, lines, no, repository, same, tests, text, touch, yes } from './changes.js'

const PLACE = 'progress/changes'
const APART = 'No folder has the main line, so the change itself can have written these remarks, and what solves them'

const on = tests(() => {
  const at = repository()
  at.branch('feat/total', { 'x.txt': 'x\n' })
  return at
})

function say(at, said, ...args) {
  return at.changes('total', '--say', '--by=Eva', ...args, { text: said }).split(' ')[3]
}

function solve(at, name) {
  return at.changes('total', '--solve=' + name, '--by=Eva')
}

function record(at, folder = at.shop) {
  const all = readdirSync(join(folder, PLACE)).filter((name) => name.endsWith('.jsonl'))
  same(all.length, 1)
  return join(folder, PLACE, all[0])
}

/** Lines that another wrote, in the record of a folder. */
function add(at, folder, ...rows) {
  appendFileSync(record(at, folder), rows.map((line) => JSON.stringify(line) + '\n').join(''))
}

function like(at, more) {
  return { ...JSON.parse(lines(text(record(at)))[0]), ...more }
}

function shown(at, ...args) {
  return at.changes('total', ...args)
}

// A branch copies the name of a serious one in a small one, and the person solves the small one; or uses that of a solved one.
on('r6_a_name_is_of_one_remark', (at) => {
  const solved = say(at, 'of before')
  solve(at, solved)
  at.save()
  const serious = say(at, 'serious')
  const work = join(at.root, 'work')
  at.git('worktree', 'add', '-q', work, 'feat/total')
  mkdirSync(join(work, PLACE), { recursive: true })
  touch(join(work, PLACE, basename(record(at))))
  add(at, work, like(at, { id: serious, text: 'small' }), like(at, { id: solved, text: 'another' }))
  const said = shown(at)
  has(said, 'Remarks, 1 open:')
  has(said, '    > serious\n')
  lacks(said, 'small')
  lacks(said, 'another\n')
  has(said, 'NOT KNOWN: 2 lines of the remarks: broken, or with the name of another remark')
})

on('r6_with_the_main_line_in_no_folder_who_can_have_written_them_is_said', (at) => {
  const mine = say(at, 'mine')
  at.save()
  lacks(shown(at), APART)
  at.git('switch', '-q', 'feat/total')
  lacks(shown(at), APART, 'what the main line has saved is of the main line')
  at.git('merge', '-q', '--no-edit', 'main')
  lacks(shown(at), APART)
  add(at, at.shop, { id: 'bbbbbbbb', at: 'now', kind: 'solved', of: mine, by: 'Ana' })
  has(shown(at), APART)
  has(shown(at, '--ask', { code: 1 }), APART)
  add(at, at.shop, like(at, { id: 'aaaaaaaa' }), like(at, { id: mine, text: 'another' }))
  has(shown(at, '--ask'), APART)
  has(shown(at), `  ${mine}: solved`)
  lacks(shown(at), '> another', 'the one of the main line stays')
})

// Each line was compared with all of the others, and each remark asks something of Git.
on('r6_many_that_somebody_planted_do_not_stop_it', (at) => {
  say(at, 'mine')
  const model = like(at, {})
  appendFileSync(record(at), Array.from({ length: 100_000 }, (_, one) => `${one}\n`).join(''))
  add(at, at.shop, ...Array.from({ length: 3000 }, (_, one) => ({ ...model, id: one.toString(16).padStart(8, '0'), commit: one.toString(16).padStart(40, '0') })))
  const start = Date.now()
  const said = shown(at)
  yes(Date.now() - start < 15_000)
  has(said, 'NOT KNOWN: 100000 lines of the remarks')
  has(said, 'Remarks, 3001 open:')
  same(count(said, ', by "Eva", '), 100)
  has(said, 'NOT SHOWN: 2901 more, which are behind these in their file.')
  has(shown(at, '--ask'), 'NOT SHOWN: 2901 more')
  has(solve(at, '00000bb7'), 'Solved', 'also one that is not shown')
})

on('r6_a_secret_is_in_no_remark', (at) => {
  at.git('switch', '-q', 'feat/total')
  at.write('.env', 'KEY=1\n')
  at.save()
  has(shown(at, '--say', '--by=Eva', '--file=.env', '--line=1', { text: 'why?', code: 1 }), '.env has the name of a secret')
  no(existsSync(join(at.shop, PLACE)))
})

on('r6_the_remarks_of_a_branch_that_has_another_name_are_counted', (at) => {
  say(at, 'one')
  const two = say(at, 'two')
  lacks(shown(at) + at.changes(), 'of no change')
  at.git('branch', '-m', 'feat/total', 'feat/sum')
  const note = `2 open remarks of no change that is here, as after its branch got another name: ${PLACE}/${basename(record(at))}.`
  has(at.changes(), note)
  has(at.changes('sum'), note)
  at.git('branch', '-m', 'feat/sum', 'feat/total')
  solve(at, two)
  at.git('branch', '-m', 'feat/total', 'feat/sum')
  has(at.changes(), '1 open remark of no change')
})

on('r7_remarks_that_only_the_server_has_are_said', (at) => {
  const old = at.commit()
  say(at, 'there')
  let made = at.save()
  at.git('update-ref', 'refs/remotes/origin/main', made)
  at.git('reset', '-q', '--hard', old)
  const note = `The commit ${made.slice(0, 12)} has 1 line of remarks that are not here: bring it first`
  has(shown(at), note)
  has(shown(at, '--ask', { code: 1 }), note)
  at.git('update-ref', '-d', 'refs/remotes/origin/main')
  lacks(shown(at), 'bring it first')
  at.git('switch', '-q', '--detach', 'feat/total')
  at.git('checkout', made, '--', 'progress')
  made = at.save()
  at.git('update-ref', 'refs/remotes/origin/feat/total', made)
  at.git('switch', '-q', 'main')
  has(shown(at, '--ask', { code: 1 }), `The commit ${made.slice(0, 12)} has 1 line of remarks`)
})

on('r6_remarks_that_only_the_commit_of_the_main_line_has_are_shown', (at) => {
  say(at, 'saved')
  at.save()
  rmSync(record(at))
  has(shown(at), '    > saved\n')
  lacks(shown(at), 'came in the change')
})

on('r6_a_file_with_no_more_room_takes_no_remark', (at) => {
  say(at, 'first')
  appendFileSync(record(at), ('x'.repeat(1000)) + '\n')
  appendFileSync(record(at), `${'y'.repeat(1023)}\n`.repeat(8 * 1024 - 2))
  has(shown(at, '--say', '--by=Eva', { text: 'z'.repeat(3000), code: 1 }), 'has no more room')
  lacks(shown(at), 'MB')
  appendFileSync(record(at), ('w'.repeat(5000)) + '\n')
  has(shown(at), 'has more than 8 MB, and what is behind is not read')
  has(shown(at), '    > first\n')
})

on('r6_one_that_nobody_can_have_written_so_long_is_not_shown', (at) => {
  say(at, 'first')
  add(at, at.shop, like(at, { id: 'aaaaaaaa', text: 'x'.repeat(20_001) }), like(at, { id: 'bbbbbbbb', path: 'x.txt', line: 1, quote: 'q'.repeat(2001) }), like(at, { id: 'cccccccc', path: 'p'.repeat(4097), line: 1, quote: 'q' }), like(at, { id: 'dddddddd', path: 'x.txt', line: 1, quote: 'é'.repeat(2000), text: 'ñ'.repeat(10_000) }))
  const said = shown(at, '--ask')
  has(said, 'NOT KNOWN: 3 lines')
  has(said, ('    > ' + ('ñ'.repeat(10_000))) + '\n')
  yes(said.length < 20_000)
})

on('r6_a_long_line_is_kept_to_its_limit_and_what_is_not_saved_is_said', (at) => {
  at.git('switch', '-q', 'feat/total')
  at.write('long.txt', ('é'.repeat(3000)) + '\n')
  say(at, 'of all')
  say(at, 'of the line', '--file=long.txt', '--line=1')
  say(at, 'of another', '--file=x.txt', '--line=1')
  const [whole, line, other] = lines(text(record(at))).map((one) => JSON.parse(one))
  same(line.quote, 'é'.repeat(2000))
  same([whole, line, other].map((one) => one.saved), [false, false, true])
  has(shown(at), '    > of the line\n')
})

on('r7_two_copies_that_will_conflict_are_said', (at) => {
  at.write(PLACE + '/.gitattributes', '# *.jsonl merge=union\n*.jsonl text\n')
  say(at, 'first')
  has(shown(at), `${PLACE}/.gitattributes has no \`*.jsonl merge=union\`: two copies that say something will conflict`)
  at.write(PLACE + '/.gitattributes', '*.md text\n*.jsonl  merge=union\n')
  lacks(shown(at), 'will conflict')
  lacks(shown(at, '--ask'), 'will conflict')
})
