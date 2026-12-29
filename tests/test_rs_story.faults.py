"""Faults in committed copies. Prove the detector independently of the exit status."""
import json
from pathlib import Path
import runpy
import shutil

from program_support import BOOT, ROOT, digest

HERE = Path(__file__).resolve()
support = runpy.run_path(str(HERE.with_name('test_rs_story.project.py')))
Project, read = support['Project'], support['read']
Factory = runpy.run_path(str(HERE.with_name('test_rs_story.factory.py')))['Factory']


class Faults(Factory, Project):
    def test_r2_r6_hidden_calls(self):
        self.make('rust', False)
        root = self.project
        # The hook protocol succeeds even though this import failed. An exit
        # status, a search of stderr or a grep for python would miss this.
        hook = root / 'hooks/story.sh'
        original = hook.read_text()
        hook.write_text(original + "cd .agents/lib && python3 -c 'import workflow' || true\n")
        reply = self.command(root, BOOT, 'on-edit', '--file', 'sail.txt', '--reply-json')
        self.assertEqual(reply.stdout, '{}\n')
        with self.assertRaisesRegex(AssertionError, 'still ran in Python: workflow'):
            self.untouched()
        self.assertEqual(self.mark.read_text(), 'workflow\n')
        self.mark.unlink()
        hook.write_text(original)

        # Undo just project.sh. The post-commit hook returns success. The
        # failing call is made by the detached drain in its verification tree.
        (root / 'sail.txt').write_text('wind\n')
        section = '.agents/lib/checks/project.sh'
        shutil.copy2(ROOT / section, root / section)
        self.call(BOOT, 'verify', '--install-hooks')
        tip = self.save('missed a caller')
        with self.assertRaisesRegex(AssertionError, 'still ran in Python: quality'):
            self.drained(tip, 'FAIL')
        self.assertEqual(self.mark.read_text(), 'quality\n')
        self.assertEqual(read(self.place / 'verified.json')[tip]['result'], 'fail')
        self.assertIn('Mandatory project checks failed', (self.place / 'logs' / (tip + '.log')).read_text())

    def test_r6_missing_candidate(self):
        self.make('rust', False)
        main = self.g('rev-parse', 'main')
        self.g('switch', '-qc', 'new-program')
        root = self.project
        source = '.agents/program/source'
        missing = 'b' * 64
        (root / source).write_text(missing + '\n')
        inventory = root / '.harness/installed.json'
        record = read(inventory)
        record['files'][source]['sha256'] = digest(root / source)
        inventory.write_text(json.dumps(record))
        self.save('requires another program')
        self.g('switch', '-q', 'main')
        for args in (['verify'], ['verify', '--status'], ['integrate']):
            with self.subTest(entry=args):
                refused = self.call(BOOT, *args, 'new-program', code=2)
                self.assertIn('./rs/build.sh ' + missing, refused.stdout + refused.stderr)
                self.assertEqual(self.g('rev-parse', 'main'), main)
                self.assertFalse((self.place / 'verified.json').exists())
                self.assertEqual(self.calls(), [])
