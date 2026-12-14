import copy
import unittest

from apply_cutover import BASELINE, IMAGE, merged_config, restored_config


class CutoverIsolationTests(unittest.TestCase):
    def setUp(self):
        self.baseline = {'services': {'advertiser-sync': {'image': BASELINE, 'environment': {
            'AIO_TOKEN': 'old-private-test-value', 'UNCHANGED': 'retained'}, 'networks': ['backend','egress']},
            'mephisto-web': {'image': 'old-web'}}, 'volumes': {'postgres': {'external': True}}}
        self.candidate = copy.deepcopy(self.baseline)
        service = self.candidate['services']['advertiser-sync']
        service['image'] = IMAGE
        service['environment'].update({'AIO_TOKEN': '', 'AIO_ADVERTISER_CONTROLLER_ENABLED': 'true',
            'AIO_CONTROLLER_BASE_URL': 'https://explorer.wisd.me', 'AIO_CONTROLLER_SERVICE_TOKEN': 'dummy' * 10,
            'AIO_CONTROLLER_MAX_WAIT_SECONDS': '600'})

    def test_unrelated_edits_since_checkpoint_preserved(self):
        current = copy.deepcopy(self.baseline)
        current['services']['mephisto-web']['image'] = 'newer-web'
        current['services']['new-unrelated'] = {'image': 'new'}
        result = merged_config(current, self.baseline, self.candidate)
        self.assertEqual(result['services']['mephisto-web']['image'], 'newer-web')
        self.assertEqual(result['services']['new-unrelated'], {'image': 'new'})
        self.assertEqual(result['volumes'], current['volumes'])
        self.assertEqual(result['services']['advertiser-sync'], self.candidate['services']['advertiser-sync'])
        self.assertEqual(current['services']['advertiser-sync']['image'], BASELINE)

    def test_concurrent_worker_edit_rejected(self):
        current = copy.deepcopy(self.baseline)
        current['services']['advertiser-sync']['environment']['NEW'] = 'unexpected'
        with self.assertRaises(ValueError):
            merged_config(current, self.baseline, self.candidate)

    def test_unexpected_candidate_env_or_network_rejected(self):
        for change in ('environment', 'networks'):
            candidate = copy.deepcopy(self.candidate)
            if change == 'environment':
                candidate['services']['advertiser-sync']['environment']['UNCHANGED'] = 'modified'
            else:
                candidate['services']['advertiser-sync']['networks'] = ['new']
            with self.assertRaises(ValueError):
                merged_config(self.baseline, self.baseline, candidate)

    def test_rollback_preserves_later_unrelated_edits(self):
        current = copy.deepcopy(self.candidate)
        current['services']['mephisto-web']['image'] = 'later-web'
        restored = restored_config(current, self.candidate, self.baseline)
        self.assertEqual(restored['services']['mephisto-web']['image'], 'later-web')
        self.assertEqual(restored['services']['advertiser-sync'], self.baseline['services']['advertiser-sync'])

    def test_rollback_rejects_later_worker_edit(self):
        current = copy.deepcopy(self.candidate)
        current['services']['advertiser-sync']['image'] = 'later-worker'
        with self.assertRaises(ValueError):
            restored_config(current, self.candidate, self.baseline)


if __name__ == '__main__':
    unittest.main()
