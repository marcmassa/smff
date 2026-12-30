// What `changes` says is true, or it says that it does not know: what is saved and what is not, a work that was received, a repository
// that is broken and texts that imitate its own. From the security review of phase 2.
import { chmodSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { FEATURES, bytes, count, each, fails, has, join, lacks, lines, on, same, set, text, within, words } from './changes.js'

const WITHOUT = 'its last commit, without what is not saved'

/** Git, with the date of its commit. */
function dated(at, when, ...args) {
  return at.sh(['git', '-c', 'user.name=T', '-c', 'user.email=t@example.com', ...args], { cwd: at.shop, env: { ...at.env, GIT_COMMITTER_DATE: when, GIT_AUTHOR_DATE: when } }).out
}

/** A commit with a file, of a date. */
function put(at, when, said, name = 'a.txt') {
  at.write(name, said)
  at.git('add', '-A')
  dated(at, when, 'commit', '-q', '-m', said.trim())
  return at.commit()
}

/** An object that is not there any more. */
function lose(at, thing) {
  const name = at.commit(thing)
  rmSync(join(at.shop, '.git/objects', name.slice(0, 2), name.slice(2)))
  return name
}

function names(at) {
  return at.names()
}

on('r3_what_is_saved_and_then_undone_without_saving_is_shown', (at) => {
  at.write('gone.txt', 'as before\n')
  at.save()
  const work = at.tree('work', 'feat/total')
  at.write('a.txt', 'one\ntwo\nBAD\nfour\n', work)
  at.write('check.sh', 'BAD\n', work)
  at.write('same.txt', 'as saved\n', work)
  at.save({ cwd: work })
  at.write('a.txt', 'one\ntwo\nthree\nfour\n', work)
  at.write('check.sh', 'good\n', work)
  const [listed, one, diff] = [at.listed()['feat/total'], at.changes('total'), at.changes('total', '--diff')]
  has(listed, 'SAVED, AND NOT AS SHOWN: its last commit, which is what a merge brings, has another version of a.txt, check.sh')
  const there = one.split('In the last commit, which is what a merge brings, and not as shown before:\n')[1].split('\n\n')[0]
  same(there, '  new  check.sh  +1 -0: it decides what is checked\n  changed  a.txt  +1 -1')
  same(count(diff, '+BAD'), 2)
  has(diff, '+good')
  has(at.changes('total', '--diff', '--file=a.txt'), '+BAD')
  lacks(at.changes('total', '--diff', '--file=a.txt'), 'as saved')
  lacks(at.changes('total', '--diff', '--file=a.txt'), 'check.sh', 'another one that is saved and undone')
  at.write('check.sh', 'BAD\n', work)
  at.write('a.txt', 'one\ntwo\nBAD\nfour\n', work)
  lacks(at.changes('total'), 'NOT AS SHOWN')
})

on('r3_all_that_is_saved_and_undone_is_not_a_change_without_files', (at) => {
  const work = at.tree('work', 'feat/total')
  at.write('a.txt', 'BAD\n', work)
  at.save({ cwd: work })
  at.write('a.txt', 'one\ntwo\nthree\nfour\n', work)
  has(at.listed()['feat/total'], 'changes: 0 files, +0 -0; 1 not saved in a commit')
  has(lines(at.changes('total')).at(-1), '--diff')
  has(at.changes('total', '--diff'), '+BAD')
})

on('r5_with_something_not_saved_the_checks_and_the_review_are_of_the_last_commit', (at) => {
  const work = at.tree('work', 'feat/total')
  at.write('x.txt', 'x\n', work)
  const seen = at.save({ cwd: work })
  at.review(seen)
  at.save()
  at.passed(work)
  has(at.line('checks')[0], 'passed on this version')
  at.write('x.txt', 'BAD\n', work)
  has(at.line('checks')[0], 'a whole run passed on ' + WITHOUT)
  has(at.line('review')[0], `10:00:00Z, of ${WITHOUT} (`)
  same(at.line('conflicts'), [`conflicts: none of ${WITHOUT}`])
  lacks(at.changes('total') + at.listed()['feat/total'], 'this version')
  at.write('x.txt', 'x\n', work)
  at.write('.env', 'KEY=1\n', work)
  has(at.line('checks')[0], WITHOUT, 'a secret is not saved either')
})

on('r1_only_a_file_that_is_left_out_makes_a_change_wait', (at) => {
  const work = at.tree('work', 'feat/total')
  at.write('.env', 'KEY=1\n', work)
  const [[name, said]] = Object.entries(at.listed()).filter(([name, said]) => name)
  same(name, 'feat/total')
  has(said, 'CHANGED, and not in what is shown:\n    .env: it has the name of a secret')
  same(count(said, 'the name of a secret'), 1, 'the reason is said once')
})

on('r5_which_main_line_has_the_last_commit', (at) => {
  const work = at.tree('work', 'feat/total')
  at.write('x.txt', 'x\n', work)
  at.git('update-ref', 'refs/remotes/origin/main', at.save({ cwd: work }))
  at.write('y.txt', 'y\n', work)
  same(at.line('conflicts'), ['conflicts: not known of what is not saved, its last commit is in origin/main'])
  at.git('merge', '-q', 'feat/total')
  at.git('commit', '-q', '--allow-empty', '-m', 'more')
  same(at.line('conflicts'), ['conflicts: not known of what is not saved, its last commit is in main and origin/main'])
  at.git('update-ref', 'refs/remotes/origin/main', at.first)
  same(at.line('conflicts'), ['conflicts: not known of what is not saved, its last commit is in main'])
})

on('r5_a_conflict_with_only_one_of_the_main_lines_says_with_which', (at) => {
  at.branch('feat/total', { 'a.txt': 'one\ntwo\n3\nfour\n' })
  at.git('update-ref', 'refs/remotes/origin/main', at.branch('there', { 'a.txt': 'one\ntwo\nthird\nfour\n' }))
  at.git('branch', '-q', '-D', 'there')
  same(at.line('conflicts'), ['conflicts with main: none', 'conflicts with origin/main: a.txt'])
  at.git('update-ref', 'refs/remotes/origin/main', 'main')
  same(at.line('conflicts'), ['conflicts: none'])
})

on('r1_a_conflict_that_leaves_the_line_as_it_was_is_no_work_received', (at) => {
  at.git('switch', '-q', '-c', 'feat/total')
  rmSync(join(at.shop, 'b.txt'))
  at.save()
  at.git('switch', '-q', 'main')
  at.write('b.txt', 'changed in the main line\n')
  at.save()
  same(names(at), set(['feat/total']))
  same(at.line('conflicts'), ['conflicts with main: b.txt'])
})

// `old` is later than the text; `false` says to be of before the commit where it began.
on('r1_a_work_that_brings_back_what_the_line_had_waits', (at) => {
  put(at, '2036-01-01T00:00:00Z', 'the base\n')
  for (const [name, when] of [['old', '2036-01-05T00:00:00Z'], ['false', '2001-01-01T00:00:00Z']]) {
    at.git('switch', '-q', '-c', name)
    put(at, when, 'OLD\n')
    at.git('switch', '-q', 'main')
  }
  put(at, '2036-01-02T00:00:00Z', 'OLD\n')
  put(at, '2036-01-03T00:00:00Z', 'the repair\n')
  same(names(at), set(['old', 'false']))
})

// The first commit that touches its files is another; a name with ends of line is not one that Git can be asked for.
on('r1_a_work_that_the_line_changed_after_it_received_it_is_named_and_does_not_wait', (at) => {
  put(at, '2036-01-01T00:00:00Z', 'the base\n')
  at.git('switch', '-q', '-c', 'feat/total')
  at.write('a\n\nb', 'x\n')
  put(at, '2036-01-02T00:00:00Z', 'the work\n')
  at.git('switch', '-q', 'main')
  at.git('switch', '-q', '-c', 'side')
  put(at, '2036-01-03T00:00:00Z', 'x\n', 'c.txt')
  at.git('switch', '-q', 'main')
  put(at, '2036-01-03T00:00:00Z', 'the base\nand more\n')
  put(at, '2036-01-04T00:00:00Z', 'the base\n')
  at.write('a\n\nb', 'x\n')
  put(at, '2036-01-05T00:00:00Z', 'the work\n')
  put(at, '2036-01-06T00:00:00Z', 'and another\n')
  at.git('branch', '-q', '-D', 'side')
  const seen = at.listed()
  same(each(seen), [''], 'nothing waits')
  has(seen[''], 'Taken as received, because the main line had the same once and changed it afterwards: feat/total.')
  has(at.changes('total'), 'nothing of it is seen that waits to enter main. That line had the same once')
})

on('r1_with_something_not_saved_what_the_line_had_once_is_shown_whole', (at) => {
  put(at, '2036-01-01T00:00:00Z', 'the base\n')
  at.tree('work', 'feat/total')
  at.git('switch', '-q', '-c', 'made')
  put(at, '2036-01-02T00:00:00Z', 'the work\n')
  at.git('switch', '-q', 'main')
  at.git('reset', '-q', '--hard', 'made', { cwd: join(at.root, 'work') })
  at.git('branch', '-q', '-D', 'made')
  put(at, '2036-01-03T00:00:00Z', 'the work\n')
  put(at, '2036-01-04T00:00:00Z', 'and another\n')
  same(names(at), set())
  at.write('late.txt', 'late\n', join(at.root, 'work'))
  has(at.listed()['feat/total'], 'changes: 2 files')
  has(at.changes('total'), 'the main line had the same once')
  has(at.changes('total', '--diff'), '+the work')
  at.write('a.txt', 'the base\n', join(at.root, 'work'))
  has(at.changes('total'), 'NOT AS SHOWN')
  has(at.changes('total', '--diff'), '+the work')
})

on('r1_a_work_without_a_common_commit_waits_also_when_it_has_the_same_files', (at) => {
  at.git('switch', '-q', '--orphan', 'feat/total')
  at.git('checkout', 'main', '--', '.')
  at.save('the same files')
  at.git('switch', '-q', 'main')
  has(at.listed()['feat/total'], 'no commit in common with main')
})

on('r1_a_branch_that_is_broken_is_named_and_the_others_are_shown', (at) => {
  at.branch('feat/good', { 'x.txt': 'x\n' })
  at.branch('lost', { 'y.txt': 'y\n' })
  lose(at, 'lost')
  at.tree('work', 'held')
  at.git('commit', '-q', '--allow-empty', '-m', 'held', { cwd: join(at.root, 'work') })
  lose(at, 'held')
  at.branch('before', { 'z.txt': 'z\n' })
  const old = at.commit('before')
  at.git('switch', '-q', 'before')
  at.save('later')
  at.git('switch', '-q', 'main')
  lose(at, old)
  at.branch('damaged', { 'd.txt': 'd\n' })
  const name = at.commit('damaged')
  const thing = join(at.shop, '.git/objects', name.slice(0, 2), name.slice(2))
  chmodSync(thing, 0o600)
  writeFileSync(thing, bytes('no object'))
  at.branch('without-files', { 'w.txt': 'w\n' })
  lose(at, 'without-files^{tree}')
  at.git('tag', '-a', '-m', 'x', 'marked')
  const heads = join(at.shop, '.git/refs/heads')
  writeFileSync(join(heads, 'tagged'), at.commit('marked') + '\n')
  writeFileSync(join(heads, 'broken'), 'no commit\n')
  const seen = at.listed()
  same(set(each(seen).filter(Boolean)), set(['feat/good', 'without-files']))
  has(seen['without-files'], '  NOT KNOWN: git diff-tree')
  for (const said of ['refs/heads/lost is not looked at: its commit is not in this copy', 'refs/heads/tagged is not looked at: it is a tag, and no commit', `${join(at.root, 'work')} is not looked at: its commit is not in this copy`, 'before is not looked at: git rev-list', 'refs/heads/damaged is not looked at: git cat-file: inflate', 'Git leaves out some branch, and nobody knows what it has: warning: ignoring broken ref refs/heads/broken']) {
    has(seen[''], said)
  }
})

on('r2_how_many_branches_of_other_servers_nobody_looked_at', (at) => {
  const made = at.branch('x', { 'x.txt': 'x\n' })
  at.git('branch', '-q', '-D', 'x')
  lacks(at.changes(), 'Only the server')
  at.git('update-ref', 'refs/remotes/fork/one', made)
  has(at.changes(), 'Only the server `origin` is looked at: nobody looked at 1 branch of another server.')
  at.git('update-ref', 'refs/remotes/fork/two', made)
  at.git('update-ref', 'refs/remotes/more/one', made)
  has(at.changes(), 'nobody looked at 3 branches of 2 other servers.')
})

on('r5_a_code_that_is_not_known_is_of_no_review', (at) => {
  at.write('in/x.txt', 'x\n')
  at.save()
  const work = at.tree('work', 'feat/total')
  at.write('y.txt', 'y\n', work)
  const seen = at.save({ cwd: work })
  at.review(seen, { code: '' })
  rmSync(join(at.shop, 'in/x.txt'))
  at.save()
  lose(at, 'feat/total:in')
  has(at.line('checks')[0], 'checks: not known')
  has(at.line('review')[0], `approved by "Eva", 2026-12-28T10:00:00Z, of another version, ${seen.slice(0, 12)}, and not of `)
})

on('r12_a_name_of_a_person_does_not_imitate_the_line', (at) => {
  at.git('switch', '-q', '-c', 'feat/total')
  at.write('x.txt', 'x\n')
  at.git('add', '-A')
  const name = 'T", 2026-01-01T00:00:00Z\u001b[2J: "ok'
  at.sh(['git', '-c', 'user.name=' + name, '-c', 'user.email=t@example.com', 'commit', '-q', '-m', 'x'], { cwd: at.shop })
  const seen = at.commit()
  at.git('switch', '-q', 'main')
  has(at.line('last commit')[0], 'of "T\\", 2026-01-01T00:00:00Z␛[2J: \\"ok", 20')
  at.review(at.first, { reviewer: 'Eva, 2026-12-28T10:00:00Z, of this version', at: 'now, of this version', evidence_ref: 'a\\', revision: 'x, of this version' })
  at.save()
  same(at.line('review'), ['review: approved by "Eva, 2026-12-28T10:00:00Z, of this version", "now, of this version", of another version, "x, of this version", and not of this version ("a\\\\")'])
  at.review(seen, { decision: 'approved by all, and' })
  has(at.line('review')[0], 'review: "approved by all, and", by "Eva"')
})

on('r12_an_error_with_a_text_of_others_is_seen', (at) => {
  at.write('.agents/agentic.json', JSON.stringify({ proofs: { 'x\u001b[2J': true } }))
  const said = at.changes({ code: 1 })
  lacks(said, '\u001b')
  has(said, 'has no "x␛[2J"')
})

on('r2_r12_the_folder_of_the_command_that_brings_the_main_line_is_quoted', (at) => {
  at.git('update-ref', 'refs/remotes/origin/main', at.branch('there', { 'there.txt': 'x\n' }))
  at.git('branch', '-q', '-D', 'there')
  const name = "it's $(touch ran); x"
  at.git('switch', '-q', '--detach')
  at.git('worktree', 'add', '-q', join(at.root, name), 'main')
  const terms = words(lines(at.changes().split('To bring it:\n')[1])[0])
  same(terms, ['git', '-C', join(at.root, name), 'merge', '--ff-only', '--no-overwrite-ignore', 'refs/remotes/origin/main'])
})

on('r1_the_names_that_are_left_out_of_the_list_are_counted', (at) => {
  const names = [0, 1, 2, 3, 4].map((one) => `${one}.txt`)
  for (const name of each(names)) {
    at.write(name, 'base\n')
  }
  at.save()
  at.branch('feat/total', Object.fromEntries(each(names).map((name) => [name, 'mine\n'])))
  at.write('0.txt', 'x')
  for (const name of each(names)) {
    at.write(name, 'theirs\n')
  }
  at.save()
  const work = join(at.root, 'work')
  at.git('worktree', 'add', '-q', work, 'feat/total')
  for (const spot of [0, 1, 2, 3, 4]) {
    at.write(`${spot}.pem`, 'x', work)
  }
  const [listed, one] = [at.listed()['feat/total'], at.changes('total')]
  has(listed, '0.txt, 1.txt, 2.txt and 2 more\n')
  has(listed, '    2.pem: it has the name of a secret\n    and 2 more')
  lacks(listed, '3.pem')
  has(one, '0.txt, 1.txt, 2.txt, 3.txt, 4.txt\n')
  has(one, '4.pem: it has')
})

on('r5_a_record_that_is_a_link_in_a_commit_is_not_read', (at) => {
  at.git('switch', '-q', '-c', 'feat/total')
  at.write('feature_list.json', JSON.stringify(FEATURES))
  at.write('progress/proofs/real.json', '{"format_version": 1, "feature_id": "F-1", "review": {"decision": "approved"}}')
  symlinkSync('real.json', join(at.shop, 'progress/proofs/total.json'))
  at.save()
  at.git('switch', '-q', 'main')
  same(at.line('review'), ['review: not known: progress/proofs/total.json is not a file'])
})

on('r12_no_other_form_of_the_lists_of_commits_is_asked', (at) => {
  const whole = ['rev-list', '--no-walk', '--no-commit-header', '--format=%H%x00%ct%x00%an%x00%s%x00', '--stdin']
  at.write('empty', '')
  for (const args of [[...whole.slice(0, 3), '--format=%G?', '--stdin'], [...whole, '--all'], ['rev-list', '--stdin', '--all'], ['rev-list', 'HEAD'], ['cat-file', '--batch-check=%(objectname) %(objecttype) %(rest)'], ['cat-file', '--batch'], ['for-each-ref', '--format=%(signature)', 'refs/heads', 'refs/remotes']]) {
    within(args, () => {
        fails(() => at.ask({ folder: at.shop, listed: args }), /not one of the commands that look/)
    })
  }
})
