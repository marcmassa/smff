"""FEAT-023 R3. Every project in two copies. It takes as long as half of test_twins, so it is a suite of its own."""
import unittest

from test_twins import plan, python, run, script
from twins import check, projects


class Parity(unittest.TestCase):
    def test_r3_parity_projects_are_exercised(self):
        data = plan('normal')
        for fixture in sorted(projects.PROJECTS - {'normal', 'empty', 'link'}):
            kind = 'hostile' if fixture in ('log-link', 'runs', 'fifo') else 'broken'
            if fixture in ('no-git', 'git-names'):
                kind = 'normal'
            data['cases'].append(dict(name='project-' + fixture, kind=kind, project=fixture))
        # Ask real questions about the copies, including the broken repo. Neither reader opens a FIFO.
        left = python('p=P("feature_list.json"); sys.stdout.buffer.write(p.read_bytes() if p.is_file() else b"")')
        right = script('if test -f feature_list.json; then cat feature_list.json; fi')
        check(data, python=left, rust=right)


if __name__ == '__main__':
    run()
