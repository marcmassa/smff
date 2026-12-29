"""FEAT-023, R4: making the file of the program for another computer; and R4 with R5, the whole way with the real Cargo."""
import os
from pathlib import Path
import shlex
import shutil
import unittest

from program_support import BOOT, ProgramTest, digest, script, source_digest
from test_program_update import UpdateTest
from test_take import MOST, TARGET, few

# It leaves the target that it was asked for in the program, and puts it where Cargo does.
CARGO = '''#!/bin/sh
echo "$@" >> "${0%/*}/asked"
while [ $# -gt 0 ]; do case "$1" in --target) triple=$2 ;; --target-dir) to=$2 ;; esac; shift; done
mkdir -p "$to/$triple/release"
printf '#!/bin/sh\\n# %s\\necho smff %s\\n' "$triple" "$SMFF_SOURCE" > "$to/$triple/release/smff"
[ ! -e "${0%/*}/large" ] || cat "${0%/*}/large" >> "$to/$triple/release/smff"
'''


class PackTests(ProgramTest):
    def setUp(self):
        super().setUp()
        self.tools = self.script_cargo()
        script(self.tools / 'cargo', CARGO)
        self.here = self.history()
        (self.here / 'rs/targets.txt').write_text(f'# a note\n{TARGET} this-triple 2026-01-01 here\nother-linux other-linux-musl 2026-01-02 there')
        for triple in ('this-triple', 'other-linux-musl'):
            (self.tools.parent / 'lib/rustlib' / triple / 'lib').mkdir(parents=True)
        self.source = source_digest(self.here)

    def pack(self, *args, code=0):
        said = self.command(self.here, './rs/build.sh', *args, code=code)
        self.assertFalse(self.store.exists(), 'to pack puts nothing in the store')
        return said

    def orders(self, said):
        """Each file that was made, with its order."""
        orders = [shlex.split(line) for line in said.splitlines() if line.startswith(BOOT)]
        files = [Path(line) for line in said.splitlines() if line.startswith('/')]
        self.assertEqual(len(orders), len(files))
        for file, order in zip(files, orders):
            self.assertEqual(order[:3], [BOOT, 'program', f'--take={file.name}'])
        return list(zip(files, orders))

    def test_r4_a_file_for_each_target_and_its_whole_order(self):
        before = self.git(self.here, 'status', '--porcelain')
        for args, names in ((('--pack',), [TARGET]), ((f'--pack={TARGET}',), [TARGET]), (('--pack=other-linux,' + TARGET,), ['other-linux', TARGET])):
            with self.subTest(args=args):
                made = self.orders(self.pack(*args).stdout)
                self.assertEqual([order[3:] for _file, order in made],
                                 [[f'--source={self.source}', f'--target={name}', f'--digest={digest(file)}'] for (file, _), name in zip(made, names)])
        self.assertIn(b'# other-linux-musl\n', made[0][0].read_bytes())
        self.assertEqual({path for path in (self.here / 'rs/target').rglob('*') if path.is_file()}, {file for file, _order in made})
        self.assertEqual((source_digest(self.here), self.git(self.here, 'status', '--porcelain')), (self.source, before))

    def test_r4_only_targets_where_the_program_was_run(self):
        for asked in ('x86_64-windows', f'{TARGET},x86_64-windows', '', ',', '# a', '*'):
            with self.subTest(asked=asked):
                self.assertIn(f'It is offered for: {TARGET} other-linux', self.pack('--pack=' + asked, code=2).stderr)
        (self.here / 'rs/targets.txt').write_text('other-linux other-linux-musl\n')
        self.assertIn(f'was not run yet on {TARGET}. It is offered for: other-linux', self.pack('--pack', code=2).stderr)
        for args in (('--pack', 'more'), ('--pack', '--pack'), ('--packs',)):
            self.assertIn('Usage: ', self.pack(*args, code=2).stderr)
        self.assertFalse((self.tools / 'asked').exists() or (self.here / 'rs/target').exists())

    def test_r4_what_cannot_be_taken_is_not_given(self):
        shutil.rmtree(self.tools.parent / 'lib/rustlib/other-linux-musl')
        self.assertIn('rustup target add other-linux-musl', self.pack('--pack=other-linux', code=2).stderr)
        script(self.tools / 'cargo', CARGO.replace('echo smff', 'echo no'))
        self.assertIn('does not answer with its source digest', self.pack('--pack', code=2).stderr)
        script(self.tools / 'cargo', CARGO)
        (self.tools / 'large').write_bytes(b'#' * MOST)
        self.assertIn('more than 16 MB', self.pack('--pack', code=2).stderr)
        self.assertFalse((self.here / 'rs/target').exists())


class WholeTests(UpdateTest):
    def test_r4_r5_taken_before_the_update_that_asks_for_it(self):
        project = self.export(self.template_, 'project', 'program')
        next_, source = self.next_release()
        shutil.rmtree(self.store)
        clean = few(self.root / 'few')
        [line] = [line for line in (self.template_ / 'rs/targets.txt').read_text().splitlines() if line.startswith(TARGET + ' ')] or ['']
        if not line:
            self.skipTest(f'the program is not offered for {TARGET} yet')
        # The real Cargo, and its program, from the computer that has it to the one that has not.
        crates = self.share_crates(self.root / 'cargo home')
        path = os.environ['PATH']
        said = self.command(self.template_, './rs/build.sh', '--pack', PATH=path, CARGO_HOME=str(crates))
        self.assertFalse(self.store.exists())
        [file] = [Path(line) for line in said.stdout.splitlines() if line.startswith('/')]
        [order] = [line for line in said.stdout.splitlines() if line.startswith(BOOT)]
        shutil.move(file, project / file.name)
        self.command(project, 'bash', '-c', order, PATH=clean)
        self.said_no(project, 'not built here')
        self.apply(project, release=next_)
        for where in (project, next_):
            self.assertEqual(self.program(where, PATH=clean).stdout, f'smff {source}\n')


if __name__ == '__main__':
    unittest.main()
