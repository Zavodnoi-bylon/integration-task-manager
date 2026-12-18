import asyncio
import os
import unittest
from datetime import datetime, timezone
from uuid import UUID
from unittest.mock import patch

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


    async def move_key(self, identifier, key, profile='mephisto'):
        async with await self.store._connect() as c:
            await c.execute('UPDATE ticketing.advertiser_catalog SET catalog_key=%s WHERE profile_key=%s AND aio_uuid=%s', (key, profile, identifier))

    async def test_occupied_legacy_key_keeps_old_uuid_and_repeat_is_idempotent(self):
        await self.sync(row(A, 'Legacy', 'keep=1'))
        await self.move_key(A, _catalog_key('mephisto', 'aio:'+B))
        old = (await self.records())[0]
        await self.sync(row(A, 'Legacy', 'keep=1'), row(B, 'New', 'new=1'))
        records = {str(r['aio_uuid']):r for r in await self.records()}
        self.assertEqual(set(records), {A,B})
        self.assertEqual(records[A], old)
        key = records[B]['catalog_key']
        self.assertNotEqual(key, old['catalog_key'])
        with patch('app.services.aio_advertiser_store._catalog_key', side_effect=AssertionError('Existing UUID must reuse its saved key')):
            await self.sync(row(B, 'Renamed', 'new=2'))
        records = {str(r['aio_uuid']):r for r in await self.records()}
        self.assertEqual(len(records), 2)
        self.assertEqual(records[A], old)
        self.assertEqual(records[B]['catalog_key'], key)
        self.assertEqual(records[B]['name'], 'Renamed')
        self.assertEqual(records[B]['url_parameters'], 'new=2')

    async def test_several_occupied_candidates_use_free_key_without_changing_owners(self):
        c_id = '10000000-0000-4000-8000-000000000003'
        await self.sync(row(A, 'A', 'a=1'), row(c_id, 'C', 'c=1'))
        await self.move_key(A, 'aaaaaaaaaaaa')
        await self.move_key(c_id, 'bbbbbbbbbbbb')
        old = await self.records()
        with patch('app.services.aio_advertiser_store._catalog_key', side_effect=['aaaaaaaaaaaa','bbbbbbbbbbbb','cccccccccccc']):
            await self.sync(row(B, 'New', 'b=1'))
        records = await self.records()
        self.assertEqual([r for r in records if str(r['aio_uuid'])!=B], old)
        self.assertEqual(next(r for r in records if str(r['aio_uuid'])==B)['catalog_key'], 'cccccccccccc')

    async def test_key_exhaustion_is_bounded_and_rolls_back_entire_snapshot(self):
        await self.sync(row(A, 'Keep', 'original=1'))
        before = await self.records()
        with patch('app.services.aio_advertiser_store._catalog_key', return_value=before[0]['catalog_key']) as candidates:
            with self.assertRaisesRegex(RuntimeError, 'free advertiser catalog key'):
                await self.sync(row(A, 'Changed', 'wrong=1'), row(B, 'New'))
        self.assertEqual(candidates.call_count, 32)
        self.assertEqual(await self.records(), before)

    async def test_archived_key_is_not_reused_or_reactivated_for_another_uuid(self):
        await self.sync(row(A, 'Archived', 'old=1', archived=True))
        await self.move_key(A, _catalog_key('mephisto', 'aio:'+B))
        before = (await self.records())[0]
        await self.sync(row(B, 'Active', 'new=1'))
        records = {str(r['aio_uuid']):r for r in await self.records()}
        self.assertEqual(records[A], before)
        self.assertNotEqual(records[A]['catalog_key'], records[B]['catalog_key'])
        self.assertFalse(records[B]['aio_archived'])

    async def test_unbound_legacy_seed_key_is_not_taken_by_unrelated_uuid(self):
        await self.store.seed_catalog((self.seed('Legacy'),))
        reserved = _catalog_key('mephisto', 'aio:'+B)
        async with await self.store._connect() as c:
            await c.execute('UPDATE ticketing.advertiser_catalog SET catalog_key=%s WHERE profile_key=%s AND aio_uuid IS NULL', (reserved,'mephisto'))
        before = (await self.records())[0]
        await self.sync(row(B, 'New', 'new=1'))
        records = await self.records()
        self.assertEqual(next(r for r in records if r['aio_uuid'] is None), before)
        self.assertNotEqual(next(r for r in records if str(r['aio_uuid'])==B)['catalog_key'], reserved)

    async def test_concurrent_same_uuid_with_occupied_key_has_one_stable_record(self):
        await self.sync(row(A, 'Legacy', 'keep=1'))
        await self.move_key(A, _catalog_key('mephisto', 'aio:'+B))
        before = (await self.records())[0]
        original_connect = self.store._connect
        barrier = asyncio.Barrier(2)

        class InitialReadBarrier:
            def __init__(self, connection):
                self.connection = connection
                self.waited = False

            async def __aenter__(self):
                await self.connection.__aenter__()
                return self

            async def __aexit__(self, *args):
                return await self.connection.__aexit__(*args)

            def __getattr__(self, name):
                return getattr(self.connection, name)

            async def execute(self, query, *args, **kwargs):
                cursor = await self.connection.execute(query, *args, **kwargs)
                if not self.waited and 'WHERE profile_key=%s AND aio_uuid=%s' in query:
                    self.waited = True
                    await barrier.wait()
                return cursor

        async def connect():
            return InitialReadBarrier(await original_connect())

        with patch.object(self.store, '_connect', side_effect=connect):
            await asyncio.wait_for(asyncio.gather(self.sync(row(B,'New','same=1')),self.sync(row(B,'New','same=1'))), timeout=10)
        records = {str(r['aio_uuid']):r for r in await self.records()}
        self.assertEqual(set(records), {A,B})
        self.assertEqual(records[A], before)
        self.assertNotEqual(records[B]['catalog_key'], before['catalog_key'])

    async def test_unrelated_unique_violation_is_not_hidden_by_key_retries(self):
        import psycopg
        await self.sync(row(A, 'Keep', 'same=1'))
        before = await self.records()
        async with await self.store._connect() as c:
            await c.execute('CREATE UNIQUE INDEX catalog_test_parameters_unique ON ticketing.advertiser_catalog(profile_key,url_parameters)')
        try:
            with self.assertRaises(psycopg.errors.UniqueViolation) as error:
                await self.sync(row(B, 'New', 'same=1'))
            self.assertEqual(error.exception.diag.constraint_name, 'catalog_test_parameters_unique')
            self.assertEqual(await self.records(), before)
        finally:
            async with await self.store._connect() as c:
                await c.execute('DROP INDEX ticketing.catalog_test_parameters_unique')

    async def test_key_occupied_in_another_profile_does_not_force_rekey(self):
        await self.sync(row(A, 'Mephisto', 'm=1'))
        reserved = (await self.records())[0]['catalog_key']
        with patch('app.services.aio_advertiser_store._catalog_key', return_value=reserved) as candidates:
            await self.sync(row(B, 'Kalisto', 'k=1'), profile='kalisto')
        self.assertEqual(candidates.call_count, 1)
        self.assertEqual((await self.records('kalisto'))[0]['catalog_key'], reserved)
        self.assertEqual(str((await self.records())[0]['aio_uuid']), A)



if __name__ == '__main__':
    unittest.main()
