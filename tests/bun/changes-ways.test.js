// Each command that `changes` prints for the next step, run where its words could be taken for something else (R5, R10, R11).
import { existsSync, renameSync, rmSync } from 'node:fs'
import { PROOF, count, has, join, lacks, lines, same, text, within } from './changes.js'
import { onSteps } from './changes-work.js'

/** The commit of a branch that the main line changed too. */
function conflict(at, name = 'feat/total') {
  const commit = at.branch(name, { 'a.txt': 'mine\n' })
  at.write('a.txt', 'theirs\n')
  at.save()
  return commit
}

// With a setting of Git that looks for no branch there, and with another branch of here that has its name.
onSteps('r11_a_conflict_of_a_branch_that_only_the_server_has', (at) => {
  const commit = conflict(at)
  at.git('update-ref', 'refs/remotes/origin/feat/total', commit)
  at.git('branch', '-q', '-D', 'feat/total')
  at.git('config', 'checkout.guess', 'false')
  at.do(at.changes('total'), ' merge ', { ok: false })
  same([at.git('branch', '--show-current').trim(), at.commit()], ['feat/total', commit])
  same(at.status(at.shop), ['UU a.txt'])
  at.git('merge', '--abort')
  at.git('switch', '-q', 'main')
  at.git('branch', '-q', '-f', 'feat/total', at.first)
  const said = at.changes('origin/feat/total')
  has(said, ` -c feat/<name> ${commit} && `)
})

onSteps('r11_a_conflict_of_a_branch_that_looks_like_an_option', (at) => {
  const commit = conflict(at)
  at.git('update-ref', 'refs/heads/-f', commit)
  at.do(at.changes('--change=-f'), ' merge ', { ok: false })
  same(at.git('symbolic-ref', 'HEAD').trim(), 'refs/heads/-f')
})

onSteps('r11_a_branch_with_the_name_of_the_commit', (at) => {
  const commit = at.branch('feat/total', { 'a.txt': 'mine\n' })
  const other = at.branch('other', { 'a.txt': 'nobody saw it\n' })
  at.git('update-ref', 'refs/heads/' + commit, other)
  at.do(at.changes('feat/total'), '--decision=approved')
  same(JSON.parse(text(join(at.shop, PROOF))).review.code, at.code(commit))
})

onSteps('r11_the_name_of_the_main_line_is_quoted', (at) => {
  const name = "m;touch$(id)'s"
  at.git('switch', '-q', '-c', name)
  at.settings({ proofs: { main_line: name } })
  at.save()
  at.git('branch', '-q', '-D', 'main')
  at.git('switch', '-q', '-c', 'feat/total')
  at.write('a.txt', 'mine\n')
  const commit = at.save()
  at.git('switch', '-q', name)
  at.do(at.changes('total'), ' integrate ')
  same(at.commit('HEAD^2'), commit)
})

// `integrate` has to find the folder of the main line, or its files stay as they were; and the launcher, its own.
onSteps('r11_a_folder_with_an_odd_name', (at) => {
  const brought = (place, how) => {
    const file = `${how}.txt`, commit = at.branch(how, { [file]: 'mine\n' })
    if (how === 'capitals') at.git('switch', '-q', 'Main')
    else {
      at.git('switch', '-q', '--detach')
      at.git('worktree', 'add', '-q', place, 'main')
    }
    const said = at.changes(how)
    has(said, `integrate ${commit} --into=${how === 'capitals' ? 'Main' : 'main'} `)
    at.do(said, ' integrate ')
    same([text(join(place, file)), at.status(place)], ['mine\n', []])
  }
  if (existsSync(join(at.shop, 'A.TXT'))) {
    within('the main line with other capitals', () => brought(at.shop, 'capitals'))
    at.git('switch', '-q', 'main')
  } else console.log('SKIPPED: here Main is another branch')
  within('the main line in a folder with a line break', () => brought(join(at.root, 'line\nbreak'), 'break'))
  within('a project whose folder ends with a line break', () => {
    const place = `${at.shop}\n`
    renameSync(at.shop, place)
    const done = at.sh(['bash', join(place, '.agents/bootstrap.sh'), 'workflow-check'], { ok: false })
    lacks(done.out + done.err, 'No such file')
    same(done.code, 0, done.out + done.err)
  })
})

onSteps('r8_the_message_is_no_file_of_the_folder', (at) => {
  at.write('a.txt', 'mine\n')
  at.git('switch', '-q', '-c', 'feat/total')
  const said = at.changes('total', '--diff')
  lacks(said, 'message.txt')
  const [line] = lines(said).filter((line) => line.includes('--save='))
  const command = line.replaceAll('./.agents/bootstrap.sh changes', `"${at.smff}" changes --root .`).replaceAll('<message>', 'Sums')
  at.sh(['sh', '-c', command], { cwd: at.shop })
  same([at.files({ folder: at.shop }), at.git('log', '-1', '--format=%s').trim()], [['a.txt'], 'Sums'])
})

onSteps('r9_a_secret_that_was_asked_for_stays_in_the_commands', (at) => {
  at.git('switch', '-q', '-c', 'feat/total')
  at.write('credentials.json', '{}\n')
  const said = at.changes('total', '--with=credentials.json')
  same(count(said, './.agents/bootstrap.sh changes feat/total --with=credentials.json --diff'), 2)
  has(at.changes('total', '--with=credentials.json', '--diff'), 'changes feat/total --with=credentials.json --save=')
})

// Neither one without its mark, nor one whose record is lost.
onSteps('r11_a_feature_whose_start_is_not_noted', (at) => {
  for (const [name, said] of [['requirements', '# Requirements\n\n### R1 — First\nWHEN x, the system SHALL y.\n'], ['design', '# Design\n'], ['tasks', '# Tasks\n\n- [ ] **T1** — Build it _(R1)_\n']]) {
    at.write(`specs/total/${name}.md`, said)
  }
  for (const more of [{ 'feature_list.json': text(join(at.shop, 'feature_list.json')).replaceAll(',"proofs":1', '') }, {}]) {
    for (const [name, said] of Object.entries(more)) {
      at.write(name, said)
    }
    rmSync(join(at.shop, PROOF), { force: true })
    at.save()
    at.git('branch', '-q', '-f', 'feat/total', 'main')
    at.git('switch', '-q', 'feat/total')
    at.write('a.txt', 'mine\n')
    at.save()
    at.git('switch', '-q', 'main')
    const said = at.changes('total')
    has(said, 'Its start is not noted')
    lacks(said, 'workflow-review')
    at.settings({ proofs: { approval: false } })
    at.do(said, ' workflow-transition ')
    at.do(at.changes('total'), '--decision=approved')
    at.git('checkout', '-q', '-f', 'main')
  }
})

onSteps('r11_what_was_left_out_is_said_before_the_review', (at) => {
  at.work = at.tree('work', 'feat/total')
  at.write('a.txt', 'mine\n', at.work)
  at.save({ cwd: at.work })
  const warning = 'What was left out has to be saved, or ignored by Git, before its review is recorded.'
  lacks(at.changes('total'), warning)
  at.write('secret.key', 'KEY\n', at.work)
  const said = at.changes('total')
  has(said, warning)
  has(at.do(said, '--decision=approved', { ok: false }), 'is not committed')
})
