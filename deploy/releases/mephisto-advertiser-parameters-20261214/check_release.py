import json
from pathlib import Path
import sys
import unittest

baseline = sys.argv[1] == 'baseline'
suite = (unittest.defaultTestLoader.loadTestsFromName('test_form_recovery') if baseline
         else unittest.defaultTestLoader.discover('/app/tests'))
result = unittest.TextTestRunner(verbosity=2).run(suite)
failures = sorted(test.id() for test, _ in result.failures)
assert not result.errors, 'Unexpected test errors'
expected = sorted([
    'test_form_recovery.FormRecoveryApiTests.test_lookup_is_authenticated_typed_and_uses_server_profile_actor',
    'test_form_recovery.FormRecoveryApiTests.test_submitted_lookup_returns_saved_ticket_identity_but_not_absent_forms',
])
assert failures == expected, (failures, expected)
if not baseline:
    proof = json.loads(Path('/tmp/baseline-failures.json').read_text())
    assert proof['failures'] == failures
receipt = {'tests': result.testsRun, 'passed': result.testsRun-len(failures),
           'failures': failures, 'new_failures': 0, 'baseline': baseline}
Path('/tmp/baseline-failures.json' if baseline else '/tmp/candidate-tests.json').write_text(json.dumps(receipt))
print(json.dumps(receipt))
