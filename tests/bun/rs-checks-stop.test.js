// FEAT-024, T14 and T20. A stop ends what a check, a hook or a service started, and nothing else, and loses no file.
import { beforeAll, expect } from 'bun:test'
import { rmSync } from 'node:fs'
import { alive, beside, libc, ready, until, world } from './gates.js'

beforeAll(() => { ready() }, 280_000)
const TASKS = 'specs/one/tasks.md', PENDING = '.harness/pending-edits.json', CODES = { SIGINT: 130, SIGTERM: 143 }

beside('a_stop_of_the_hook_of_an_edit_ends_what_it_started_and_keeps_the_file', async () => {
  await using at = world()
  delete at.env.HARNESS_CHECK_SESSION
  const hang = 'echo $$ >> live; sleep 50 & echo $! >> live; touch ready; wait', command = ['sh', '-c', hang]
  at.write('a.txt', 'bad')
  at.write(TASKS, '## One\n- [x] T1 a\n')
  at.write('hooks/run-hooks.sh', `#!/bin/sh\n${hang}\n`, 0o755)
  const places = {
    check: ['a.txt', [{ id: 'lint', when: ['edit'], paths: ['*.txt'], command }]],
    hook: ['a.txt', [], { hooks: [{ event: 'on_code_edit' }] }],
    phase: [TASKS, [{ id: 'unit', when: ['phase'], command }]],
  }
  for (const [where, [file, checks, settings]] of Object.entries(places)) {
    at.setup(checks, settings)
    for (const [signal, code] of Object.entries(CODES)) {
      for (const reply of [[], ['--reply-json']]) {
        for (const name of [PENDING, 'ready', 'live']) rmSync(at.path(name), { force: true })
        const job = at.start([at.program, 'on-edit', '--root', '.', '--file', file, ...reply])
        await until(() => at.has('ready'), `${where} did not begin`, 60)
        const pids = at.pids('live')
        job.kill(signal)
        const ran = await job.ended
        expect([where, signal, ran.code, ran.out, pids.length, pids.filter(alive)]).toEqual([where, signal, reply.length ? 0 : code, reply.length ? '{}\n' : '', 2, []])
        expect(at.json(PENDING).files).toEqual([file])
        if (where === 'phase') expect(at.read('.harness/phase-state.json')).not.toContain('One')
      }
    }
  }
}, 120_000)

// A program of containers that is only this file: it looks at how it is called, and says what it was asked.
const DOCKER = `#!/bin/bash
wrong() { echo "$1: $*" >> wrong; exit 9; }
[ "$1 $2 $3 $5" = 'compose -f a file;$ db' ] || wrong words "$@"
[ "$RAW" = "$(printf '\\377')" ] && [ "$KEPT" = yes ] && [ -z "$SERVICE" ] || wrong environment
env | grep -q '^_SMFF_' && wrong private
[ "$PWD" = "$EXPECTED" ] || wrong place "$PWD"
[ "$(ps -o pgid= -p $$ | tr -d ' ')" = $$ ] || wrong group
case $HARNESS_STACK_NAME in project-db-[0-9]*) ;; *) wrong name "$HARNESS_STACK_NAME" ;; esac
grep -q "$HARNESS_STACK_NAME" "$TMPDIR"/harness-checks-*/stacks.json || wrong registry
echo $4 >> log
echo $$ >> live
if [ $4 = up ]; then
	sleep 50 & echo $! >> live
	touch upping; wait
else
	touch downing; read line < go
	touch downed
fi
`
beside('a_stop_while_a_service_starts_lets_its_down_end_and_touches_no_other', async () => {
  await using at = world()
  delete at.env.HARNESS_CHECK_SESSION
  Object.assign(at.env, { KEPT: 'yes', EXPECTED: at.root })
  const call = (action) => ['docker', 'compose', '-f', 'a file;$', action, 'db'], go = await at.pipe('go')
  at.write('../tools/docker', DOCKER, 0o755)
  at.setup([{ id: 'x', command: ['touch', 'ran'], stack: 'db' }], { test_stacks: [{ id: 'db', up: call('up'), down: call('down'), timeout_seconds: 30 }], check_plan: { enabled: true } })
  const other = Bun.spawn(['sleep', '60'], { detached: true })
  try {
    const job = at.start(['sh', '-c', 'RAW=$(printf "\\377"); export RAW; exec "$@"', 'sh', at.program, 'project-checks', '--root', '.'])
    await until(() => at.has('upping') || at.has('wrong'), 'the service did not start')
    const began = at.pids('live')
    job.kill('SIGTERM')
    await until(() => at.has('downing') || at.has('wrong'), 'nobody stopped the service')
    expect(began.filter(alive)).toEqual([])
    job.kill('SIGINT') // the first one says how it ends, and the down goes on
    await Bun.sleep(300)
    expect([at.has('downed'), at.has('wrong') && at.read('wrong')]).toEqual([false, false])
    go()
    const ran = await job.ended
    expect([ran.code, at.has('downed'), at.read('log'), at.has('ran')]).toEqual([143, true, 'up\ndown\n', false])
    expect([at.pids('live').filter(alive), alive(other.pid), libc.getsid(other.pid) > 0]).toEqual([[], true, true])
    expect(JSON.parse(await Bun.file(`${at.locks}/stacks.json`).text())).toEqual([])
  } finally {
    other.kill('SIGKILL')
  }
})
