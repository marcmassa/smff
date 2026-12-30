// FEAT-025 R3. No real network, credentials or session input.
import { beforeAll, expect, test } from 'bun:test'
import { chmodSync, existsSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { build } from './built.js'
import { repository } from './git.js'

let program
beforeAll(() => { program = build() }, 280_000)

async function project() {
  const at = await repository('/dev/null')
  const path = name => join(at.root, name)
  const module = { purpose: 'insight', paths: ['installed'], settings: [], commands: ['emit'],
    listeners: ['telemetry', 'activity'] }
  await at.write('.agents/schemas/modules.json', JSON.stringify({ format_version: 1, modules: { insight: module } }), false)
  await at.write('installed', '', false)
  await at.write('curl', `#!/bin/sh
printf '%s\\n' "$@" > args
sed 's/dummy-key/REDACTED/g' > request
echo ignored >&2
echo ignored
if [ -f slow ]; then
  for i in 1 2 3 4 5 6 7 8 9 10; do
    if [ -f released ]; then touch complete; exit 0; fi
    sleep 0.1
  done
fi
exit 1
`, false)
  chmodSync(path('curl'), 0o755)
  const configure = config => writeFileSync(path('.agents/agentic.json'), JSON.stringify(config))
  configure({ telemetry: { posthog: {} } })
  const run = (args, env = {}) => {
    const result = Bun.spawnSync([program, 'emit', '--root', at.root, ...args], {
      cwd: at.root, stdin: Buffer.from('private session text'), stdout: 'pipe', stderr: 'pipe',
      env: { PATH: at.root + ':/usr/bin:/bin', HOME: process.env.HOME, HARNESS_AGENT: 'driver',
        POSTHOG_API_KEY: 'dummy-key', HARNESS_TELEMETRY_SYNC: '1', ...env },
    })
    return { code: result.exitCode, out: result.stdout.toString(), err: result.stderr.toString() }
  }
  const emit = (...args) => expect(run(...args)).toEqual({ code: 0, out: '', err: '' })
  const read = name => readFileSync(path(name), 'utf8').trim()
  const activity = () => read('.git/smff/activity.jsonl').split('\n').map(line => JSON.parse(line))
  return Object.assign(at, { path, read, activity, configure, run, emit })
}

test('r3 only known local fields survive, numeric identifiers stay words and --log-only never sends', async () => {
  await using p = await project()
  for (const name of ['', 'a', 'bad2', 'Bad name', 'a'.repeat(42)]) {
    expect(p.run([name])).toMatchObject({ code: 2, out: '', err: expect.stringContaining('event name') })
  }
  p.emit(['session started', '--feature-id=FEAT-7', '--log', 'session=001', '--prop', 'prompt=private', '--log-only'])
  p.emit(['phase checked', '--prop', 'phase=2', '--prop', 'phases=3', '--log=result=build', '--log-only'])
  p.emit(['unknown event', '--log-only'])
  expect(p.activity()).toEqual([
    expect.objectContaining({ feature: 'FEAT-7', session: '001' }),
    expect.objectContaining({ phase: 2, phases: 3, result: 'build' }),
  ])
  expect(p.read('.git/smff/activity.jsonl')).not.toContain('private')
  expect(existsSync(p.path('args'))).toBe(false)
})

test('r3 the module, object, token and permission are all needed before curl runs', async () => {
  await using p = await project()
  for (const [config, env] of [[{}, {}], [{ posthog: true }, {}], [{ posthog: {} }, { POSTHOG_API_KEY: '' }],
    [{ posthog: { token_env: 'OTHER' } }, {}], [{ posthog: {} }, { HARNESS_TELEMETRY: ' OFF ' }],
    [{ posthog: { host: 'file:///local' } }, {}]]) {
    p.configure({ telemetry: config })
    p.emit(['spec started'], env)
  }
  p.configure({ telemetry: { posthog: {} } })
  rmSync(p.path('installed'))
  p.emit(['spec started'])
  expect(p.activity()).toHaveLength(6)
  expect(existsSync(p.path('args'))).toBe(false)
})

test('r3 PostHog gets only safe properties on stdin, the log gets its own values even when curl fails', async () => {
  await using p = await project()
  p.configure({ telemetry: { posthog: { host: 'https://stats.invalid/', token_env: 'KEY', project_label: 'sample' } } })
  await p.write('.agents/schemas/versions.json', JSON.stringify({ ...await Bun.file(import.meta.dir + '/../../.agents/schemas/versions.json').json(), framework_version: '1.0.2' }), false)
  p.emit(['review recorded', '--feature-id', 'FEAT-9', '--log', 'round=3', '--prop=round=2', '--log', 'majors=5',
    '--prop', 'ok=true', '--prop', 'ignored', '--prop', 'path=/tmp/a', '--prop', 'code=x()', '--prop', 'Bad=value',
    '--prop', 'long=' + 'a'.repeat(65), '--prop', 'score=2.5', '--prop', 'prompt=private text'],
    { KEY: 'dummy-key', POSTHOG_API_KEY: '' })
  const args = p.read('args').split('\n')
  expect(args[0]).toBe('-q')
  expect(args).toContain('@-')
  expect(args[args.indexOf('--max-time') + 1]).toBe('3')
  expect(args.at(-1)).toBe('https://stats.invalid/i/v0/e/')
  expect(args.join(' ')).not.toContain('dummy-key')
  expect(JSON.parse(p.read('request'))).toEqual({ event: 'harness review recorded', api_key: 'REDACTED',
    distinct_id: 'driver-factory', timestamp: expect.any(String), properties: {
      feature_id: 'FEAT-9', round: 2, ok: true, score: 2.5, harness_project: 'sample', harness_agent: 'driver',
      harness_version: '1.0.2', $lib: 'harness-sdd', $set: { agent: 'driver', tooling: 'agent-factory', $internal_or_test_user: true },
    } })
  expect(p.activity()[0]).toMatchObject({ round: 3, majors: 5 })
})

test('r3 quiet checks count lines, keep output private and omit unknown counts', async () => {
  await using p = await project()
  await p.write('checks', '[PASS] one\n[FAIL] [ERROR] hidden output\n[PASS] two\n', false)
  const args = ['checks finished', '--check-exit=1', '--check-secs', '7', '--prop=mode=spec', '--prop=fresh=true']
  p.emit([...args, '--count-log', 'checks'], { POSTHOG_HOST: 'https://here.invalid' })
  expect(p.read('args')).toContain('https://here.invalid/i/v0/e/')
  expect(JSON.parse(p.read('request')).properties).toMatchObject({ duration_s: 7, exit_code: 1, result: 'fail',
    mode: 'spec_only', fresh: true, passed: 2, failed: 1, harness_version: 'unknown' })
  expect(p.read('request')).not.toContain('hidden output')
  p.emit([...args, '--count-log', 'missing', '--log-only'])
  expect(p.activity()[0]).toMatchObject({ result: 'fail', passed: 2, failed: 1, seconds: 7 })
  expect(p.activity()[1]).not.toHaveProperty('passed')
})

test('r3 the event returns before the network, and a log that cannot be written leaves the result alone', async () => {
  await using p = await project()
  symlinkSync(p.root, p.path('.git/smff'))
  await p.write('slow', '', false)
  p.emit(['spec started'], { HARNESS_TELEMETRY_SYNC: '' })
  writeFileSync(p.path('released'), '')
  for (let i = 0; i < 80 && !existsSync(p.path('complete')); i++) await Bun.sleep(25)
  expect(existsSync(p.path('complete'))).toBe(true)
  expect(existsSync(p.path('activity.jsonl'))).toBe(false)
  p.emit(['spec started'], { PATH: p.path('empty') })
})
