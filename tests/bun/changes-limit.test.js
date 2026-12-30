// A Git that never ends has a limit, it is said which command it was, and nothing of it stays. It takes 20 seconds.
import { fails, on, same, yes } from './changes.js'

on('r3_a_git_that_takes_too_long_is_said_and_ended', (at) => {
  at.waits()
  const start = Date.now()
  fails(() => at.read(), /git ls-files took more than 20 seconds/)
  yes(Date.now() - start < 30_000)
  same(at.alive(), [])
})
