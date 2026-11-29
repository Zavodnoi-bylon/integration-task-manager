import unittest
from test_api import make_client,login

class DraftVersionTests(unittest.TestCase):
    def test_missing_version_is_rejected_and_stale_save_keeps_the_first_device_data(self):
        client,_=make_client();csrf=login(client).json()['csrf_token'];headers={'X-CSRF-Token':csrf}
        self.assertEqual(client.post('/api/drafts/7/save',json={'body':'Legacy client'},headers=headers).status_code,428)
        first=client.post('/api/drafts/7/save',json={'body':'Device A','expected_version':1},headers=headers)
        self.assertEqual(first.status_code,200);self.assertEqual(first.json()['version'],2)
        stale=client.post('/api/drafts/7/save',json={'body':'Device B stale','expected_version':1},headers=headers)
        self.assertEqual(stale.status_code,409);self.assertEqual(stale.json()['code'],'draft_conflict')
        self.assertEqual(client.get('/api/drafts/7').json()['edited_body'],'Device A')
