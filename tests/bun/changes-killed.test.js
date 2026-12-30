// Nothing of `changes` stays when it is killed, however that comes, and nothing that is not of it is deleted (R12).
import { chmodSync, closeSync, constants, mkdirSync, openSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { basename, each, isFile, join, on, same, set, split, text, touch, yes } from './changes.js'

/** The number of a process that ended. */
const gone = () => (ended ??= Bun.spawnSync(['true']).pid)
let ended
const looking = (at) => at.until(() => at.alive().some((line) => line[2].includes('ls-files')))
const nothing = (at) => at.until(() => !at.alive().length && !at.left().length)
const MARK = 'A temporary folder of `smff changes`. The next one deletes it.\n'

// Also with a signal that nobody can take.
on('r12_nothing_stays_when_who_asked_is_gone', async (at) => {
  at.waits()
  for (const number of ['SIGINT', 'SIGTERM', 'SIGKILL']) {
    const child = at.begin([])
    yes(await looking(at))
    yes(at.left().length)
    process.kill(-child.pid, number)
    await child.exited
    await nothing(at)
    same([at.alive(), at.left()], [[], []], number)
  }
})

on('r12_nothing_stays_when_nobody_reads_what_is_printed', async (at) => {
  at.branch('feat/total', { 'long.txt': 'x\n'.repeat(500_000) })
  // This process has its other end and never reads it: a pipe of bun could take it all before.
  const pipe = join(at.root, 'full')
  at.sh(['mkfifo', pipe])
  const end = openSync(pipe, constants.O_RDWR)
  const child = at.begin(['total', '--diff'], { stdout: end })
  yes(await at.until(() => at.alive().length === 2))
  await Bun.sleep(1500)
  same(at.alive().length, 2, 'the first, and the second in its write')
  child.kill()
  await child.exited
  await nothing(at)
  same([at.alive(), at.left()], [[], []])
  closeSync(end)
})

on('r12_nothing_is_printed_when_who_asked_is_gone', async (at) => {
  at.waits()
  const said = join(at.root, 'said')
  writeFileSync(said, '')
  const child = at.begin([], { stdout: Bun.file(said), stderr: Bun.file(`${said}.err`) })
  yes(await looking(at))
  child.kill()
  await child.exited
  yes(await nothing(at))
  same([text(said), text(`${said}.err`)], ['', ''])
})

on('r12_what_a_killed_process_left_is_deleted_by_the_next_one_and_nothing_else', async (at) => {
  at.waits()
  const child = at.begin([])
  yes(await looking(at))
  const [second] = at.alive().filter(([pid, parent, _]) => Number(parent) === child.pid).map(([pid, parent, _]) => Number(pid))
  const [old] = at.left()
  at.git('config', '--unset', 'core.excludesFile')
  same(run_again(at), set([basename(old)]), 'its process is there')
  process.kill(second, 'SIGKILL')
  await child.exited
  same(at.left(), [old], 'nobody was there to delete it')
  const kept = join(at.root, 'kept')
  mkdirSync(kept, { mode: 0o700 })
  writeFileSync(join(kept, 'smff-changes'), MARK)
  const others = [folder(at, `${gone()}-1`, 'x'), folder(at, `${gone()}-2`, 'smff-changes', { mode: 0o755 }), folder(at, `${gone()}-3`)]
  symlinkSync(join(kept, 'smff-changes'), join(others[2], 'smff-changes'))
  others.push(join(at.tmp, `smff-changes-${gone()}-4`))
  symlinkSync(kept, others[3])
  same(run_again(at), set(each(others).map((path) => basename(path))))
  yes(isFile(join(kept, 'smff-changes')))
})


/** The folders that stay after another `changes`. */
function run_again(at) {
  const done = at.sh([at.smff, 'changes', '--root', at.shop], { env: at.theirs(), ok: false })
  same(done.code, 0, done.err)
  return set(at.left().map((path) => basename(path)))
}

/** A folder as those of a process that is gone */
function folder(at, name, ...given) {
  const [files, { mode = 0o700 }] = split(given)
  const made = join(at.tmp, `smff-changes-${name}`)
  mkdirSync(made)
  for (const file of each(files)) {
    writeFileSync(join(made, file), MARK)
  }
  chmodSync(made, mode)
  return made
}

on('r12_what_was_cut_while_it_began_or_ended_is_deleted', (at) => {
  folder(at, `${gone()}-1`)
  folder(at, `${gone()}-2`, 'new')
  const kept = [folder(at, `${gone()}-3`, 'other'), folder(at, `${process.pid}-1`, 'new'), folder(at, `${gone()}-4`, 'new', { mode: 0o755 })]
  same(run_again(at), set(each(kept).map((path) => basename(path))))
  const closed = folder(at, `${gone()}-5`, 'smff-changes', 'x')
  mkdirSync(join(closed, 'in'))
  touch(join(closed, 'in/x'))
  chmodSync(join(closed, 'in'), 0)
  run_again(at)
  same(set(each(readdirSync(closed)).map((path) => basename(path))), set(['smff-changes', 'in']), 'the mark goes last')
  chmodSync(join(closed, 'in'), 0o700)
  same(run_again(at), set(each(kept).map((path) => basename(path))))
})

on('r12_a_folder_that_another_made_is_not_deleted', (at) => {
  const kept = set(['notes', '1-x', 'x-1', '1-', '-1', '1-1-1', '1'].map((name) => basename(folder(at, name, 'smff-changes'))))
  const other = folder(at, `${gone()}-1`, 'smff-changes')
  writeFileSync(join(other, 'smff-changes'), MARK.toUpperCase())
  // Others could have written in it.
  const open = folder(at, `${gone()}-2`, 'smff-changes')
  writeFileSync(join(open, 'smff-changes'), MARK)
  chmodSync(open, 0o755)
  same(run_again(at), set([...kept, basename(other), basename(open)]))
})
