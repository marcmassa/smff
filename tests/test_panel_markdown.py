"""The documents of the page (markdown.js and read.js of .agents/panel/), run with node on a page that is not a browser: what is
drawn of a text, and that a hostile one is only text. Without node on the machine these tests are skipped."""
import unittest

from panel_page import PageTest, said, under
from panel_support import ROOT

OWN = r'''
const { markdown } = await import('./markdown.js');
const { acts, button, connect, reading, waits } = await import('./read.js');
const project = { root: '/p', name: 'p', features: [], waiting: [{ kind: 'approval' }],
  reports: [{ id: 'a', at: 1, title: 'Done', ask: 'Go on?' }, { id: 'b', at: 2, title: 'Other' }] };
const data = { projects: [project] };
/** What the tray shows of a text. */
async function draw(text) {
  connect({ get: async () => ({ id: 'a', at: 1, title: 'Done', text }), draw() {}, last: () => data });
  acts.read({ id: 'a' });
  await new Promise((done) => setTimeout(done, 0));
  return flat(reading(data, 60)[1]);
}
'''


class DocumentTests(PageTest):
    OWN = OWN

    def drawn(self, text):
        """The document, without the tray around it."""
        [found] = under(self.run_page('console.log(JSON.stringify(await draw(input)));', text), name='md')
        return found

    def shape(self, text):
        """The same with its tags alone."""
        def bare(tree):
            return tree if isinstance(tree, str) else [tree[0]] + [bare(one) for one in tree[2:]]
        return bare(self.drawn(text))[1:]

    def test_r23_a_document_has_its_headings_lists_tables_code_and_quotes(self):
        self.assertEqual(self.shape('## A `b`\ntext **c *d***\nmore\n\n---\n> q\n> 1. r\n\n```js\n<x>\n  y\n```\n    z'), [
            ['h2', 'A ', ['code', 'b']], ['p', 'text ', ['strong', 'c ', ['em', 'd']], ' more'], ['hr'],
            ['blockquote', ['p', 'q'], ['ol', ['li', ['p', 'r']]]], ['p', 'js'], ['pre', ['code', '<x>\n  y']], ['pre', ['code', 'z']]])
        self.assertEqual(self.shape('- a\n  - b\n\n    c\n- d\n3. e'), [
            ['ul', ['li', ['p', 'a'], ['ul', ['li', ['p', 'b'], ['p', 'c']]]], ['li', ['p', 'd']]], ['ol', ['li', ['p', 'e']]]])
        self.assertEqual(self.shape('|a|b|\n|-|:-:|\n|`x\\|y`|1|2|\n|z|'), [['div', ['table',
            ['thead', ['tr', ['th', 'a'], ['th', 'b']]],
            ['tbody', ['tr', ['td', ['code', 'x|y']], ['td', '1']], ['tr', ['td', 'z'], ['td']]]]]])
        self.assertEqual(said(self.drawn('snake_case_name 2 * 3 \\*no\\* **open')), 'snake_case_name 2 * 3 *no* **open')
        self.assertEqual(under(self.drawn('snake_case_name 2 * 3'), 'em'), [])

    def test_r23_a_check_box_says_in_words_if_it_is_done(self):
        boxes = under(self.drawn('- [x] **T1** a\n- [ ] b\n- c'), name='box')
        self.assertEqual(len(boxes), 2)
        self.assertNotEqual(boxes[0][1]['aria-label'], boxes[1][1]['aria-label'])
        self.assertEqual([len(under(box, 'svg')) for box in boxes], [1, 0])

    def test_r23_the_index_goes_to_each_heading_and_the_title_is_not_said_twice(self):
        tray = self.run_page('console.log(JSON.stringify(await draw(input)));', '# Done\n## A\n### B\n## A\n[x](#b) [y](#none) [z](#a)')
        [document], [index] = under(tray, name='md'), under(tray, name='index')
        heads = [one[1]['id'] for tag in ('h2', 'h3') for one in under(document, tag)]
        self.assertEqual(len(set(heads)), 3)
        self.assertEqual({one[1]['data-to'] for one in under(index, 'button')}, set(heads))
        self.assertEqual(under(document, 'h1'), [])
        links = [(one[0], one[1]['data-do'], one[1]['data-to']) for one in under(document, name='link')]
        self.assertEqual(links, [('button', 'go', heads[2]), ('button', 'go', heads[0])], 'of two with one name, the first')
        self.assertEqual(said(document)[-5:], 'x y z')

    def test_r23_only_a_web_address_is_a_link_and_it_tells_nobody_where_it_was(self):
        for address in ('javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'java\\script:x', 'data:text/html,x', 'file:///etc/passwd',
                        'vbscript:x', '//evil.example', '/data', 'x.md', '<javascript:x>', ' javascript:x', 'mailto:a@b.c',
                        'http:x', 'blob:x', 'https:javascript', '\x01javascript:x'):
            document = self.drawn('[text]({}) ![alt]({})'.format(address, address))
            self.assertEqual((under(document, 'a'), under(document, name='link')), ([], []), address)
            self.assertIn('text', said(document))
        [link] = under(self.drawn('[a **b**](https://example.com/a_b_(c) "title")'), 'a')
        self.assertEqual(link[1], {'href': 'https://example.com/a_b_(c)', 'target': '_blank', 'rel': 'noreferrer',
                                   'title': 'https://example.com/a_b_(c)'})

    def test_r23_html_is_text_and_no_image_is_asked_for(self):
        text = '<script>alert(1)</script> <img src=x onerror=alert(1)> &lt; <!-- x --> ![a picture](https://example.com/x.png)'
        document = self.drawn('{0}\n\n# {0}\n\n- {0}\n\n|{0}|\n|-|\n'.format(text))
        shown = said(document)
        self.assertEqual(shown.count('<script>alert(1)</script> <img src=x onerror=alert(1)> &lt; <!-- x -->'), 4)
        self.assertEqual(shown.count('a picture'), 4)
        self.assertNotIn('x.png', shown)

        def tags(tree):
            return set() if isinstance(tree, str) else {tree[0]}.union(*map(tags, tree[2:]))
        self.assertEqual(tags(document) - {'div', 'p', 'h1', 'ul', 'li', 'table', 'thead', 'tbody', 'tr', 'th', 'em'}, set())

    def test_r23_a_question_waits_until_it_is_marked_and_what_was_opened_is_read(self):
        found = self.run_page('''
          const now = () => [waits(project).map((one) => one.kind), flat(button(data)).at(-1).at(-1), { ...kept }];
          const told = [now()];
          await draw('x');
          told.push(now());
          acts.answer({ id: 'a' });
          told.push(now());
          acts.answer({ id: 'a' });
          told.push(now());
          console.log(JSON.stringify(told));''')
        read = {'smff-read': '["a"]'}
        self.assertEqual(found, [[['approval', 'ask'], '2', {}], [['approval', 'ask'], '1', read],
                                 [['approval'], '1', dict(read, **{'smff-answered': '["a"]'})],
                                 [['approval', 'ask'], '1', dict(read, **{'smff-answered': '[]'})]])

    def test_r23_no_text_takes_more_than_its_length(self):
        """Each case has 512 KB, and one of twice its length would take four times as long with a rule that looks back."""
        found = self.run_page(r'''
          const N = 512 * 1024;
          const rep = (one) => one.repeat(Math.ceil(N / one.length)).slice(0, N);
          const cases = [...'*_`[(!>#|-\\ ~=:1\n'].map(rep).concat(['*a ', '**a ', '***a*** ', '*a _b **c ', '`a``', '[](', '[a](b', '![',
            '> > > a\n', '- a\n', '- a\n\n', '- ', '1. a\n   ', '# ', '```\n', '~~~a\n', 'a|b\n', '|-', 'http://', '<a ', 'a\n', '    a\n', '>- ',
            '- a\n\n\n\n\n'].map(rep), ['[a](' + rep('('), '[x]('.repeat(N / 5) + ')'.repeat(N / 5), '# ' + rep('#') + 'x', '[a '.repeat(N / 9 | 0) + '](#b) '.repeat(N / 9 | 0), 'a' + rep(' ') + 'b',
            rep('- ') + 'x', '- a\n' + rep('\n') + 'x', rep('a|') + '\n' + rep('-|'), '|a'.repeat(60) + '|\n' + '|-'.repeat(60) + '|\n' + rep('|\n'),
            '[a](x ' + rep('"'), Array.from({ length: 1000 }, (_, at) => '`'.repeat(at + 1)).join('a'),
            Array.from({ length: 1000 }, (_, at) => `${' '.repeat(2 * at)}- a`).join('\n')]);
          const depth = (piece) => { let most = 0; const all = [[piece, 1]];
            while (all.length) { const [one, at] = all.pop(); most = Math.max(most, at);
              for (const next of one.c || (one.rows || []).flat(2)) all.push([next, at + 1]); } return most; };
          const pieces = (one) => { let sum = 0; const all = [one];
            while (all.length) { sum++; const next = all.pop(); for (const each of next.c || (next.rows || []).flat(2)) all.push(each); } return sum; };
          console.log(JSON.stringify(cases.map((text) => { const began = performance.now(); const { blocks } = markdown(text);
            return [text.slice(0, 12), performance.now() - began, depth({ c: blocks }), pieces({ c: blocks })]; })));''')
        for name, time, depth, pieces in found:
            self.assertLess(time, 3000, name)
            self.assertLess(depth, 50, name)
            self.assertLess(pieces, 600000, name)

    def test_r23_a_word_without_end_is_drawn_without_kerning(self):
        """With it, a browser takes 11 s to draw one of 500 KB."""
        for text, sign in (('a ' * 5000, 0), ('a\n\n- ' + 'x' * 2001, 1)):
            tray = self.run_page('console.log(JSON.stringify(await draw(input)));', text)
            self.assertEqual(len(under(tray, name='huge')), sign)
        self.assertIn('.huge { font-kerning: none', (ROOT / '.agents/panel/read.css').read_text(encoding='utf-8'))

    def test_r23_what_goes_over_the_limit_is_shown_as_it_was_written(self):
        text = ''.join('- item {}\n'.format(number) for number in range(50000))
        shown = said(self.drawn(text))
        self.assertIn('item 0', shown)
        self.assertIn('- item 49999', shown)


if __name__ == '__main__':
    unittest.main()
