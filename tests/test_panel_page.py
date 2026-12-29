"""The page of the panel (.agents/panel/, and the folder of each module that adds a view to it), read as files: nothing from outside, no markup made from a text, every word in both
languages, the size of each file, and colours that can be read. Every rule looks at all the files that there are."""
import os
from pathlib import Path
import re
import tempfile
import unittest

from panel_support import LIB, ROOT

import events  # noqa: E402
import optional  # noqa: E402
import panel  # noqa: E402
import panel_actions  # noqa: E402
import panel_model  # noqa: E402
import panel_update  # noqa: E402

PLUGGED = [name for name, entry in optional.catalogue().items() if '.agents/lib/panel_{}.py'.format(name) in entry['paths']]
OWN, *MORE = [{path.name: path.read_text(encoding='utf-8') for path in sorted((ROOT / '.agents' / name).iterdir())} for name in ['panel'] + PLUGGED]
FILES = dict(OWN, **{name: text for one in MORE for name, text in one.items()})  # the panel with every view that can be added to it
CODE = {name: text for name, text in FILES.items() if name.endswith('.js')}
WORDS = [name for name in CODE if name.startswith('text')]  # a later view can bring a file of its own with its words
MARKUP = (r'\b(?:inner|outer)HTML\b|insertAdjacentHTML|document\s*\.\s*write|\beval\b|\bFunction\s*\(|createContextualFragment|'
          r'DOMParser|setHTML|srcdoc|javascript:|import\s*\(|set(?:Timeout|Interval)\s*\(\s*[\'"`]')
LANGUAGES = ('es', 'en')

# Which text is read on which surface. A colour that is in neither list has no word on it, and is no word.
TEXTS = ('ink', 'ink-2', 'accent')
SURFACES = ('page', 'panel', 'fill', 'bar', 'feature-wash', 'amendment-wash', 'bad-wash')
LEAST = 4.5
ASKED = r'(?s)\bpage\.(?:get|tell)\((.*?)\)(?:;|,| \|\| |\])'
PAIRS = (('on-accent', 'accent'),)  # a text that is only on its own surface


def words(files=FILES):
    """{language: {key: text}}, from the blocks of the files of words."""
    found = {language: {} for language in LANGUAGES}
    for name in [name for name in WORDS if name in files]:
        for key, *said in re.findall(r"(?m)^  '([^']+)': \['((?:[^'\\]|\\.)*)', '((?:[^'\\]|\\.)*)'\],$", FILES[name]):
            for language, text in zip(LANGUAGES, said):
                if key in found[language]:
                    raise AssertionError('{} is twice'.format(key))
                found[language][key] = text
    return found


def asked(files=FILES):
    """(keys, beginnings of keys that end in a value) that the scripts ask for."""
    keys, starts = set(), set()
    for name, text in [one for one in CODE.items() if one[0] in files]:
        for quote, key in re.findall(r"\b(?:say|count)\(\s*([`'])(.*?)\1", text):
            if quote == '`' and '${' in key:
                starts.add(key.split('${')[0])
            else:
                keys.add(key)
        # A key that is chosen before it is asked for is written whole, between quotes.
        if name not in WORDS:
            keys.update(re.findall(r"'([a-z]+(?:\.[a-z]+)+)'", re.sub(r"\b(?:count|el|svg)\(\s*'[^']*'", '', text)))
    if 'app.js' in files:  # what `whole` says is of one of these
        keys.update(one + end for one in ('reading', 'address', 'refused', 'stopped') for end in ('.title', '.why'))
    return keys, starts


def rules():
    """[(selector, {property: value})] of every style sheet, those inside @media and @container too."""
    found = []
    for name, text in FILES.items():
        if name.endswith('.css'):
            for selector, body in re.findall(r'([^{}]+)\{([^{}]*)\}', re.sub(r'(?s)/\*.*?\*/', '', text)):
                found.append((' '.join(selector.split(';')[-1].split()), dict(
                    (part.strip() for part in line.split(':', 1)) for line in body.split(';') if ':' in line)))
    return found


def colours():
    """{variable: (light, dark)}, each (red, green, blue, opacity) from 0 to 1."""
    def read(said):
        numbers = re.fullmatch(r'rgba\((.*)\)', said)
        if numbers:
            red, green, blue, opacity = [float(one) for one in numbers.group(1).split(',')]
            return red / 255, green / 255, blue / 255, opacity
        return tuple(int(said[at:at + 2], 16) / 255 for at in (1, 3, 5)) + (1.0,)
    root = next(said for selector, said in rules() if selector == ':root')
    one = r'(#[0-9a-f]{6}|rgba\([^)]*\))'
    return {name[2:]: tuple(map(read, re.fullmatch(r'light-dark\({0}, {0}\)'.format(one), said).groups()))
            for name, said in root.items() if name.startswith('--') and 'linear(' not in said and 'px solid var(' not in said}


def contrast(text, surface, below):
    """Of a text on a surface that lets see what is below it."""
    def light(colour):
        parts = [one / 12.92 if one <= 0.04045 else ((one + 0.055) / 1.055) ** 2.4 for one in colour]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    seen = [surface[at] * surface[3] + below[at] * (1 - surface[3]) for at in range(3)]
    low, high = sorted((light(text[:3]), light(seen)))
    return (high + 0.05) / (low + 0.05)


class SafetyTests(unittest.TestCase):
    def test_r1_no_file_names_an_address_outside(self):
        for name, text in FILES.items():
            left = text.replace('http://www.w3.org/2000/svg', '')  # the name of the drawings; nothing is asked there
            self.assertEqual(re.findall(r'(?i)\b(?:https?|wss?|ftp|data|blob):\S*|[\'"(]\s*//[\w.]+', left), [], name)
            self.assertEqual(re.findall(
                r'(?i)@import|@font-face|sendBeacon|XMLHttpRequest|WebSocket|EventSource|serviceWorker', left), [], name)
            for address in re.findall(
                    r'(?:src|href|action)="([^"]*)"|\bfrom \'([^\']*)\'|url\(([^)]*)\)', left):
                self.assertRegex(''.join(address), r"^(?:\.\.?/[\w-]+\.js|'?/[\w./?=-]*'?)$", name)

    def test_r1_only_the_server_of_the_page_is_asked(self):
        """One function asks, and whoever calls it writes the beginning of the address, which is of this server."""
        self.assertEqual([(name, one) for name, text in CODE.items() for one in re.findall(r'\bfetch\b(.{9})', text)],
                         [('app.js', '(address,')])
        self.assertEqual(re.findall(r'\breach\(([^,)]*)', FILES['app.js']), ['address', 'path'])
        self.assertEqual(re.findall(r'(?<![.\w])get\(([^,)]*)', FILES['app.js']), ['address', "'/data'", 'path'])
        addresses = set()
        for name, text in CODE.items():
            self.assertEqual(len(re.findall(r'\bpage\.(?:get|tell)\b', text)), len(re.findall(ASKED, text)), name)
            for asked in re.findall(ASKED, text):
                addresses.update(re.findall(r'(?:^|[?:] |\bway\()[`\'](/\w*)', asked))
                self.assertEqual(re.findall(r'\$\{(?!encodeURIComponent\()', asked), [], name)
        self.assertIn('}?${new URLSearchParams(', FILES['act-known.js'])  # so does `way`
        self.assertEqual(addresses, {'/report', '/spec', '/line', '/agents', '/measures', '/modules',
                                     '/plan', '/update', '/difference', '/action', '/act', '/look', '/tip', '/orders', '/order', '/create', '/place'})

    def test_r1_every_file_is_served_and_every_file_that_is_asked_for_is_there(self):
        self.assertEqual(sorted(path.name for path, _ in panel.PAGES.values()), sorted(FILES))
        self.assertEqual(len(FILES), len(OWN) + sum(map(len, MORE)), 'two files with one name')
        with tempfile.TemporaryDirectory() as folder:
            there = Path(folder)
            for name in ('a.js', 'b.css', '.hidden.js', 'c.txt'):
                (there / name).touch()
            (there / 'link.js').symlink_to('/etc/hosts')
            (there / 'folder.js').mkdir()
            os.mkfifo(str(there / 'pipe.js'))
            self.assertEqual(panel.pieces(there), ['a.js', 'b.css'])
        self.assertLessEqual({'index.html', 'style.css', 'app.js', 'draw.js', 'projects.js', 'text.js'}, set(FILES))
        for name, text in FILES.items():
            here = OWN if name in OWN else next(one for one in MORE if name in one)
            for ours, beside, above in re.findall(r'(?:src|href)="/([^"]*)"|\bfrom \'\./([^\']*)\'|\bfrom \'\.\./([^\']*)\'', text):
                self.assertIn(beside or ours or above, here if beside else OWN, name)

    def test_r19_nothing_can_become_markup(self):
        for name, text in FILES.items():
            self.assertEqual(re.findall(MARKUP, text), [], name)
            self.assertEqual(re.findall(r'(?i)<[a-z][^>]*\s(?:on\w+|style)\s*=', text), [], name)
        for name, text in CODE.items():
            self.assertEqual(re.findall(r'(?i)setAttribute(?:NS)?\(\s*[\'"`](?:on|style)|'
                                        r'[{,]\s*[\'"]?on(?!(?:e|ly|ce)\b)[a-z]{2,}[\'"]?\s*:', text), [], name)
            self.assertEqual(re.findall(r'[\'"`]\s*</?[a-z]\w*[\s/>]', text), [], name)
        self.assertIn('if (/^(on|style$)/i.test(name)) throw', FILES['draw.js'])  # an attribute whose name is a value

    def test_r19_the_page_has_no_code_nor_style_of_its_own(self):
        for script in re.findall(r'(?s)<script([^>]*)>(.*?)</script>', FILES['index.html']):
            self.assertRegex(script[0], r'\bsrc="/')
            self.assertEqual(script[1].strip(), '')
        self.assertNotIn('<style', FILES['index.html'])

    def test_r19_the_secret_is_kept_only_in_the_address(self):
        for name, text in CODE.items():
            self.assertEqual(re.findall(r'sessionStorage|document\.cookie|indexedDB|console\.', text), [], name)
            for kept in re.findall(r'localStorage\.setItem\((.*)', text):
                self.assertNotIn('secret', kept.lower(), name)


class WordTests(unittest.TestCase):
    def test_r20_every_text_is_in_both_languages_with_the_same_values(self):
        said = words()
        self.assertGreater(len(said['es']), 50)
        self.assertEqual(set(said['es']), set(said['en']))
        lines = sum(len(re.findall(r"(?m)^  '[^']+':", FILES[name])) for name in WORDS)
        self.assertEqual(lines, len(said['es']), 'a line of words that cannot be read')
        for key, text in said['es'].items():
            self.assertTrue(text and said['en'][key], key)
            self.assertEqual(sorted(re.findall(r'\{\w+\}|\*\*', text)), sorted(re.findall(r'\{\w+\}|\*\*', said['en'][key])), key)
            for one in (text, said['en'][key]):  # `[one|more]`, whole and only where there is a number to choose by
                left = re.sub(r'\[[^][|]*\|[^][|]*\]', '', one)
                self.assertNotRegex(left, r'[][|]', key)
                self.assertTrue(left == one or '{n}' in one, key)

    def test_r20_every_key_that_is_used_exists_and_every_key_is_used(self):
        known = set(words()['es'])
        keys, starts = asked()
        self.assertEqual(keys - known, set())
        self.assertEqual([start for start in starts if not any(key.startswith(start) for key in known)], [])
        self.assertEqual([key for key in sorted(known - keys)
                          if not any(start and key.startswith(start) for start in starts)], [])

    def test_r20_everything_that_the_data_can_say_has_its_words(self):
        said, source = set(words()['es']), {path.name: path.read_text(encoding='utf-8') for path in LIB.glob('panel_*.py')}
        self.assertLessEqual({'stage.' + stage for stage in panel_model.STAGES}, said)
        kinds = set(re.findall(r"\badd\('(\w+)', (?:item|branch)", source['panel_model.py']))
        self.assertEqual(len(kinds), 3)
        self.assertLessEqual({'waiting.' + kind for kind in kinds}, said)
        codes = set(re.findall(r"notes\.(?:add|attempt)\(\s*'(\w+)'", ''.join(source.values()))) | {'broken'}
        self.assertGreater(len(codes), 10)
        self.assertEqual({'problem.' + code for code in codes} - said, set())
        states = {'origin', 'current', 'behind', 'ahead', 'not known', 'no record'}
        for state in states:
            self.assertIn("'{}'".format(state), source['panel_framework.py'])
        self.assertEqual({'framework.' + state for state in states} - said, set())

    def test_r2_r4_r8_every_word_that_the_server_can_send_of_an_action_has_its_text(self):
        """Taken from the code that sends them, so that a new one without its words is noticed here."""
        def found(pattern, *names):
            return {''.join(one) for name in names for one in re.findall(pattern, (LIB / (name + '.py')).read_text(encoding='utf-8'))} - {''}
        said, rows, same = set(words()['es']), panel_actions.ACTIONS, dict(re.findall(r"(?m)^TEXT\['([^']+)'\] = TEXT\['([^']+)'\]", FILES['text-act.js']))
        self.assertEqual(set(same.values()) - said, set())
        said |= set(same)
        sends = 'panel_actions', 'panel_run', 'panel_update', 'panel_decide', 'panel_orders', 'panel_create', 'panel_add'
        whys = found(r"Refused\('(\w+)'()|Refused\('(\w+)' if .* else '(\w+)'\)|why='(\w+)'", *sends) | found(r"raise ValueError\('(\w+)'\)", 'panel_update')
        whys |= {'turn', 'unverified', 'begun', *(why for row in rows.values() for why in row.whys.values())}
        self.assertEqual(whys, {'request', 'action', 'value', 'name', 'code', 'closing', 'gone', 'busy', 'done', 'turn', 'system', 'release', 'moved', 'changed', 'large',
                                'checkout', 'origin', 'record', 'plan', 'folder', 'ahead', 'needs', 'other',
                                'list', 'tool', 'apart', 'spec', 'team', 'old', 'factory', 'main', 'unanswered', 'stage', 'unapproved', 'approved', 'unread', 'text', 'tip',
                                'queued', 'verified', 'unverified', 'tasks', 'sign',
                                'answered', 'minutes', 'cli', 'session', 'order', 'over', 'unfinished', 'begun', 'strange', 'unsure', 'unasked', 'silent'})
        self.assertEqual({'act.why.' + why for why in whys - {'order', 'unfinished'} | {'again', 'refused', 'silent'}} - said, set())  # and those of the page
        states = found(r"'state': '(\w+)'|\bstate='(\w+)'", *sends[:-3]) | found("if alone else '(\\w+)'", 'panel_actions')
        for one in ("state, seconds = '(\\w+)'", "state, seconds = .* '(\\w+)' if late", "state, seconds = .* else '(\\w+)', round"):
            states |= found(one, 'panel_run')
        self.assertEqual(states, {'waiting', 'running', 'pass', 'fail', 'limit', 'lost', 'refused'})
        opens = found(r"_one\('(\w+)'", 'panel_open') | found(r"'what': '(\w+)'", 'panel_decide')
        self.assertEqual(opens, {'order', 'verification', 'unfinished', 'unknown', 'session', 'log', 'tasks'})
        self.assertLessEqual({one for waits in panel_update.WAITS.values() for one in waits}, opens)
        lost = found(r"None if on else \('(\w+)'", 'panel_hooks') | found(r"return '(\w+)', |else \('(\w+)', None", 'update_text')
        self.assertEqual(lost, {'off', 'version', 'insight', 'program', 'unreadable'})  # of the last, its reason is sent
        kinds = found(r"\bkind='(\w+)'", 'panel_update')
        self.assertEqual(kinds, {'text', 'binary', 'large', 'blocked'})
        reasons = found(r"'conflict', '([^']+)'|if 'accepted' in installed else '([^']+)'", 'update') | found(r"            return '([^']+)'|    return '(not [^']+)'", 'update_files')
        self.assertTrue(len(reasons) > 7 and reasons >= set(panel_update.BLOCKED), reasons)
        self.assertEqual(found(r"  reason = \(?'([^']+)'", 'update'), {'module {} not selected'})
        self.assertIn('/^module ', FILES['act-parts.js'])
        self.assertEqual({start + one for start, all_ in (
            ('act.', states - {'pass'} | set(panel_update.FILES.values())), ('open.', opens), ('open.log.', lost - {'unreadable'}), ('act.kind.', kinds - {'text'}), ('reason.', reasons),
            ('act.name.', rows), ('act.sure.', rows)) for one in all_} - said, set())

    def test_r20_no_view_has_words_of_its_own(self):
        for name in set(CODE) - set(WORDS):
            # Without the comments, what is thrown, the classes, what is compared and the paths.
            text = re.sub(r"(?m)^\s*(?://|/?\*).*$|\s//\s.*$|throw new Error\(.*|\bclass: .*? \}|=== '[^']*'|'\./[^']*'", '', CODE[name])
            self.assertEqual([one for one in re.findall(r"'([^'\n]*)'|>([^<{}]+)</", text)
                              if re.search(r'[^\W\d_]{2,} [^\W\d_]{2,}', ''.join(one)) and
                              one[0].replace('event.', '') not in events.KNOWN], [], name)


class LookTests(unittest.TestCase):
    def test_r20_every_file_is_within_its_size_and_the_module_within_its_own(self):
        for name, text in FILES.items():
            self.assertLessEqual(len(text.encode('utf-8')), 20000, name)
        paths = optional.catalogue()['panel']['paths']
        self.assertIn('.agents/panel/', paths)
        for name, limit in (('panel', 579836), ('measures', 60000)):
            files = {path for one in optional.catalogue()[name]['paths'] for path in ([ROOT / one] if not one.endswith('/') else (ROOT / one).rglob('*'))}
            self.assertLess(sum(path.stat().st_size for path in files if path.is_file()), limit, name)

    def test_r20_each_text_can_be_read_on_each_surface_in_light_and_dark(self):
        known = colours()
        for mode in (0, 1):
            for surface in SURFACES:
                for text in TEXTS:
                    for below in ('page', 'panel'):
                        found = contrast(known[text][mode], known[surface][mode], known[below][mode])
                        self.assertGreaterEqual(found, LEAST, '--{} on --{}, {}: {:.2f}'.format(
                            text, surface, ('light', 'dark')[mode], found))
            for text, surface in PAIRS:
                self.assertGreaterEqual(contrast(known[text][mode], known[surface][mode], known['page'][mode]), LEAST, (text, mode))

    def test_r20_a_word_never_wears_a_colour_that_only_marks(self):
        """What the test of the contrast needs: every colour is a variable of the lists, and none is made fainter."""
        surfaces = {'var(--{})'.format(name) for name in SURFACES}
        for selector, said in rules():
            if selector.startswith(':root'):
                continue
            for value in said.values():
                self.assertNotRegex(value, r'#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|color-mix', selector)
            if 'color' in said and said['color'] not in ('inherit', 'currentColor'):
                marks = all(re.search(r'\.icon\b[^ ]*$|\.waiting \.verification$', one) for one in selector.split(','))
                pair = [said['color'], said.get('background')] in [['var(--{})'.format(name) for name in one] for one in PAIRS]
                if not marks and not pair:
                    self.assertIn(said['color'], {'var(--{})'.format(name) for name in TEXTS}, selector)
            behind = said.get('background', said.get('background-color', 'none'))
            if behind in {'var(--{})'.format(surface) for _, surface in PAIRS} and 'color' in said:
                self.assertIn((said['color'], behind), {('var(--{})'.format(text), 'var(--{})'.format(surface)) for text, surface in PAIRS}, selector)
            elif behind not in surfaces | {'none', 'transparent'}:
                self.assertRegex(selector, r'\.dot$|::(?:before|after)$', behind)  # a mark, without words
            self.assertIn(said.get('opacity', '1'), ('0', '1'), selector)


if __name__ == '__main__':
    unittest.main()
