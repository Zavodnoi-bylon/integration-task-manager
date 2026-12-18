import os
import unittest
from datetime import datetime, timezone
from uuid import UUID

from app.integrations.aio.advertisers import AioAdvertiser
from app.services.advertiser_catalog import _entries
from app.services.aio_advertiser_store import AioAdvertiserStore, SeedAdvertiser, SyncedAdvertiser, _catalog_key

DSN = os.environ.get('ADVERTISER_UUID_TEST_DSN', '')
NOW = datetime(2026, 12, 18, 10, tzinfo=timezone.utc)
A = '10000000-0000-4000-8000-000000000001'
B = '10000000-0000-4000-8000-000000000002'


def row(identifier, name, parameters='click=one', archived=False):
    return SyncedAdvertiser(AioAdvertiser(identifier, name, NOW, NOW, archived), parameters)


@unittest.skipUnless(DSN, 'ADVERTISER_UUID_TEST_DSN is required')
class AdvertiserUuidPostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = AioAdvertiserStore(DSN)
        async with await self.store._connect() as c:
            name = (await (await c.execute('SELECT current_database() AS name')).fetchone())['name']
            self.assertTrue(name.startswith('advertiser_uuid_test_'))
            await c.execute('TRUNCATE ticketing.advertiser_catalog, ticketing.aio_advertiser_sync_state')
            await c.execute("INSERT INTO ticketing.bot_profiles(profile_key,display_name) VALUES ('kalisto','Kalisto'),('mephisto','Mephisto') ON CONFLICT DO NOTHING")

    async def sync(self, *rows, profile='mephisto'):
        return await self.store.commit_sync(source_key='test:'+profile, profiles=(profile,), rows=rows,
                                            latest_created_at=NOW, full=True, completed_at=NOW)

    async def records(self, profile='mephisto'):
        async with await self.store._connect() as c:
            return await (await c.execute('SELECT * FROM ticketing.advertiser_catalog WHERE profile_key=%s ORDER BY catalog_key', (profile,))).fetchall()

    def seed(self, name='Same'):
        return SeedAdvertiser('mephisto', name, 'static=original', 'legacy note', 9, ())

    async def test_same_name_new_uuid_keeps_existing_binding_and_parameters(self):
        await self.sync(row(A, 'Same', 'click=a'))
        original = (await self.records())[0]
        await self.sync(row(B, 'Same', 'click=b'))
        records = {str(r['aio_uuid']):r for r in await self.records()}
        self.assertEqual(set(records), {A, B})
        self.assertEqual(records[A]['catalog_key'], original['catalog_key'])
        self.assertEqual(records[A]['url_parameters'], 'click=a')
        self.assertEqual(records[B]['url_parameters'], 'click=b')
        entries = _entries(list(records.values()), bot_key='mephisto', database_rows=True)
        self.assertEqual(len(entries), 2)
        self.assertEqual(len({r.key for r in entries}), 2)

    async def test_rename_keeps_catalog_key_and_swapping_names_is_safe(self):
        await self.sync(row(A, 'Alpha'), row(B, 'Beta'))
        before = {str(r['aio_uuid']):r['catalog_key'] for r in await self.records()}
        await self.sync(row(A, 'Beta', 'a=new'), row(B, 'Alpha', 'b=new'))
        records = {str(r['aio_uuid']):r for r in await self.records()}
        self.assertEqual({u:r['catalog_key'] for u,r in records.items()}, before)
        self.assertEqual(records[A]['name'], 'Beta')
        self.assertEqual(records[B]['name'], 'Alpha')

    async def test_unbound_legacy_seed_acquires_only_first_unambiguous_uuid(self):
        await self.store.seed_catalog((self.seed(),))
        legacy_key = (await self.records())[0]['catalog_key']
        await self.sync(row(A, 'Same', 'live=one'))
        await self.sync(row(B, 'Same', 'live=two'))
        records = {str(r['aio_uuid']):r for r in await self.records()}
        self.assertEqual(records[A]['catalog_key'], legacy_key)
        self.assertEqual(records[A]['technician_note'], 'legacy note')
        self.assertEqual(records[A]['priority'], 9)
        self.assertNotEqual(records[B]['catalog_key'], legacy_key)

    async def test_ambiguous_legacy_seed_is_preserved_without_guessing_uuid(self):
        await self.store.seed_catalog((self.seed(),))
        await self.sync(row(A, 'Same'), row(B, 'Same'))
        await self.store.seed_catalog((self.seed(),))
        records = await self.records()
        self.assertEqual(len(records), 3)
        legacy = next(r for r in records if r['aio_uuid'] is None)
        self.assertTrue(legacy['aio_archived'])
        self.assertEqual({str(r['aio_uuid']) for r in records if not r['aio_archived']}, {A,B})

    async def test_seed_does_not_create_duplicate_or_overwrite_uuid_parameters(self):
        await self.sync(row(A, 'Same', 'live=one'))
        await self.store.seed_catalog((self.seed(),))
        records = await self.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(str(records[0]['aio_uuid']), A)
        self.assertEqual(records[0]['url_parameters'], 'live=one')

    async def test_renamed_legacy_uuid_keeps_bound_key_on_later_seeding(self):
        await self.store.seed_catalog((self.seed(),))
        await self.sync(row(A, 'Same'))
        await self.sync(row(A, 'Renamed', 'live=renamed'))
        await self.store.seed_catalog((self.seed(),))
        records = await self.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['catalog_key'], _catalog_key('mephisto', 'same'))
        self.assertEqual(records[0]['name'], 'Renamed')
        self.assertEqual(records[0]['url_parameters'], 'live=renamed')

    async def test_duplicate_uuid_snapshot_is_rejected_before_any_write(self):
        await self.sync(row(A, 'Original'))
        before = await self.records()
        with self.assertRaisesRegex(ValueError, 'Duplicate AIO advertiser UUID'):
            await self.sync(row(A, 'Wrong'), row(A, 'Another'))
        self.assertEqual(await self.records(), before)

    async def test_profiles_remain_separate_even_for_same_uuid(self):
        await self.sync(row(A, 'Same', 'mephisto=1'))
        await self.sync(row(A, 'Same', 'kalisto=1'), profile='kalisto')
        self.assertEqual((await self.records())[0]['url_parameters'], 'mephisto=1')
        self.assertEqual((await self.records('kalisto'))[0]['url_parameters'], 'kalisto=1')

    async def test_uuid_unique_constraint_is_preserved(self):
        import psycopg
        await self.sync(row(A, 'Same'))
        with self.assertRaises(psycopg.errors.UniqueViolation):
            async with await self.store._connect() as c:
                await c.execute("INSERT INTO ticketing.advertiser_catalog(profile_key,catalog_key,aio_uuid,name,source) VALUES ('mephisto','abcdefabcdef',%s,'Different','aio')", (UUID(A),))


if __name__ == '__main__':
    unittest.main()
