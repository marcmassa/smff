"""A feature in progress that is about to end, for the tests of its proofs (.agents/lib/proofs.py)."""
from unittest import mock

from proofs_support import FeatureTest, proof_code, proof_runs
import optional

UNREVIEWED, CHANGES, UNMERGED = 'nobody has reviewed it', 'its last review asked for changes', 'has not received'
UNRUN, UNSEEN = 'no whole run of the checks passed on', 'has code that nobody reviewed'
ALL = (UNREVIEWED, CHANGES, UNMERGED, UNRUN, UNSEEN)


class EndTest(FeatureTest):
    def setUp(self):
        super().setUp()
        absent = mock.patch.object(optional, 'installed', side_effect=lambda module: module != 'factory')
        absent.start()
        self.addCleanup(absent.stop)
        self.begin()

    def passes(self, commit='main', full=False, passed=True):
        """A whole run of check.sh ends on this commit."""
        self.assertIsNone(proof_runs._keep(self.shop, proof_code.code(self.shop, commit), passed and {
            'commit': self.tip(commit), 'at': '2026-12-26T10:00:00Z', 'full': full}))

    def lacks(self, *missing, feature='F-1', options=()):
        """`done` is refused for these things and no other; what it says."""
        said = self.move('done', feature, *options, code=1)
        self.assertEqual([one for one in ALL if one in said], [one for one in ALL if one in missing], said)
        return said

    def ends(self, *options, feature='F-1'):
        """The feature is done; what closed it, as it is written."""
        said = self.move('done', feature, *options)
        found = self.proof(self.feature(feature)['name'])['closed']
        self.assertEqual((said['closed'], self.feature(feature)['status']), (found, 'done'))
        return found
