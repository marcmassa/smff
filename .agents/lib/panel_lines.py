"""Which line of a repository holds each commit, for panel_git.py."""
COMMITS = 20000  # that are read of a history


class Lines:
    """The commits by the line that holds them: first the main line, then the branch that adds the fewest."""

    def __init__(self, commits, shallow):
        self.known, self.on, self.shallow = {commit['id']: commit for commit in commits}, {}, shallow

    def first_parents(self, tip):
        """The commits from `tip` back, by first parents, up to one that a line holds; and whether it does get there."""
        found = {}
        while tip in self.known and tip not in self.on and tip not in found:
            found[tip] = True
            parents = self.known[tip]['parents']
            if not parents:
                return list(found), tip not in self.shallow
            tip = parents[0]
        return list(found), tip in self.on

    def held(self, tip, limit=COMMITS):
        """Every commit that `tip` holds and no line does, up to a limit."""
        found, waiting = set(), [tip]
        while waiting and len(found) <= limit:
            commit = waiting.pop()
            if commit in self.known and commit not in self.on and commit not in found:
                found.add(commit)
                waiting += self.known[commit]['parents']
        return found

    def start(self, tip):
        """When the work of a line began: its first commit; None when the history does not say."""
        line, whole = self.first_parents(tip)
        return self.known[line[-1]]['at'] if line and whole else None
