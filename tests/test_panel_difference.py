"""The difference between a file of a project and the one of SMFF (`GET /difference`, .agents/lib/panel_update.py): it is text to be read,
of a size that can be read, and never what a link points to."""
import os
import time
from unittest import main, mock

from panel_support import picture
from panel_updates import CHANGED, UpdateTest

import panel_files  # noqa: E402
import panel_update  # noqa: E402

OURS = 'docs/quality-checks.md'


class DifferenceTest(UpdateTest):
    def setUp(self):
        super().setUp()
        self.shop = self.small('shop', rendered=False)

    def differ(self, content, name=OURS):
        """What is said of a file that has this content in the project."""
        (self.shop / name).write_bytes(content)
        return self.look(name)

    def look(self, name=OURS):
        self.assertIn(name, self.paths(self.get('/update', project=self.shop)['different']))
        return self.get('/difference', project=self.shop, file=name)


class TextTests(DifferenceTest):
    def test_r7_what_the_project_has_and_what_smff_has(self):
        theirs = (self.release / OURS).read_text().splitlines()
        text = '\n'.join(['ours'] + theirs[1:]) + '\n'
        before = picture(self.shop / 'docs')
        said = self.differ(text.encode())
        self.assertEqual((said['kind'], said['ours'], said['smff'], said['take'], said['cut'], said['commit']), ('text', True, True, True, False, self.second))
        lines = said['text'].splitlines()
        self.assertRegex(lines[0], r'^@@ -1,4 \+1,4 @@')
        self.assertEqual(lines[1:3], ['-ours', '+' + theirs[0]])
        now = picture(self.shop / 'docs')
        self.assertEqual({name for name in now if now[name] != before[name]}, {'quality-checks.md'})

    def test_r7_characters_that_hide_or_turn_the_text_are_seen(self):
        text = 'a\u202eb\u2066c\u200bd\x1b[31me\x07\r\nf\tg\u00a0\u3164\ufe0f\U000e0041\u0085\ufeffá\n'
        said = self.differ(text.encode())
        self.assertIn('-a<U+202E>b<U+2066>c<U+200B>d\u241b[31me\u2407\u240d\n', said['text'])
        self.assertIn('-f\tg<U+00A0><U+3164><U+FE0F><U+E0041><U+0085><U+FEFF>á\n', said['text'])
        self.assertIn('<U+DCFF>', panel_files.visible('\udcff'))
        self.assertEqual(panel_files.visible('a\nb'), 'a\u240ab', 'a name is in one line')

    def test_r7_ends_of_line_and_bytes_that_are_no_text_are_seen(self):
        theirs = (self.release / OURS).read_bytes()
        self.assertIn('\u240d\n', self.differ(theirs.replace(b'\n', b'\r\n'))['text'])
        self.assertIn('-caf\\xe9\n', self.differ(b'caf\xe9\n')['text'])

    def test_r7_a_file_that_one_of_the_two_does_not_have(self):
        (self.shop / OURS).unlink()
        said = self.look()
        self.assertEqual((said['kind'], said['ours'], said['smff']), ('text', False, True))
        self.assertTrue(all(line[0] in '+@' for line in said['text'].splitlines()))
        gone = '.agents/reviews/visual.md'
        self.edit(self.shop, gone)
        said = self.look(gone)
        self.assertEqual((said['ours'], said['smff'], said['take']), (True, False, False))
        self.assertTrue(all(line[0] in '-@' for line in said['text'].splitlines()))

    def test_r7_the_settings_of_git_of_the_person_change_nothing_of_it(self):
        self.write('home/.gitconfig', '[diff]\n algorithm = none\n', self.root)  # git ends with it
        self.write('gitconfig', '[diff]\n external = false\n noprefix = true\n[color]\n ui = always\n[core]\n autocrlf = true\n', self.root)
        with mock.patch.dict(os.environ, {'GIT_CONFIG_GLOBAL': str(self.root / 'gitconfig'), 'GIT_EXTERNAL_DIFF': 'false', 'GIT_DIFF_OPTS': '-u0'}):
            self.test_r7_ends_of_line_and_bytes_that_are_no_text_are_seen()


class LimitTests(DifferenceTest):
    def test_r7_a_link_is_never_followed(self):
        secret = self.write('secret', 'a secret\n', self.root)
        (self.shop / OURS).unlink()
        (self.shop / OURS).symlink_to(secret)
        self.assertEqual((self.look()['kind'], self.look()['text']), ('blocked', None))
        away = self.root / 'away'
        (self.shop / 'docs').rename(away)
        (away / OURS.split('/')[1]).unlink()
        (away / OURS.split('/')[1]).write_text('a secret\n')
        (self.shop / 'docs').symlink_to(away)
        self.assertEqual((self.look()['kind'], self.look()['text']), ('blocked', None))

    def test_r7_a_file_that_became_a_link_after_it_was_listed_is_not_followed(self):
        self.edit(self.shop, OURS)
        self.look()
        (self.shop / OURS).unlink()
        (self.shop / OURS).symlink_to(self.write('secret', 'a secret\n', self.root))
        self.assertEqual(self.get('/difference', project=self.shop, file=OURS)['kind'], 'blocked')

    def test_r7_a_binary_file_is_only_named(self):
        said = self.differ(b'GIF89a\0\1\2')
        self.assertEqual((said['kind'], said['text'], said['take']), ('binary', None, True))

    def test_r7_only_what_can_be_read_is_shown(self):
        most = panel_update.LARGEST
        self.assertEqual(most, 200000)
        said = self.differ(b'x' * (most + 1))
        self.assertEqual((said['kind'], said['text']), ('large', None))
        said = self.differ(b'\xe2\x80\xae' * (most // 3))
        self.assertEqual((said['kind'], said['cut']), ('text', True))
        self.assertLessEqual(len(said['text']), most)

    def test_r7_a_pipe_a_folder_and_a_text_made_to_be_slow_hold_nothing(self):
        began = time.monotonic()
        lines = ['{}{}\n'.format(chr(97 + number % 26), chr(97 + number * 7 % 25)) for number in range(60000)]
        self.assertEqual(self.differ(''.join(lines).encode())['kind'], 'text')
        for make in (os.mkfifo, os.mkdir):
            (self.shop / OURS).unlink()
            make(str(self.shop / OURS))
            self.assertEqual(self.look()['kind'], 'blocked')
        self.assertLess(time.monotonic() - began, 10)

    def test_r3_only_a_file_that_the_page_was_given_for_that_project(self):
        self.edit(self.shop, OURS)
        self.get('/update', project=self.shop)
        for name in (CHANGED, '../secret', '/etc/passwd', '', '.agents/agentic.json'):
            self.assertIsNone(self.get('/difference', 404, project=self.shop, file=name))
        self.assertIsNone(self.get('/difference', 404, project=self.project, file=OURS))
        self.assertEqual(self.ask('/difference?project={}&file={}'.format(self.shop, OURS), secret=None)[0], 403)

    def test_r7_when_main_moved_there_is_no_difference_with_what_was_shown(self):
        self.edit(self.shop, OURS)
        self.look()
        self.edit(self.checkout, CHANGED)
        self.case.commit('third')
        self.assertEqual(self.get('/difference', 400, project=self.shop, file=OURS), {'why': 'moved'})


if __name__ == '__main__':
    main()
