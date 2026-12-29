"""The documents that the panel gives (.agents/lib/panel_documents.py): the reports that agents left and the texts of a
feature. Nothing of a request is ever a path."""
import json
import os
from pathlib import Path
from unittest import main, mock
from urllib.parse import quote

from panel_support import PanelTest, feature, picture
from test_panel_server import ServedTest

import panel  # noqa: E402
import panel_documents  # noqa: E402

LOG = '.git/smff'


class DocumentTest(ServedTest):
    def report(self, name='0000000001000-done.md', said='---\ntitle: Done\nask: Go on?\n---\n# Done\n', folder=None):
        return self.write('{}/reports/{}'.format(LOG, name), said, folder)

    def reports(self):
        return [one for project in self.data() for one in project['reports']]

    def of(self, number):
        code, _, body = self.ask('/report?id=' + quote(number, safe=''))
        return json.loads(body) if code == 200 else (code, body)

    def texts(self, root, key):
        code, _, body = self.ask('/spec?project={}&feature={}'.format(quote(str(root), safe=''), quote(key, safe='')))
        return json.loads(body) if code == 200 else (code, body)


class ReportTests(DocumentTest):
    def test_r22_a_report_is_in_the_next_answer_and_is_given_by_its_identifier(self):
        self.assertEqual(self.reports(), [])
        path = self.report()  # nothing else of the project changes
        [one] = self.reports()
        self.assertEqual({name: one[name] for name in one if name != 'id'},
                         {'at': 1, 'title': 'Done', 'by': None, 'feature': None, 'ask': 'Go on?', 'order': None, 'waits': False, 'answered': False})
        self.assertNotIn(str(path), json.dumps(self.data()), 'the page never has its path')
        self.assertEqual(self.of(one['id']), dict(one, text='# Done\n', answer=None))
        self.report('0000000001000-done.answer.md', '---\ntitle: x\n---\nYes\x1b[31m')
        [now] = self.reports()
        self.assertEqual((now, self.of(one['id'])['answer']), (dict(one, answered=True), '---\ntitle: x\n---\nYes [31m'))
        (path.parent / '0000000001000-done.answer.md').unlink()
        self.server.projects.held = {}  # a page that stayed open while the server began again
        self.assertEqual(self.of(one['id'])['title'], 'Done')
        listed = json.loads(self.ask('/data')[2])['projects']
        self.assertEqual([(said['root'], said['name'], said['reports']) for said in listed], [(str(self.project), 'project', [one])])

    def test_r22_an_identifier_that_is_not_in_the_listing_gives_nothing(self):
        path = self.report()
        outside = self.write('secret.md', 'secret', self.root)
        [one] = self.reports()
        for number in ('', 'x', one['id'][:-1], one['id'] + 'x', str(path), path.name, str(outside), '../../secret.md', '\x00', 'ñ'):
            self.assertEqual(self.of(number), (404, b''), number)
        self.assertEqual(self.ask('/report')[0], 404)
        path.unlink()
        self.assertEqual(self.of(one['id']), (404, b''))
        self.reports()
        path.symlink_to(outside)
        self.assertEqual((self.reports(), self.of(one['id'])), ([], (404, b'')))

    def test_r22_a_report_that_becomes_a_link_after_the_listing_is_not_followed(self):
        path = self.report()
        [one] = self.reports()
        path.unlink()
        path.symlink_to(self.write('secret.md', 'secret', self.root))
        self.assertEqual(self.of(one['id']), (404, b''))

    def test_r22_a_header_that_is_broken_is_part_of_the_text(self):
        for said, title, text in (('---\ntitle: no end\n', 'a done', '---\ntitle: no end\n'), ('plain', 'a done', 'plain'),
                                  ('---\nother: x\n---\nrest', 'a done', '---\nother: x\n---\nrest'),
                                  ('---\ntitle:\nby: Ana\nno colon\n---\nrest', 'a done', 'rest'),
                                  ('---\ntitle\n---\nrest', 'a done', '---\ntitle\n---\nrest'), ('---\ntitle: One\ntitle: Two\n---\n', 'One', ''),
                                  ('---\ntitle: ' + 'x' * 17000 + '\n---\nrest', 'a done', '---\ntitle: ' + 'x' * 17000 + '\n---\nrest'),
                                  (b'---\ntitle: a\xff\x1b[31m\xe2\x80\xaeb\n---\n\x00c\r\nd\te', None, None)):
            path = self.report('0000000001000-a-done.md', said)
            [one] = self.reports()
            found = self.of(one['id'])
            if title:
                self.assertEqual((one['title'], found['text']), (title, text), said[:40])
            else:
                self.assertTrue(all(sign.isprintable() for sign in one['title']))
                self.assertEqual(found['text'], ' c\nd   e')
            path.unlink()

    def test_r22_only_the_newest_50_reports_are_listed_and_no_other_file(self):
        for number in range(52):
            self.report('{:013d}-x.md'.format(number * 1000), 'x')
        for name in ('notes.md', '99-x.md', '0000000099000-X.md', '0000000099000-x.txt'):
            self.report(name, 'x')
        os.mkfifo(str(self.project / LOG / 'reports/0000000098000-pipe.md'))
        (self.project / LOG / 'reports/0000000097000-link.md').symlink_to('notes.md')
        self.assertEqual([one['at'] for one in self.reports()], list(range(51, 2, -1)))
        [project] = self.data()
        self.assertEqual([one['code'] for one in project['problems']], ['reports'], 'a pipe is said, and not waited for')

    def test_r22_a_report_over_the_limit_is_not_given(self):
        self.report(said=b'x' * (512 * 1024 + 1))
        [one] = self.reports()
        self.assertEqual(self.of(one['id']), (404, b''))

    def test_r22_folders_of_one_repository_give_its_reports_once(self):
        work = self.worktree('work', 'feat/x')
        self.report()
        self.listed(self.project, work)
        found = self.data()
        self.assertEqual((len(found), len(self.reports())), (2, 1))

    def test_r22_a_folder_of_reports_that_is_a_link_is_not_followed(self):
        there = self.root / 'there'
        self.write('0000000001000-x.md', 'secret', there)
        (self.project / LOG).mkdir()
        (self.project / LOG / 'reports').symlink_to(there)
        self.assertEqual(self.reports(), [])

    def test_r4_reading_documents_changes_nothing(self):
        self.report()
        before = picture(self.root)
        self.of(self.reports()[0]['id'])
        self.texts(self.project, 'F-1')
        self.ask('/data')
        after = picture(self.root)
        self.assertEqual([name for name in set(before) | set(after) if before.get(name) != after.get(name)], [])


class SpecTests(DocumentTest):
    def test_r23_the_texts_come_from_the_worktree_of_the_feature_as_they_are_now(self):
        work = self.worktree('work', 'feat/store')
        path = self.write('specs/F-1-store/tasks.md', '# Tasks\n\n- [x] **T1** In its branch _(R1)_\n- [x] **T2** Too _(R1)_\n', work)
        self.commit('a task', folder=work)
        [project] = self.data()
        self.assertIn('In its branch', self.texts(self.project, 'F-1')['texts']['tasks'])
        path.write_text('now')
        found = self.texts(project['root'], 'F-1')
        self.assertEqual((found['texts']['tasks'], found['texts']['design'], found['problems']), ('now', None, []))
        self.assertIn('It SHALL store.', found['texts']['requirements'])

    def test_r23_a_project_or_a_feature_that_is_not_in_the_list_gives_nothing(self):
        other = self.root / 'other'
        self.manifest(other)
        self.features(feature(1, 'store'), folder=other)
        self.spec('F-1-store', folder=other)
        self.features(feature(1, 'store'), feature(2, 'empty'))
        self.data()
        for root, key in ((other, 'F-1'), (str(self.project) + '/', 'F-1'), (str(self.project) + '/../other', 'F-1'), ('', 'F-1'),
                          (self.project, 'F-9'), (self.project, 'F-2'), (self.project, '../F-1-store'), (self.project, ''), ('\x00', '\x00')):
            self.assertEqual(self.texts(root, key), (404, b''), (root, key))
        for path in ('/spec', '/spec?project=' + quote(str(self.project)), '/spec?feature=F-1'):
            self.assertEqual(self.ask(path)[0], 404, path)
        self.listed(self.project, other)
        self.data()
        self.assertIn('Store it', self.texts(other, 'F-1')['texts']['tasks'])
        self.listed(self.project)
        self.assertEqual(self.texts(other, 'F-1'), (404, b''), 'nor one that has left the list')

    def test_r23_a_text_that_leaves_the_project_or_is_too_large_is_said_and_not_given(self):
        secret = self.write('there/design.md', 'secret', self.root)
        folder = self.project / 'specs/F-1-store'
        (folder / 'design.md').symlink_to(secret)
        (folder / 'tasks.md').write_text('x' * 1000001)
        found = self.texts(self.project, 'F-1')
        self.assertEqual((found['texts']['design'], found['texts']['tasks']), (None, None))
        self.assertEqual(sorted(one['why'] for one in found['problems']),
                         ['it is a link that leaves the project', 'it is larger than 1 MB'])

    def test_r23_what_was_read_is_not_given_again_through_a_link_outside(self):
        self.features(feature(1, 'store', 'in_progress'))
        self.spec('F-1-store')
        self.write('specs/F-1-store/requirements.md', '### R1\n')
        self.assertEqual(self.one(self.read(), 'F-1')['requirements'], [1])
        there = self.root / 'moved'
        (self.project / 'specs/F-1-store').rename(there)
        (self.project / 'specs/F-1-store').symlink_to(there)
        raw = self.read()
        self.assertEqual(self.one(raw, 'F-1')['requirements'], None, 'the same file, now out of the project')
        self.assertIn('it is a link that leaves the project', [problem['why'] for problem in raw['problems']])

    def test_r23_a_folder_of_a_spec_that_is_a_link_outside_is_not_read(self):
        there = self.root / 'there'
        for name in ('requirements', 'design', 'tasks'):
            self.write(name + '.md', '# secret\n- [x] **T1** secret\n', there)
        (self.project / 'specs/F-2-out').symlink_to(there)
        self.features(feature(1, 'store'), feature(2, 'out'))
        self.assertNotIn('secret', json.dumps([self.data(), self.texts(self.project, 'F-2')], default=str))


if __name__ == '__main__':
    main()
