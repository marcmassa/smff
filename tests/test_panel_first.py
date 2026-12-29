"""The first view (.agents/panel/projects.js) and how the page asks for its data (app.js), run with node: what a person reads of
each project, in both languages, and when the page asks again."""
import unittest

from panel_page import VIEWS, PageTest, answers, said, under
from panel_support import NOON, item, raw, told

import panel_model  # noqa: E402
import panel_swarm  # noqa: E402

A, S = 'a' * 40, 's' * 12

# The tree of the page, with as much of a document as `renew` of draw.js uses.
DOCUMENT = r'''
class Real extends Element {
  constructor(tag) { super(tag); Object.assign(this, { localName: tag, nodeName: tag, nodeType: 1, parent: null }); this.dataset = {}; }
  get childNodes() { return this.c; }
  get children() { return this.c.filter((one) => one.nodeType === 1); }
  get firstChild() { return this.c[0] ?? null; }
  get attributes() { return Object.entries(this.given).map(([name, value]) => ({ name, value })); }
  hasAttribute(name) { return name in this.given; }
  removeAttribute(name) { delete this.given[name]; }
  append(...more) { for (const one of more) this.insertBefore(one, null); }
  insertBefore(one, next) {
    one.remove();
    this.c.splice(next ? this.c.indexOf(next) : this.c.length, 0, one);
    one.parent = this;
  }
}
class Said extends Text { constructor(said) { super(said); Object.assign(this, { nodeType: 3, nodeName: '#text', parent: null }); }
  get data() { return this.said; } set data(value) { this.said = value; } }
for (const kind of [Real, Said]) {
  Object.defineProperty(kind.prototype, 'nextSibling', { get() { return this.parent?.c[this.parent.c.indexOf(this) + 1] ?? null; } });
  kind.prototype.contains = function contains(one) { return one === this || Boolean(this.c?.some((child) => child.contains(one))); };
  kind.prototype.remove = function remove() { if (this.parent) this.parent.c.splice(this.parent.c.indexOf(this), 1); this.parent = null; };
}
const places = {};
const heard = {};
Object.assign(document, { documentElement: { dataset: {} }, hidden: false, activeElement: null, body: null, createElement: (tag) => new Real(tag),
  createElementNS: (_, tag) => new Real(tag), createTextNode: (words) => new Said(words), querySelectorAll: () => [],
  getElementById: (id) => (places[id] ??= new Real('div')), addEventListener: (name, work) => { (heard[name] ??= []).push(work); } });
globalThis.addEventListener = (name, work) => { (heard[name] ??= []).push(work); };
globalThis.location = { hash: input.hash ?? '#secret/projects' };
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
globalThis.scrollTo = () => {};
globalThis.setInterval = () => 0;
let now = input.now * 1000;
Date.now = () => now;
let timers = [];
globalThis.setTimeout = (work, wait) => { const timer = { work, wait }; timers.push(timer); return timer; };
globalThis.clearTimeout = (timer) => { timers = timers.filter((one) => one !== timer); };
const asked = [];
/** Each answer: {status, body, takes}, or null when nobody answers. The last one stays. */
globalThis.fetch = async (path, { headers }) => {
  asked.push([path, headers['X-Panel-Secret'], (now - input.now * 1000) / 1000]);
  const answer = input.answers.length > 1 ? input.answers.shift() : input.answers[0];
  if (!answer) throw new TypeError('nobody answers');
  now += (answer.takes || 0) * 1000;
  return { status: answer.status || 200, ok: (answer.status || 200) < 400, json: async () => answer.body };
};
const settled = async () => { for (let turn = 0; turn < 40; turn += 1) await Promise.resolve(); };
const shown = (id) => structuredClone(flat(places[id])); // as it is now
/** Waits for the next question, and gives how long the page waited. */
async function next() {
  const [timer] = timers.splice(0, 1);
  if (!timer) return null;
  now += timer.wait;
  await timer.work();
  await settled();
  return timer.wait / 1000;
}
'''


def project(root, now=NOON, framework=None, **parts):
    """A project as `/data` gives it."""
    found = raw(root=root, name=root[1:], **parts)
    [data] = answers(now, found)['data']['projects']
    return dict(data, git=found['git'], worktrees=found['worktrees'], problems=found['problems'], skipped=found['skipped'], reports=[],
                waiting=panel_model.waiting(found), framework=framework)


def ran(result, begun=NOON - 600, ended=NOON - 300, branch='main', commit=A):
    return {'commit': commit, 'branch': branch, 'result': result, 'from': begun, 'to': ended, 'tree': None}


def checked(*results, still=()):
    return {'results': list(results), 'open': list(still), 'queued': [], 'merging': []}


def commit(at=NOON - 60):
    return {'id': A, 'parents': [], 'at': at, 'on': 'main', 'text': 'work', 'names': []}


class FirstTest(PageTest):
    def draw(self, *projects, language='en', opened=()):
        """{name: the row}, the sentence and what waits."""
        view = self.run_page('''
Object.defineProperty(globalThis, 'navigator', { value: { languages: [input.language] }, configurable: true });
const { acts, projects } = await import('./projects.js');
for (const root of input.opened) acts.open({ root });
console.log(JSON.stringify(['div', {}, ...projects(input.data, input.now).map(flat)]));
''', {'now': NOON, 'language': language, 'data': {'projects': list(projects)}, 'opened': list(opened)})
        rows = {row[1]['data-key'][1:]: row for row in under(view, name='project')}
        return rows, said(under(view, name='say')[0]), under(view, name='waiting')[0]

    def fact(self, row, kind):
        return under(row, name=kind)[0]

    def test_r6_the_last_verification_of_each_project_is_told_as_it_was(self):
        still = {'commit': A, 'branch': 'main', 'from': NOON - 90, 'alive': False}
        rows = self.draw(project('/good', verifications=checked(ran('fail', NOON - 900, NOON - 800), ran('pass'))),
                         project('/bad', verifications=checked(ran('pass', NOON - 900, NOON - 800), ran('fail'))),
                         project('/cut', verifications=checked(ran('pass'), still=[still])),
                         project('/open', verifications=checked(ran('fail'), still=[dict(still, alive=True)])),
                         project('/lost', verifications=checked(still=[dict(still, alive=None)])),
                         project('/none'))[0]
        self.assertEqual({name: said(self.fact(row, 'verified')) for name, row in rows.items()}, {
            'good': 'Verificationpassed5 min. ago', 'bad': 'Verificationfailed5 min. ago', 'cut': 'Verificationinterrupted1 min. ago',
            'open': 'Verificationrunning 1:30the last one failed', 'lost': 'Verificationmay still be running1 min. ago',
            'none': 'Verificationnot recorded'})
        self.assertEqual([[one[1]['class'] for one in under(self.fact(rows[name], 'verified'), 'svg')] for name in ('good', 'bad', 'cut')],
                         [['icon good'], ['icon bad'], ['icon bad']])

    def test_r6_what_waits_for_a_person_is_listed_with_since_when_and_if_that_is_deduced(self):
        ready = item('F-1', 'spec_ready')
        moved = told(NOON - 7200, 'feature transitioned', feature='F-1', **{'from': 'pending', 'to': 'spec_ready'})
        sure = project('/sure', features=[ready], events=[moved], verifications=checked(ran('fail')),
                       branches=[{'name': 'main', 'feature': None, 'commits': 0, 'first': None, 'tip': A}])
        guess = dict(project('/guess'), waiting=[dict(sure['waiting'][0], source='deduced', title='Other')])
        _, sentence, waits = self.draw(sure, guess)
        self.assertEqual(sorted(said(one) for one in under(waits, 'li')), sorted([
            'F-1Approve the spec · sure · 2 hr. ago', 'mainVerification failed · sure · 5 min. ago',
            'OtherApprove the spec · guess · 2 hr. ago, deduced']))
        self.assertIn('3 things wait for a person.', sentence)
        _, sentence, waits = self.draw(project('/calm'), language='es')
        self.assertEqual((said(waits)[:14], under(waits, 'li')), ('Nada pendiente', []))
        self.assertIn('Nada espera a una persona.', sentence)

    def test_r7_the_opening_sentence_counts_the_projects_that_are_behind(self):
        def state(name, behind=0, changed=0):
            return {'state': name, 'behind': behind, 'changed': changed, 'unknown': 0, 'version': None}
        rows, sentence, _ = self.draw(project('/a', framework=state('current')), project('/b', framework=state('behind', 3, 1)),
                                      project('/c', framework=state('behind', 1)))
        self.assertIn('The framework is up to date in 1 and behind in 2.', sentence)
        self.assertEqual([said(self.fact(rows[name], 'framework')) for name in 'abc'],
                         ['Frameworkup to date', 'Frameworkbehindby 3 files1 changed hereUpdate…', 'Frameworkbehindby 1 fileUpdate…'])

    def test_r4_only_a_project_that_is_known_to_be_behind_is_said_to_be(self):
        for name, called in (('behind', True), ('ahead', False), ('not known', False)):
            state = {'state': name, 'behind': 2, 'changed': 0, 'unknown': 0, 'version': None, 'files': {'behind': ['a.py', 'b.py']}}
            row = said(self.draw(project('/a', framework=state), opened=['/a'])[0]['a'])
            self.assertEqual(('2 files behind' in row, 'by 2 files' in row, row.count('2 files different')), (called, called, 0 if called else 2), name)

    def test_r24_the_row_has_the_way_to_the_agents_that_work_now(self):
        lines = [told(NOON - 60 + number, 'agent started', session=S, id=str(number), type='worker') for number in range(2)]
        rows = self.draw(project('/busy', events=lines, log='/l'), project('/idle'))[0]
        [working] = under(rows['busy'], name='working')
        self.assertEqual((said(working), under(working, 'button')[0][1]['data-do']), ('2 agents working', 'team'))
        self.assertEqual(under(rows['idle'], name='working'), [])

    def test_r9_what_could_not_be_read_is_never_zero_nor_nothing(self):
        lost = [{'code': 'history', 'where': '/lost', 'why': 'git log took more than 20 seconds'}]
        tree = {'path': '/lost', 'name': 'lost', 'branch': 'main', 'head': A, 'uncommitted': None, 'there': True}
        for language, expected, empty in (
                ('en', ('commits not read', 'changes not read', 'not read'), ('commit 1 min. ago', 'nothing uncommitted')),
                ('es', ('commits sin leer', 'cambios sin leer', 'sin leer'), ('commit hace 1 min', 'nada sin commit'))):
            rows = self.draw(project('/lost', problems=lost, worktrees=[tree]),
                             project('/well', commits=[commit()], worktrees=[dict(tree, uncommitted=0)]), language=language, opened=['/lost'])[0]
            meta = under(rows['lost'], name='meta')[0]
            self.assertEqual([said(one) for one in meta[2:]], list(expected[:2]))
            self.assertIn(expected[2], said(self.fact(rows['lost'], 'rhythm')))
            self.assertEqual(under(rows['lost'], name='days'), [], 'no zero for each of the 14 days')
            self.assertEqual([said(one) for one in under(rows['well'], name='meta')[0][2:]], list(empty))

    def test_r9_r11_a_verification_without_a_beginning_has_no_length(self):
        rows = self.draw(project('/other', verifications=checked(ran('pass', None))), project('/ours', verifications=checked(ran('pass'))), opened=['/other', '/ours'])[0]
        self.assertNotIn('took', said(rows['other']))
        self.assertIn(', took 5 min', said(rows['ours']))

    def test_r11_every_line_of_the_log_that_was_skipped_is_told(self):
        for skipped, words in (({'events': 40, 'versions': 900}, '940 lines of the log are not understood and were skipped.'),
                               ({'lines': 1}, '1 line of the log is not understood and was skipped.')):
            self.assertIn(words, said(self.draw(project('/p', skipped=skipped), opened=['/p'])[0]['p']))
        self.assertNotIn('skipped', said(self.draw(project('/p', skipped={}), opened=['/p'])[0]['p']))

    def test_r4_r9_a_project_that_is_slow_says_of_when_it_is_and_a_first_reading_is_no_failure(self):
        first = {'root': '/new', 'name': 'new', 'problems': [], 'reports': [], 'reading': True}
        late = dict(project('/old', commits=[commit()]), late=NOON - 300)
        for language, words, old in (('en', 'It is being read for the first time.', 'It takes long to read: what you see is from '),
                                     ('es', 'Se está leyendo por primera vez.', 'Tarda en leerse: lo que ves es de las ')):
            rows, sentence, _ = self.draw(first, late, language=language)
            self.assertIn(words, said(rows['new']))
            self.assertIn(old, said(rows['old']))
            self.assertTrue(under(rows['old'], name='stages'), 'with what is known of it')
            self.assertNotIn({'en': 'cannot be read', 'es': 'no se puede'}[language], sentence)


class AskTest(PageTest):
    OWN = DOCUMENT

    def page(self, script, *replies, **given):
        return self.run_page("await import('./app.js');\nawait settled();\n" + script, dict({'now': NOON, 'language': 'en', 'answers': list(replies)}, **given))

    def test_r15_a_change_is_seen_within_5_seconds_and_no_question_is_asked_over_another(self):
        body = {'projects': [project('/one')]}
        waits, asked = self.page('''
const waits = [await next(), await next(), await next()];
console.log(JSON.stringify([waits, asked]));
''', {'body': body}, {'body': body, 'takes': 2}, {'body': body, 'takes': 9}, {'body': body})
        self.assertEqual(waits, [4.6, 1, 1], 'less when the answers take long, and at least one second of rest')
        self.assertEqual([one[:2] for one in asked], [['/data', 'secret']] * 4)
        for takes in (0, .3, 1, 1.8, 2):  # what changes just after a question is in the next answer
            [wait] = self.page('console.log(JSON.stringify([await next()]));', {'body': body, 'takes': takes})
            self.assertLessEqual(takes + wait + takes, 5)
        self.assertEqual(self.page('''
document.hidden = true;
await next();
const hidden = [asked.length, timers.length];
document.hidden = false;
heard.visibilitychange[0]();
await settled();
console.log(JSON.stringify([hidden, asked.length, timers.length]));
''', {'body': body}), [[1, 0], 2, 1], 'not while nobody looks, and at once when somebody does')

    def test_r15_the_page_shows_the_last_answer_and_says_when_the_panel_stops_and_comes_back(self):
        def at_work(status):
            return {'body': {'projects': [project('/one', features=[item('F-1', status, approval={'by': 'Ana', 'at': NOON, 'digest': None, 'reference': 'yes', 'commit': A})])]}}
        seen = self.page('''
const seen = [];
const look = () => seen.push([shown('bar'), shown('notice'), shown('view')]);
look();
for (let turn = 0; turn < 3; turn += 1) { await next(); look(); }
console.log(JSON.stringify(seen));
''', at_work('spec_ready'), at_work('in_progress'), None, at_work('done'))
        placed = [[said(one) for one in under(view, name='stage') if 'zero' not in one[1]['class']] for _, _, view in seen]
        self.assertEqual(placed, [['Ready1'], ['Building1'], ['Building1'], ['In main1']])
        self.assertEqual([said(under(bar, name='live')[0]) for bar, _, _ in seen], ['Live', 'Live', 'Not connected', 'Live'])
        self.assertEqual([said(notice)[:29] for _, notice, _ in seen], ['', '', 'The panel does not answer. It', ''])

    def test_r19_a_secret_that_is_refused_is_said_and_not_asked_again(self):
        self.assertEqual(self.page("console.log(JSON.stringify([shown('view')[2][3][2], timers.length]));", {'status': 403}),
                         ['This key no longer works', 0])

    def test_r4_the_other_views_say_which_projects_are_slow(self):
        late, first = dict(project('/old'), late=NOON - 300), {'root': '/new', 'name': 'new', 'problems': [], 'reading': True}
        notice = self.page("console.log(JSON.stringify(shown('notice')));", {'body': {'projects': [late, first, project('/well')]}},
                           {'body': {'projects': [{'root': '/old', 'timeline': []}, {'root': '/new'}, {'root': '/well', 'timeline': []}]}}, hash='#secret/line')
        [one, other] = under(notice, 'p')
        self.assertIn('old. It takes long to read: what you see is from ', said(one))
        self.assertEqual(said(other), 'new. It is being read for the first time.')


class NotesTest(PageTest):
    OWN = VIEWS

    def test_r9_r16_the_measures_say_what_they_leave_out_and_what_is_deduced(self):
        def merge(number, first):
            return {'commit': str(number) * 40, 'at': NOON - number, 'text': "Merge branch 'feat/{}'".format(number), 'tip': str(number) * 39 + 'f', 'commits': 1,
                    'branch': 'feat/{}'.format(number), 'first': first, 'names': ['F-{}'.format(min(number, 3))]}
        found = raw(features=[item('F-{}'.format(number), 'done') for number in (1, 2, 3)], log='/l',
                    merges=[merge(1, NOON - 900), merge(2, None), merge(3, NOON - 900), merge(4, NOON - 900)],
                    events=[told(NOON - 60, 'agent started', session=S, id='x', type='worker')],
                    verifications=checked(ran('pass'), ran('pass', branch=None, commit='b' * 40)))
        for language, words in (('en', ('Without a known first commit or closure: 2.', 'Of a branch that is not known, and maybe its first: 1.', 'With their kind deduced: 2.', 'Without a recorded end, and their time not counted: 1.')),
                                ('es', ('Sin primer commit o cierre conocidos: 2.', 'De una rama que no se sabe, y pudo ser su primera: 1.', 'Con su tipo deducido: 2.', 'Sin final registrado, y sin contar su tiempo: 1.'))):
            shown = self.run_page("say([await show('measures')]);", answers(NOON + 60, found, language=language))[0]
            for one in words:
                self.assertIn(one, said(shown))


if __name__ == '__main__':
    unittest.main()
