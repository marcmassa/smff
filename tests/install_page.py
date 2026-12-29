"""Reads .agents/INSTALL.md for its tests: the steps, their commands, and what each one says that it prints."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / '.agents/INSTALL.md').read_text(encoding='utf-8')
STEP = re.compile(r'^## (\d+)\. (.+)$', re.M)
FENCE = re.compile(r'^```[^\n]*\n(.*?)^```', re.M | re.S)
SPAN = re.compile(r'`([^`]+)`')
MARKER = re.compile(r'^<!-- smff:write (.*) -->$')
SENTENCE = re.compile(r'(?:[^`.:;]|`[^`]*`)*')  # up to the first stop outside a code span


def flat(text):
    return ' '.join(text.split())


def prose(text):
    """The text without its fenced blocks, as one line: a code span may wrap."""
    return flat(FENCE.sub('', text))


def steps(text):
    """[(number, title, body)] of each `## <n>. <title>` section, in the order of the page."""
    found = list(STEP.finditer(text))
    ends = [match.start() for match in found[1:]] + [text.find('\n## ', found[-1].end()) % len(text)]
    return [(int(match.group(1)), match.group(2), text[match.end():end]) for match, end in zip(found, ends)]


def section(title):
    start = PAGE.index('\n## ' + title + '\n') + 1
    end = PAGE.find('\n## ', start + 1)
    return PAGE[start:end if end > 0 else len(PAGE)]


def row(title, first):
    """The table row of a section whose first cell is `first`."""
    return next(line for line in section(title).splitlines() if line.startswith('| {} |'.format(first)))


def bullets(body):
    return [flat(item) for item in re.findall(r'^- (.*(?:\n  .*)*)', body, re.M)]


def promised(body, project, start='Done when'):
    """Patterns of what the sentence from `start` says the step prints, and whether it says that all exit 0."""
    text = prose(body)
    sentence = SENTENCE.match(text, text.index(start)).group()
    patterns = []
    for span in SPAN.findall(sentence):
        pattern = re.escape(span).replace(re.escape('<project>'), re.escape(str(project)))
        patterns.append(pattern.replace(re.escape('<n>'), r'\d+').replace(re.escape('...'), '.*'))
    return patterns, bool(re.search(r'exits? 0', sentence))
