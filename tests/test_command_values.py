"""Values in the generated commands survive the format used by each CLI."""
import json
import shutil
import subprocess
import unittest

from test_capability_matrix import RenderedProject


class CommandValues(RenderedProject):
    def test_gemini_round_trips_the_command_description(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest('tomllib needs Python 3.11')
        manifest = self.root / '.agents/agentic.json'
        original = manifest.read_text()
        data = json.loads(original)
        cmd = next(c for c in data['commands'] if c['name'] == 'spec')
        cmd['description'] = 'Say "yes" to C:\\docs\\new\nRésumé 🚀\twith a tab'
        manifest.write_text(json.dumps(data))
        try:
            self.run_tool(self.root / '.agents/bootstrap.sh', 'gemini-cli', cwd=self.root)
            text = self.text('.gemini/commands/spec.toml')
            parsed = tomllib.loads(text)
            self.assertEqual(parsed['description'], cmd['description'])
            self.assertEqual(parsed['prompt'].strip(), self.text(cmd['body_file']).strip())
        finally:
            manifest.write_text(original)
            self.run_tool(self.root / '.agents/bootstrap.sh', 'gemini-cli', cwd=self.root)

    @unittest.skipUnless(shutil.which('node'), 'workflow test requires Node')
    def test_claude_commands_keep_each_argument_intact(self):
        # Exercise the published workflow with local stand-ins for the step and build agents.
        script = self.text('.claude/workflows/implement-phases.js').replace('export const meta', 'const meta', 1)
        feature = {'id': "FEAT-O'Brien's task", 'workdir': "/tmp/Two folders/it's $HOME (trial)"}
        harness = r"""
const AsyncFunction = (async () => {}).constructor
const prompts = []
function stub(prompt) {
  prompts.push(prompt.split('\n\n    ')[1].split('\n\n')[0])
  return prompts.length === 1 ? {state:'build', phase:1, phases:1, title:'One'} : {state:'done'}
}
const script = require('fs').readFileSync(0, 'utf8')
const run = new AsyncFunction('args', 'agent', 'parallel', 'log', script)
run([JSON.parse(process.argv[1])], stub, jobs => Promise.all(jobs.map(job => job())), () => {})
  .then(() => console.log(JSON.stringify(prompts)))
"""
        commands = json.loads(subprocess.check_output(['node', '-e', harness, json.dumps(feature)],
                                                     input=script, text=True, cwd=self.root))
        self.assertEqual(len(commands), 3)
        common = ['./.agents/bootstrap.sh', 'next-phase', '--feature-id', feature['id'], '--workdir', feature['workdir']]
        for cmd, extra in zip(commands, [['--json', '--no-brief'], [], ['--json', '--no-brief']]):
            with self.subTest(command=cmd):
                args = subprocess.check_output(['sh', '-c', 'set -- ' + cmd + '; printf "%s\\0" "$@"'],
                                               text=True, cwd=self.root)
                self.assertEqual(args.split('\0')[:-1], common + extra)


if __name__ == '__main__':
    unittest.main()
