"""Approving a spec, starting its feature and verifying a commit from the panel: what the page is told before, and what must be true to begin.

A person approves only the text that this panel gave, by its digest, once the page says that it showed both texts to the end, with their name and
an answer to each open question that the page found (.agents/panel/questions.js). The command of the project compares the digest again under its own
lock. To look runs nothing of a project. The commands run in the worktree where the spec is: its list has the approval and the state.
"""
from datetime import date
import os
from pathlib import Path

import git_state
import optional
import panel_actions
import panel_documents
from panel_features import FEATURE_LIST
from panel_files import MANIFEST, TEXT, load, moment, object_of, read_bytes, visible, why, word
import panel_git
import panel_list
from panel_open import _held, open_in
from panel_read import QUEUE, RESULTS, folders_of
from panel_run import Refused
from workflow import find_feature, spec_directory, spec_state

WHOLE = 'requirements,design'  # what the page says when it showed both to the end
STOPS = {'approve': ('unfinished', 'unknown'), 'start': ('unfinished', 'unknown'), 'verify': ('unfinished', 'unknown'),
         'verify-again': ('unfinished', 'unknown', 'verification')}
COMMANDS, VERIFY = '.agents/lib/workflow_cli.py', '.agents/lib/verify.py'


def entry_of(folder, number, folders=None):
    """A feature in the list of a folder. It fails when that cannot be read or has it twice."""
    return find_feature(load(os.path.join(folder, FEATURE_LIST), folders or [folder]), number)


class Decisions:
    """It answers for its own actions, and asks `updates` (panel_update.py) for the rest."""

    def __init__(self, projects, updates):
        self.projects, self.updates = projects, updates
        self.given = {}  # project -> {digest of a spec that the page was given: {digest of its tasks}}
        self.commits = {}  # project -> the commit of its main line that the page was given

    def listed(self, kind, root):
        if kind == 'digest':
            return list(self.given.get(root, ()))
        if kind == 'tasks':
            return {one for tasks in self.given.get(root, {}).values() for one in tasks}
        if kind == 'commit':
            return [self.commits[root]] if root in self.commits else []
        return self.updates.listed(kind, root)

    # Specs

    def spec(self, root, key):
        """The texts of a feature, and `decision`: what a person can do now, with what their approval needs. None for one that is not listed."""
        said = self.projects.spec(root, key)
        if said is None:
            return None
        found, digest, tasks, hidden = self._state(root, key), said.pop('digest'), said.pop('tasks'), said.pop('hidden')
        if found['can'] == 'approve' and not digest:
            found.update(can=None, why='spec')
        found.update(digest=digest, tasks=tasks, hidden=hidden, name=None)
        if found['can'] == 'approve':
            found['name'] = panel_list.name() or self._person(root)
            self.given.setdefault(root, {}).setdefault(digest, set()).add(tasks)
        return dict(said, decision=found)

    @staticmethod
    def _person(root):
        try:
            return word(panel_git.run(root, 'config', 'user.name', passes=(0, 1)).decode('utf-8', 'replace'))
        except (OSError, ValueError):
            return None

    def _state(self, root, key):
        """How a feature is now in the folder where its commands would run: {status, can (`approve`, `start` or None), why (not, in a word),
        said, folder, id, approval ({by, stands: of the texts as they are} or None), roles, people, command, hook: what one that failed
        said, while nobody decided to go on, order: `order` or `moved`, as order_left.py says}. `why`: `list` (the feature is twice, or it cannot
        be read), `tool` (no SMFF there), `apart` (its spec is in another folder), `spec` (a file is missing or cannot be read), `team` (its
        policy says who approves, with `command`) or `old` (its SMFF cannot say which text was read)."""
        found = {'status': None, 'can': None, 'why': None, 'said': None, 'folder': None, 'id': None, 'approval': None, 'roles': [], 'people': [],
                 'command': None, 'hook': None, 'order': None}
        known = self.projects.known.get(root)
        item = next((item for item in known[1]['features'] if item['key'] == key), None) if known else None
        if item is None:
            return dict(found, why='list')
        folder, folders = item['worktree'], folders_of(known[1]['worktrees'])
        found.update(folder=folder, id=item['id'])
        try:
            entry = entry_of(folder, item['id'], folders)
        except (OSError, ValueError) as error:
            return dict(found, why='list', said=visible(why(error)))
        found['status'] = word(entry.get('status'), 50)
        hook = entry.get('pending_hook')
        if isinstance(hook, dict):
            found['hook'] = visible(str(hook.get('error') or hook.get('event'))[-2000:], True)
        orders = optional.report('orders', 'order_left')
        if orders and known[1]['log']:
            found['order'] = orders.left(os.path.dirname(known[1]['log']), folder, entry)
        if found['status'] != 'spec_ready' or entry.get('sdd') is False:
            return found
        if not os.path.isfile(os.path.join(folder, '.agents/bootstrap.sh')):
            return dict(found, why='tool')
        if item['spec'] and os.path.realpath(item['spec_in']) != os.path.realpath(folder):
            return dict(found, why='apart')
        try:
            now = spec_state(spec_directory(folder, entry))
            policy = load(os.path.join(folder, MANIFEST), folders).get('team_policy')
        except (OSError, ValueError, AttributeError) as error:
            return dict(found, why='spec', said=visible(why(error)))
        approval = self._recorded(folder, entry, folders) if policy else entry.get('spec_approval')
        if isinstance(approval, dict) and word(approval.get('reviewer')):  # without one, only a program wrote it
            found['approval'] = {'by': word(approval['reviewer']), 'stands': not found['order'] and all(
                approval.get(name) == digest for name, digest in now.items())}
        if found['approval'] and found['approval']['stands']:
            return dict(found, can='start')
        if policy:
            return dict(found, why='team', **self._team(folder, policy, item['id'], now['spec_digest'], folders))
        return dict(found, can='approve') if self._has(folder, COMMANDS, folders, '--spec-digest') else dict(found, why='old')

    @staticmethod
    def _has(folder, name, folders, *options):
        """Whether a command of a project has some options: an older one lacks them."""
        try:
            text = read_bytes(os.path.join(folder, name), TEXT, folders)
        except (OSError, ValueError):
            return False
        return all("'{}'".format(option).encode() in text for option in options)

    @staticmethod
    def _recorded(folder, entry, folders):
        try:
            return load(os.path.join(str(folder), 'progress/work', entry['name'] + '.json'), folders).get('approval')
        except (OSError, ValueError, AttributeError):
            return None

    @staticmethod
    def _team(folder, policy, number, digest, folders):
        """Who can approve by a policy, and the command, to be completed. A policy that cannot be read names nobody."""
        try:
            said = load(os.path.join(folder, policy), folders)
            roles = [word(one) for one in said['authority']['spec_approval']]
            provider = said.get('review_mode') == 'repository'
            people = [word(one) for one in said['repository_review']['allowed_reviewers']] if provider else []
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            roles, people, provider = [], [], False
        return {'roles': roles, 'people': people, 'command': panel_actions.whole(
            'bash', os.path.join(folder, '.agents/bootstrap.sh'), 'workflow-approve', '--feature-id=' + number, '--reviewer=NAME',
            '--role=' + ((roles or [None])[0] or 'ROLE'), '--evidence-ref=WHERE', '--spec-digest=' + digest, *['--pull-request=NUMBER'] * provider)}

    # The main line

    def _main(self, root):
        """What `main` says of a project, and the folder of its verifications."""
        found = {'project': root, 'why': None, 'said': None, 'commit': None, 'text': None, 'at': None, 'result': None, 'state': None, 'words': None}
        if not os.path.isfile(os.path.join(root, VERIFY)):
            return dict(found, why='factory' if os.path.isfile(os.path.join(root, MANIFEST)) else 'tool'), None
        if not self._has(root, VERIFY, [root], '--start', '--fresh'):
            return dict(found, why='old'), None
        try:
            inside, branches, _ = panel_git.facts(root)
            commit = inside and not inside[1] and branches.get(panel_git.main_line(branches))
            if not commit:
                return dict(found, why='main'), None
            place = git_state.verification_place(root, inside[0])
            at, _, text = panel_git.run(root, 'log', '-1', '--format=%ct %s', commit).decode('utf-8', 'replace').partition(' ')
            found.update(commit=commit, at=int(at), text=word(text), words={'verify': str(place / 'drain.log'), 'verify-again': str(place / 'repeat.log')})
            # In this order: what ends meanwhile has written its result before it leaves the queue, and that before it is no longer at work.
            running = [one['since'] for one in open_in(root) if one['what'] == 'verification' and one['who'] in (None, commit[:12])]
            queue, result = [self._kept(place / name, place) for name in (QUEUE, RESULTS)]
        except (OSError, ValueError) as error:
            return dict(found, why='main', said=visible(why(error))), None
        result = result.get(commit) if isinstance(result, dict) else None
        if isinstance(result, dict) and result.get('result') in ('pass', 'fail'):
            found['result'] = {'result': result['result'], 'at': moment(result.get('finished')), 'log': word(result.get('log'), 1000)}
            began, queue = moment(result.get('started')), None  # one that began before this result is of it, and only has to end
            running = [since for since in running if since is None or began is None or since > began]
        if running:
            found['state'] = 'running'
        elif isinstance(queue, list) and any(isinstance(one, dict) and one.get('commit') == commit for one in queue):
            found['state'] = 'queued' if _held(str(place / 'drain.lock')) else 'left'
        return found, place

    @staticmethod
    def _kept(path, place):
        try:
            return load(str(path), [os.path.realpath(str(place))])
        except FileNotFoundError:
            return None

    def main(self, root):
        """The last commit of the main line of a project: {project, commit, text, at, result ({result: `pass` or `fail`, at, log} or None), state
        (`running`, `queued`, `left` in the queue with nobody at work, or None), `words`: the file with those of each action, why, said}. `why` not: `tool` (no
        SMFF there), `factory` (it lacks the module), `old` (an SMFF without these options) or `main` (no main line)."""
        if root not in self.projects.listed('project', root):
            return None
        found = self._main(root)[0]
        self.commits[root] = found['commit']
        return found

    # What an action needs

    def add(self, action, given):
        """What an action has besides what the page sends: the folder where it runs, and what an approval says of how it was given."""
        if action == 'verify-again':
            return {'log': str((self._main(given['project'])[1] or Path(given['project'])) / 'repeat.log')}
        if action == 'answer':
            path, said, _ = self.projects.held[given['report']]
            return {'number': Path(path).name[:-3], 'feature': said['feature']}
        if action not in ('approve', 'start'):
            return {}
        now = self._state(given['project'], given['feature'])
        if now['folder'] is None or now['id'] is None:
            raise Refused('list')
        found = {'folder': now['folder'], 'id': now['id']}
        if action == 'approve':
            name = ' '.join(given['reviewer'].split())
            if visible(name) != name:
                raise Refused('sign')
            found.update(reviewer=name, confirmed=self._texts(now).get('task_digest'), evidence='; '.join(
                ['panel, {}: requirements and design read to the end'.format(date.today().isoformat())] + self._answered(given['answers'])))
        return found

    @staticmethod
    def _texts(now):
        """The digests of a spec as it is in this moment; none when it cannot be read: `_state` says why."""
        try:
            return spec_state(spec_directory(now['folder'], entry_of(now['folder'], now['id'])))
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _answered(text):
        """`Q1: ...` for each question that the page asked. `true` is what the design proposes."""
        said = object_of(text)
        if said is None or not all(one is True or isinstance(one, str) and one.strip() for one in said.values()):
            raise Refused('unanswered')
        return ['{}: {}'.format(name, 'as proposed' if one is True else ' '.join(one.split())) for name, one in said.items()]

    def check(self, action, given):
        """As that of panel_update.py: what the person must know before, or why it cannot begin; when it is asked and when its turn comes."""
        if action == 'answer' and os.path.lexists(panel_documents._answer(self.projects.held.get(given['report'], ('',))[0])):
            raise Refused('answered')
        if action not in STOPS:
            return self.updates.check(action, given)
        found = (self._can_verify if action.startswith('verify') else self._can_decide)(action, given)
        for one in open_in(given['project']):
            if one['what'] in STOPS[action]:
                raise Refused(one['what'])
        return found

    def _can_decide(self, action, given):
        now = self._state(given['project'], given['feature'])
        stands = bool(now['approval'] and now['approval']['stands'])
        if now['order'] == 'order':  # what it writes in the list, and what the person does, could not be told apart
            raise Refused(now['order'])
        if now['why'] and not (now['why'] in ('team', 'old') and action == 'start'):
            raise Refused(now['why'])
        if now['status'] != 'spec_ready' or now['folder'] != given['folder']:
            raise Refused('stage')
        if action == 'start':
            if not stands:
                raise Refused('unapproved')
            return []
        if stands:
            raise Refused('approved')
        if given['read'] != WHOLE:
            raise Refused('unread')
        texts = self._texts(now)
        if texts.get('spec_digest') != given['digest']:
            raise Refused('text')
        if texts['task_digest'] != given['confirmed']:
            raise Refused('tasks')
        return [{'what': 'tasks', 'who': None, 'since': None, 'why': None}] if texts['task_digest'] != given['tasks'] else []

    def _can_verify(self, action, given):
        now = self._main(given['project'])[0]
        if now['why']:
            raise Refused(now['why'])
        if now['commit'] != given['commit']:
            raise Refused('tip')
        if now['state'] in ('running', 'queued'):
            raise Refused('queued')
        if bool(now['result']) != (action == 'verify-again'):
            raise Refused('verified' if now['result'] else 'unverified')
        return []

    @staticmethod
    def _recorded_now(action, given):
        """Whether the list of the project says what was asked, whatever the command printed; None when it cannot be read. `tasks`: it is
        approved, with other tasks than those of the confirmation, which changed after the last look at them."""
        try:
            entry = entry_of(given['folder'], given['id'])
        except (OSError, ValueError):
            return None
        if action == 'start':
            return entry.get('status') == 'in_progress'
        found = entry.get('spec_approval')
        if not isinstance(found, dict) or (found.get('spec_digest'), found.get('reviewer')) != (given['digest'], given['reviewer']):
            return False
        return found.get('task_digest') == given['confirmed'] or 'tasks'

    def _trust(self, given):
        """Tells the orders that this approval is of the person, also when it is the same, to the letter, as one that an order wrote."""
        orders, known = optional.report('orders', 'order_left'), self.projects.known.get(given['project'])
        try:
            entry = entry_of(given['folder'], given['id'])
            if orders and known and entry['spec_approval']['evidence_ref'] == given['evidence']:
                orders.trust(os.path.dirname(known[1]['log']), given['folder'], entry)
        except (OSError, ValueError, KeyError, TypeError):
            pass  # it is asked for again

    def ended(self, action, given, said):
        if action not in STOPS:
            return self.updates.ended(action, given, said)
        if action in ('approve', 'start'):
            said['recorded'] = self._recorded_now(action, given)
        if action == 'approve' and said['recorded']:
            self._trust(given)
            try:
                panel_list.name(given['reviewer'])
            except (OSError, ValueError):
                pass  # it is asked again
