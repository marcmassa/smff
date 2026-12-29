"""Remove one guard in the private Rust checkout and require the specific R2 case to fail."""
from pathlib import Path
import runpy
import unittest

import test_rs_proofs as p

random_suite = runpy.run_path(str(Path(__file__).with_suffix('').with_suffix('.random.py')))['Stories']


def mutations(corrections=None, omissions=None, delivery=None):
    p.build()
    cases = [
        ('receipt', 'proofs', 'if got.is_none()', 'if false', 'received'),
        ('whole omission', 'proofs', 'let mut why = lost.why.unwrap_or_default();', 'let mut why = String::new();', 'lost'),
        ('partial omission', 'proofs', 'if !lost.files.is_empty()', 'if false', 'owner'),
        ('old branch', 'proofs', 'if let Some(r) = reviewed {', 'if let Some(r) = reviewed.filter(|_| false) {', 'single'),
        ('other files', 'proofs', '&& field(r, "code") != code(root, None)?', '&& false', 'files'),
        ('full required', 'proofs', 'kept.retain(|_, r| !full || r.full == Some(true));', '', 'r5_r6_pass'),
        ('record claim', 'records', 'if only && !files.is_empty()', 'if false', 'r7_review'),
        ('branch moved', 'records', '&& work(root, name, s.named)?', '&& false && work(root, name, s.named)?', 'r7_review'),
        ('start', 'proofs', '&branch_name, since, &mut left)?', '&branch_name, None, &mut left)?', 'since'),
        ('wrong digest', 'proofs', '&& digest != code(root, Some(seen))?', '&& false', 'digest'),
    ]
    if corrections:
        cases = [
            ('first path only', 'records', 'all.files.into_iter()', 'all.files.into_iter().take(1)', 'all_files'),
            ('unmerged', 'places', 'if (!prior ||', 'if false && (!prior ||', 'unmerged'),
            ('old revision', 'places', 'else if let Some(id) = seen', 'else if false && let Some(id) = seen', 'revision'),
            ('last branch', 'places', 'let previous = match last {', 'let previous = match last.filter(|_| false) {', 'branch'),
            ('changed proof', 'records', 'safe_fs::replace_if_unchanged(root, &self.name, self.original.as_deref(), &text)',
             'safe_fs::replace(root, &self.name, text.as_bytes())', 'r7_changed'),
            ('not main', 'proofs', 'mains.iter().any(|p| p.1 == id) && ', '', 'not_main'),
            ('wrong tip', 'proofs', ' && all.covered(root, id)?', '', 'fetched'),
        ]
    if omissions:
        cases = [
            ('gone acceptance', 'proofs', 'if !asked.review && reviewed.take().is_some()', 'if false', 'gone'),
            ('gone with target', 'proofs', 'exists(root, seen)? && ', '', 'gone'),
            ('waiver', 'proofs', '"approved" | "waived"', '"approved"', 'waived'),
            ('other branch', 'proofs', '&& last.and_then(|r| word(r, "branch")) == Some(main_line(root)?.as_str())', '', 'branch'),
            ('incomparable labels', 'loss', 'larger.unwrap_or(ids[0])', 'larger.unwrap_or(label)', 'incomparable'),
            ('delivery', 'places', ' && (!merges || received(root, tip)?.is_none())', '', 'delivered'),
            ('no other code', 'records', 's.only_records, acceptance.is_some()', 's.only_records, false', 'total'),
            ('ancestor', 'proofs', '&& (seen == id || exists(root, seen)? && kernel::git_state::is_ancestor(root, seen, id)?)',
             '', 'ancestor'),
            ('untold path', 'proofs', '&& all.files.iter().all(|path| told.contains(path.as_str()))', '', 'push'),
            ('missing branch', 'records', 'all.files.extend(paths.into_iter().map(str::to_owned));', '', 'deleted'),
            ('topic notice', 'records', 'topic_notices(root, &topics, since, &mut all.files)?;', '', 'topic'),
            ('later loss', 'proofs', '&& all.covered(root, seen)?', '', 'notice'),
        ]
    if delivery:
        cases = [
            ('rewritten main', 'places', ' && ancestor(root, id, commit)?', '', 'rewritten_main'),
            ('merge gate', 'places', '!merges || received(root, tip)?.is_none()', 'received(root, tip)?.is_none()', 'merges_off'),
            ('old main', 'places', 'mains.push((line.clone(), id.into()));', '', 'new_work'),
            ('after review', 'places', ' && (!merges || received(root, tip)?.is_none())', '', 'review_again'),
            ('start', 'loss', 'Some(id) if exists(root, id)? => vec!', 'Some(id) if false => vec!', 'merged'),
            ('legacy start', 'loss', '_ => mains.iter()', '_ => mains.iter().take(0)', 'merged'),
            ('notice only', 'proofs', 'if !asked.review && reviewed.is_some()', 'if false && reviewed.is_some()', 'notice_off'),
            ('named notice', 'proofs', '&& !all.files.is_empty()', '', 'notice_off'),
            ('diverged', 'records', ' && is_ancestor(root, old, &id)?', '', 'carried'),
            ('retained', 'loss', 'left.remove(&path);', '', 'retained'),
            ('octopus', 'loss', 'for onto in &ids[2..]', 'for onto in &ids[2..3]', 'parents'),
        ]
    scratch, _ = p.rs_probe._workspace()
    for title, unit, original, changed, name in cases:
        path = scratch / f'rs/proofs/src/{unit}.rs'
        source = path.read_text()
        assert source.count(original) == 1, title
        suite = delivery or omissions or corrections or (random_suite if name in ('since', 'digest') else p.Cases)
        test = suite('test_r2_' + name)
        try:
            path.write_text(source.replace(original, changed))
            p.build()
            result = unittest.TestResult()
            test.run(result)
            if result.errors or not result.failures:
                raise AssertionError((title, result.errors, result.failures))
            print(f'{title} caught by {test.id()}', flush=True)
        finally:
            path.write_text(source)
    if corrections:
        # Changing diagnostics must have no effect on a work or review decision.
        src = scratch / 'rs/proofs/src'
        for unit, original in [('places', 'no branch has the name of {feature}'),
                               ('places', '{} is not a branch or a commit of this repository'),
                               ('loss', 'the merge {id}')]:
            path = src / (unit + '.rs')
            text = path.read_text()
            assert text.count(original) == 1, original
            path.write_text(text.replace(original, 'changed ' + original[original.index('{'):original.index('}') + 1]))
        p.build()
        corrections('test_r2_words').debug()
        print('Decisions survived changed diagnostics', flush=True)


if __name__ == '__main__':
    mutations()
