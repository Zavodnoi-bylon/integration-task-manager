import unittest
from dataclasses import replace
from uuid import uuid4

from test_api import FakeCompactAnalytics, login, make_client


class BuyerApiTests(unittest.TestCase):
    def buyer(self, profile="mephisto"):
        compact = FakeCompactAnalytics()
        client, gateway = make_client(profile_key=profile, analytics_compact_enabled=True, compact_analytics=compact)
        csrf = login(client).json()["csrf_token"]
        gateway.users[42] = replace(gateway.users[42], access_kind="buyer")
        return client, gateway, csrf, compact

    def test_buyer_capabilities_and_disallowed_routes(self):
        client, gateway, csrf, compact = self.buyer()
        me = client.get('/api/me').json()
        self.assertEqual(me['links'], {})
        for name in ('create_destination','offer_drafts','tools','analytics_compact','team_queue','technical_actions','internal_history'):
            self.assertFalse(me['capabilities'][name], name)
        paths = ['/api/advertisers','/api/advertisers/refresh','/api/postbacks','/api/postbacks/key',
                 '/api/drafts','/api/drafts/7','/api/destination-comments',
                 '/api/analytics/compact/summary?from=2026-11-01&to=2026-11-21']
        for path in paths:
            self.assertEqual(client.get(path).status_code, 403, path)
        for path in ('/api/analytics/handoff','/api/advertisers/refresh','/api/drafts/7/submit','/api/drafts/7/save','/api/drafts/form','/api/drafts/7/form'):
            self.assertEqual(client.post(path,json={},headers={'X-CSRF-Token':csrf}).status_code,403,path)
        self.assertEqual(client.delete('/api/drafts/7',headers={'X-CSRF-Token':csrf}).status_code,403)
        self.assertEqual(client.get('/api/tickets?scope=team').status_code,403)
        self.assertEqual(compact.tokens, [])

    def test_buyer_can_create_general_but_not_destination_or_internal_notes(self):
        client, gateway, csrf, _ = self.buyer()
        headers={'X-CSRF-Token':csrf,'Idempotency-Key':str(uuid4())}
        result=client.post('/api/tickets',json={'type':'general','body':'Buyer task'},headers=headers)
        self.assertEqual(result.status_code,201)
        result=client.post('/api/tickets',json={'type':'destination','body':'Offer',
            'advertiser':{'kind':'new','name':'Advertiser'},'cap':20,'cap_mode':'daily'},headers=headers)
        self.assertEqual(result.status_code,403)
        self.assertEqual(client.get('/api/help').status_code,200)

    def test_kalisto_does_not_inherit_mephisto_buyer_limits(self):
        client, gateway, _, _ = self.buyer('kalisto')
        self.assertTrue(client.get('/api/me').json()['capabilities']['create_destination'])
        self.assertEqual(client.get('/api/postbacks').status_code,200)

    def test_revocation_is_rechecked_on_existing_session(self):
        client, gateway, _, _ = self.buyer()
        gateway.users[42]=replace(gateway.users[42],active=False)
        self.assertEqual(client.get('/api/me').status_code,403)


if __name__=='__main__': unittest.main()
