"""The check that a tasks.md is finished; standard library only."""
import re

QUOTE = re.compile(r'^\s*(?:>\s?)+')
CHECKBOX = re.compile(r'^\s*(?:(?:[-*+]|\d+[.)])\s*)?\[(.?)\](?!\()\s*(.*)$')
TASK_ID = re.compile(r'^(?:\*\*|__)?(T\d+(?:\.\d+)*)\b')
BARE_TASK = re.compile(r'^\s*(?:(?:[-*+]|\d+[.)])\s+)?(?:\*\*|__)?T\d+(?:\.\d+)*(?:\*\*|__)?'
                       r'(?:\s|[:\u2014\u2013-]|$)')
HIDDEN_TASK = re.compile(r'\[.?\]|\bT\d+\b')
COMMENT = re.compile(r'<!--.*?(?:-->|\Z)', re.DOTALL)


def _visible_lines(tasks_text):
    """Reject tasks hidden in HTML comments; read blockquoted lines like any other."""
    for comment in COMMENT.findall(tasks_text):
        if HIDDEN_TASK.search(comment):
            raise ValueError('task declarations must not be hidden in HTML comments')
    return [QUOTE.sub('', line) for line in COMMENT.sub('', tasks_text).splitlines()]


def validate_tasks(tasks_text):
    """Every checkbox must be a finished, identified task; nothing is skipped silently."""
    seen = set()
    unfinished = []
    for line in _visible_lines(tasks_text):
        checkbox = CHECKBOX.match(line)
        if not checkbox:
            if BARE_TASK.match(line):
                raise ValueError('task declaration has no checkbox: ' + line.strip())
            continue
        identifier = TASK_ID.match(checkbox.group(2))
        if not identifier:
            raise ValueError('malformed task declaration: ' + line.strip())
        task = identifier.group(1)
        if task in seen:
            raise ValueError('duplicate task identifier: ' + task)
        seen.add(task)
        if checkbox.group(1) not in ('x', 'X'):
            unfinished.append(task)
    if not seen:
        raise ValueError('no required tasks found')
    if unfinished:
        raise ValueError('unfinished required tasks: ' + ', '.join(unfinished))
