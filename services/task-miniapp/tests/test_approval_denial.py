import unittest
from unittest.mock import AsyncMock, patch

from psycopg.errors import InsufficientPrivilege

from test_api import login, make_client


class ApprovalDenialTests(unittest.TestCase):
    def test_database_approval_denial_is_403_without_session(self):
        for reason in ("profile_approval_required", "self_registration_disabled"):
            with self.subTest(reason=reason):
                client, gateway = make_client()
                with patch.object(gateway, 'onboard_or_resolve', new=AsyncMock(
                    side_effect=InsufficientPrivilege(reason)
                )):
                    response = login(client)
                self.assertEqual(response.status_code, 403)
                self.assertNotIn('set-cookie', response.headers)
                self.assertNotIn(reason, response.text)
                self.assertEqual(client.get('/api/me').status_code, 401)

    def test_unrelated_privilege_failure_is_not_reported_as_user_denial(self):
        client, gateway = make_client()
        with patch.object(gateway, 'onboard_or_resolve', new=AsyncMock(
            side_effect=InsufficientPrivilege('private database diagnostic')
        )):
            response = login(client)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('private database diagnostic', response.text)


if __name__ == '__main__':
    unittest.main()
