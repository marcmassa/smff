// A Git repository of its own for each test, and commands in it. They do not wait for each other: tests that use it can be concurrent.
import { mkdtemp, mkdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';

export const ROOT = resolve(import.meta.dir, '../..');
const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => !name.startsWith('GIT_') || name === 'GIT_CONFIG_NOSYSTEM'));

export async function run(cwd, ...order) {
  const ran = Bun.spawn(order, { cwd, env, stdin: 'ignore', stdout: 'pipe', stderr: 'pipe' });
  const [out, err, code] = await Promise.all([ran.stdout.text(), ran.stderr.text(), ran.exited]);
  return { out, err, code };
}

/** A repository that is away when the test ends: `await using at = await repository();` */
export async function repository(hooks) {
  const root = await mkdtemp(join(tmpdir(), 'bun-'));
  const git = async (...order) => {
    const done = await run(root, 'git', ...order);
    if (done.code) throw new Error(`git ${order.join(' ')}: ${done.err}`);
    return done.out;
  };
  const write = async (name, content, stage = true) => {
    await mkdir(dirname(join(root, name)), { recursive: true });
    await Bun.write(join(root, name), content);
    if (stage) await git('add', '--', name);
  };
  await git('init', '-q');
  for (const [name, value] of [['user.name', 'A test'], ['user.email', 'test@example.invalid'], ['commit.gpgsign', 'false'], ['core.hooksPath', hooks]]) await git('config', name, value);
  return { root, git, write, [Symbol.asyncDispose]: () => rm(root, { recursive: true, force: true }) };
}
