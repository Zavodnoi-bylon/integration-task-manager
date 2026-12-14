from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.gateway import AccessDenied, ResourceNotFound
from dest_miniapp.models import Actor
from test_api import login, make_client


TAIL = '?visit_id={{aio.visit.uuid}}&web_id={{aio.visit.fields.buyer_utm}}&x=%2F+<script>'


class AdvertiserTailsApiTests(unittest.TestCase):
    def client(self, **kwargs):
        client, gateway = make_client(**kwargs)
        gateway.get_advertiser_url_parameters = AsyncMock(return_value={
            'key': 'advertiser-key', 'name': 'Advertiser', 'url_parameters': TAIL,
        })
        return client, gateway

    def test_existing_tools_roles_receive_exact_tail(self):
        for role in ('client', 'supervisor', 'technician', 'admin'):
            with self.subTest(role=role):
                client, gateway = self.client(profile_key='mephisto', role=role)
                login(client)
                response = client.get('/api/advertisers/advertiser-key/url-parameters?profile_key=kalisto&tenant_uuid=foreign')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {'key': 'advertiser-key', 'name': 'Advertiser', 'url_parameters': TAIL})
                self.assertIn('no-store', response.headers['cache-control'])
                self.assertEqual(gateway.get_advertiser_url_parameters.call_args.kwargs['profile_key'], 'mephisto')

    def test_unauthenticated_inactive_buyer_and_kalisto_cannot_read(self):
        client, gateway = self.client(profile_key='mephisto')
        path = '/api/advertisers/advertiser-key/url-parameters'
        self.assertEqual(client.get(path).status_code, 401)
        login(client)
        gateway.users[42] = replace(gateway.users[42], access_kind='buyer')
        self.assertEqual(client.get(path).status_code, 403)
        gateway.users[42] = replace(gateway.users[42], active=False)
        self.assertEqual(client.get(path).status_code, 403)
        gateway.get_advertiser_url_parameters.assert_not_called()
        kalisto, gateway = self.client()
        login(kalisto)
        self.assertEqual(kalisto.get(path).status_code, 404)
        gateway.get_advertiser_url_parameters.assert_not_called()

    def test_unknown_and_invalid_keys_fail_closed(self):
        client, gateway = self.client(profile_key='mephisto')
        login(client)
        for key in ('a' * 129, 'x..y', 'x%5Cy'):
            self.assertEqual(client.get(f'/api/advertisers/{key}/url-parameters').status_code, 404)
        gateway.get_advertiser_url_parameters.assert_not_called()
        gateway.get_advertiser_url_parameters.side_effect = ResourceNotFound
        self.assertEqual(client.get('/api/advertisers/foreign-key/url-parameters').status_code, 404)

    def test_empty_tail_is_valid_but_backend_metadata_cannot_leak(self):
        client, gateway = self.client(profile_key='mephisto')
        login(client)
        gateway.get_advertiser_url_parameters.return_value['url_parameters'] = ''
        response = client.get('/api/advertisers/advertiser-key/url-parameters')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['url_parameters'], '')
        gateway.get_advertiser_url_parameters.return_value['technician_note'] = 'internal'
        response = client.get('/api/advertisers/advertiser-key/url-parameters')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('internal', response.text)


class AdvertiserTailsGatewayTests(unittest.IsolatedAsyncioTestCase):
    def gateway(self, profile='mephisto'):
        catalog = SimpleNamespace(get=Mock(return_value=SimpleNamespace(
            key='a', name='Advertiser', url_parameters=TAIL,
            technician_note='internal', external_id_policy=('private',),
        )))
        gateway = PostgresMiniAppGateway(None, profile_key=profile, profile_name=profile,
                                        advertiser_catalog=catalog, postback_service=None)
        return gateway, catalog

    async def test_reads_only_selected_catalog_entry_without_extra_metadata(self):
        gateway, catalog = self.gateway()
        result = await gateway.get_advertiser_url_parameters(profile_key='mephisto', actor=Actor(42, 'User', 'client'), key='a')
        self.assertEqual(result.model_dump(), {'key': 'a', 'name': 'Advertiser', 'url_parameters': TAIL})
        catalog.get.assert_called_once_with('a')
        catalog.get.return_value.url_parameters = None
        self.assertEqual((await gateway.get_advertiser_url_parameters(profile_key='mephisto', actor=Actor(42, 'User', 'client'), key='a')).url_parameters, '')
        catalog.get.return_value = None
        with self.assertRaises(ResourceNotFound):
            await gateway.get_advertiser_url_parameters(profile_key='mephisto', actor=Actor(42, 'User', 'client'), key='foreign')

    async def test_profile_and_buyer_checks_precede_catalog_access(self):
        gateway, catalog = self.gateway()
        for profile, actor, error in (
            ('kalisto', Actor(42, 'User', 'admin'), ResourceNotFound),
            ('mephisto', Actor(42, 'Buyer', 'client', access_kind='buyer'), AccessDenied),
        ):
            with self.assertRaises(error):
                await gateway.get_advertiser_url_parameters(profile_key=profile, actor=actor, key='a')
        catalog.get.assert_not_called()
        gateway, catalog = self.gateway('kalisto')
        with self.assertRaises(ResourceNotFound):
            await gateway.get_advertiser_url_parameters(profile_key='kalisto', actor=Actor(42, 'User', 'admin'), key='a')
        catalog.get.assert_not_called()


if __name__ == '__main__':
    unittest.main()
