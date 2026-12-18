import asyncio
from collections import Counter
from contextlib import suppress
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from app.integrations.aio.controller import AioControllerConfig, AioControllerTransport
from app.services.aio_advertiser_store import AdvertiserSyncState
from app.workers import aio_advertisers as worker
from app.workers.advertiser_scheduling import AdvertiserCoordinator, CycleSuperseded


class MemoryStore:
    """Existing one-row-per-profile intake, with deliberately aggressive stale reclaim."""
    def __init__(self, expected):
        self.pending=set();self.running=set();self.claims=Counter();self.completed=[]
        self.states={};self.catalog={};self.commits=[];self.writers=0;self.max_writers=0
        self.expected=set(expected);self.done=asyncio.Event();self.finalization_failures=0

    async def request(self, profile):
        if profile not in self.running:self.pending.add(profile)

    async def claim_refresh_profiles(self, eligible):
        # Treat a running row as stale immediately, rather than waiting30min.
        # The producer must exclude its own leases or this creates duplicates.
        rows=tuple(sorted((self.pending|self.running).intersection(eligible)))
        for profile in rows:
            self.pending.discard(profile);self.running.add(profile);self.claims[profile]+=1
        return rows

    async def complete_refresh_profiles(self, profiles, *, succeeded):
        if self.finalization_failures:
            self.finalization_failures-=1;raise ConnectionError("synthetic audit failure")
        for profile in profiles:
            self.running.remove(profile);self.completed.append((profile,succeeded))
        if {profile for profile,_ in self.completed}==self.expected:self.done.set()

    async def verify_schema(self):pass
    async def seed_catalog(self, seeds):return len(seeds)
    async def get_state(self, key):return self.states.get(key)

    async def commit_sync(self, **values):
        self.writers+=1;self.max_writers=max(self.max_writers,self.writers)
        try:
            await asyncio.sleep(0)  # expose concurrent writers if serialization is lost
            for profile in values['profiles']:
                for row in values['rows']:self.catalog[(profile,row.advertiser.uuid)]=row.url_parameters
            old=self.states.get(values['source_key'])
            latest=max(value for value in (values['latest_created_at'],old.latest_created_at if old else None) if value is not None)
            self.states[values['source_key']]=AdvertiserSyncState(
                latest,values['completed_at'],values['completed_at'] if values['full'] else old.last_full_at)
            self.commits.append(values)
            return len(values['rows'])*len(values['profiles'])
        finally:self.writers-=1


class QueueBroker:
    """Real adapter HTTP, synthetic controller envelope, one held background read."""
    def __init__(self, profiles):
        self.profiles=profiles;self.jobs={};self.submissions=[];self.hold_id=None
        self.inflight=asyncio.Event();self.release=asyncio.Event();self.manual_queued=asyncio.Event()
        self.manual_aliases=set();self.required={'theraw' if profile=='mephisto' else 'ta' for profile in profiles}
        self.created=datetime.now(timezone.utc)-timedelta(days=30);self.manual_failure=False
        self.identifiers={alias:f'00000000-0000-4000-8000-{index:012d}' for index,alias in enumerate(worker.TENANT_CONTROLLER_ALIASES.values(),1)}

    async def handle(self, request):
        if request.method=='POST':
            data=json.loads(request.content)
            job=f'job-{len(self.jobs)+1}';self.jobs[job]=data;self.submissions.append(data)
            if data['request_class']=='scheduled' and data['operation']=='advertiser_parameters' and self.hold_id is None:
                self.hold_id=job
            if data['request_class']=='manual':
                self.manual_aliases.add(data['tenant'])
                if self.manual_aliases.issuperset(self.required):self.manual_queued.set()
            return httpx.Response(202,json={'id':job,'state':'queued'})
        job=request.url.path.rsplit('/',1)[-1];data=self.jobs[job]
        if job==self.hold_id:
            self.inflight.set();await self.release.wait()
        if data['request_class']=='manual' and self.hold_id:
            await self.release.wait()
        alias=data['tenant']
        if data['operation']=='tenants':
            body={'available_tenants':[{'tenant':{'uuid':key,'name':value}}
                  for key,value in worker.TENANT_CONTROLLER_ALIASES.items()
                  if set(worker.TENANT_PROFILES[key]).intersection(self.profiles)]}
        elif data['operation']=='tables':
            body={'MTK\\Settings\\Advertisers':{'response':{'rows':[{
                'uuid':self.identifiers[alias],'_identity':{'name':'Advertiser '+alias},
                'created_at':self.created.isoformat(),'updated_at':self.created.isoformat(),'is_archived':False}], 'next':False}}}
        else:
            body={'fields':[{'name':'settings','value':json.dumps({'parameters':'?value=old' if job==self.hold_id else '?value=fresh'})}]}
        if self.manual_failure and data['request_class']=='manual' and data['operation']=='advertiser_parameters':
            return httpx.Response(200,json={'id':job,'state':'succeeded','http_status':401,'headers':{},'body':'denied','error':None})
        return httpx.Response(200,json={'id':job,'state':'succeeded','http_status':200,
                                       'headers':{'x-ratelimit-remaining':'59'},'body':json.dumps(body),'error':None})


class WorkerPriorityTests(unittest.IsolatedAsyncioTestCase):
    async def scenario(self, profiles, duplicate=False, manual_failure=False, finalization_failures=0):
        store=MemoryStore(profiles);broker=QueueBroker(profiles)
        store.finalization_failures=finalization_failures;broker.manual_failure=manual_failure
        with tempfile.TemporaryDirectory() as directory:
            catalog=Path(directory)/'seed.json'
            catalog.write_text(json.dumps({'advertisers':[{'bot_key':profile,'name':'Seed '+profile} for profile in profiles]}))
            settings=worker.AdvertiserWorkerSettings(
                aio_token='',profiles=tuple(profiles),catalog_path=catalog,detail_delay_seconds=0,
                request_poll_seconds=.005,sync_seconds=3600,controller_enabled=True,
                controller_base_url='https://controller.example',controller_service_token='test-service-credential')
            scheduled_done=asyncio.Event();real_run_once=worker.run_once
            async def tracked(*args,**kwargs):
                result=await real_run_once(*args,**kwargs)
                if kwargs.get('request_class')=='scheduled':scheduled_done.set()
                return result
            async with httpx.AsyncClient(transport=httpx.MockTransport(broker.handle)) as control:
                def client(settings,alias,kind,**kwargs):
                    adapter=AioControllerTransport(AioControllerConfig(settings.controller_base_url,settings.controller_service_token),
                        tenant_alias=alias,request_class=kind,client=control,**kwargs)
                    return httpx.AsyncClient(base_url='https://aio.example',transport=adapter)
                with (patch.object(worker,'database_conninfo',return_value='unused'),
                      patch.object(worker,'AioAdvertiserStore',return_value=store),
                      patch.object(worker,'_controller_http_client',side_effect=client),
                      patch.object(worker,'run_once',side_effect=tracked)):
                    service=asyncio.create_task(worker.serve(settings))
                    try:
                        await asyncio.wait_for(broker.inflight.wait(),5)
                        requests=[store.request(profile) for profile in profiles]
                        if duplicate:requests.append(store.request(profiles[0]))
                        await asyncio.gather(*requests)
                        await asyncio.wait_for(broker.manual_queued.wait(),5)
                        # Manual has reached the controller while the scheduled
                        # HTTP read AND its overall cycle are still held open.
                        self.assertFalse(broker.release.is_set());self.assertFalse(scheduled_done.is_set())
                        await asyncio.sleep(.03)  # allow several stale-reclaim polls
                        self.assertEqual(store.claims,Counter({profile:1 for profile in profiles}))
                        broker.release.set()
                        await asyncio.wait_for(store.done.wait(),5)
                        await asyncio.wait_for(scheduled_done.wait(),5)
                    finally:
                        broker.release.set();service.cancel()
                        with suppress(asyncio.CancelledError):await service
        self.assertEqual(Counter(profile for profile,_ in store.completed),Counter({profile:1 for profile in profiles}))
        self.assertTrue(all(succeeded == (not manual_failure) for _,succeeded in store.completed))
        self.assertEqual(store.max_writers,1)
        self.assertTrue(store.catalog);self.assertEqual(set(store.catalog.values()),{'?value=fresh'})
        self.assertFalse(any(row.url_parameters=='?value=old' for commit in store.commits for row in commit['rows']))
        for key,state in store.states.items():
            commits=[value for value in store.commits if value['source_key']==key]
            self.assertEqual(state.last_incremental_at,max(value['completed_at'] for value in commits))
            self.assertEqual(state.last_full_at,max(value['completed_at'] for value in commits if value['full']))
            self.assertEqual(state.latest_created_at,max(value['latest_created_at'] for value in commits))
        manual=[value for value in broker.submissions if value['request_class']=='manual']
        counts=Counter((value['tenant'],value['operation']) for value in manual)
        for key,alias in worker.TENANT_CONTROLLER_ALIASES.items():
            if set(worker.TENANT_PROFILES[key]).intersection(profiles):
                self.assertEqual(counts[(alias,'tables')],1);self.assertEqual(counts[(alias,'advertiser_parameters')],1)
        self.assertEqual(sum(value['operation']=='tenants' for value in manual),len(profiles))

    async def test_manual_http_enters_controller_before_held_scheduled_cycle_finishes(self):
        await self.scenario(('mephisto',))

    async def test_two_simultaneous_profiles_enqueue_manual_without_duplicate_cycles(self):
        await self.scenario(('kalisto','mephisto'))

    async def test_two_simultaneous_requests_for_same_profile_coalesce(self):
        await self.scenario(('mephisto',),duplicate=True)


    async def test_audit_finalization_retry_does_not_rerun_manual_cycle(self):
        await self.scenario(('mephisto',),finalization_failures=2)

    async def test_failed_manual_releases_profile_and_background_recovers_without_stale_commit(self):
        await self.scenario(('mephisto',),manual_failure=True)

class CoordinatorRaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_stale_snapshot_cannot_commit_after_manual_even_when_queued_for_write_lock_first(self):
        coordinator=AdvertiserCoordinator(('mephisto',))
        background=await coordinator.begin_cycle(('mephisto',),manual=False)
        await coordinator.write_lock.acquire()
        values={'catalog':'initial','full':0,'incremental':0,'watermark':0}
        async def stale_write():
            async with background.database_section():values.update(catalog='old',full=1,incremental=1,watermark=1)
        task=asyncio.create_task(stale_write());await asyncio.sleep(0)
        await coordinator.reserve_manual(('mephisto',))
        manual=await coordinator.begin_cycle(('mephisto',),manual=True)
        coordinator.write_lock.release()
        with self.assertRaises(CycleSuperseded):await task
        async with manual.database_section():values.update(catalog='fresh',full=2,incremental=2,watermark=2)
        with self.assertRaises(CycleSuperseded):
            async with background.database_section():values['catalog']='old'
        self.assertEqual(values,{'catalog':'fresh','full':2,'incremental':2,'watermark':2})

    async def test_already_started_commit_finishes_before_manual_write(self):
        coordinator=AdvertiserCoordinator(('mephisto',))
        background=await coordinator.begin_cycle(('mephisto',),manual=False)
        entered=asyncio.Event();release=asyncio.Event();writes=[]
        async def first():
            async with background.database_section():
                entered.set();await release.wait();writes.append('background')
        task=asyncio.create_task(first());await entered.wait()
        await coordinator.reserve_manual(('mephisto',));manual=await coordinator.begin_cycle(('mephisto',),manual=True)
        async def second():
            async with manual.database_section():writes.append('manual')
        newer=asyncio.create_task(second());await asyncio.sleep(0)
        self.assertEqual(writes,[]);release.set();await asyncio.gather(task,newer)
        self.assertEqual(writes,['background','manual'])

    async def test_invalidated_retry_never_enqueues_another_background_http_attempt(self):
        coordinator=AdvertiserCoordinator(('mephisto',))
        cycle=await coordinator.begin_cycle(('mephisto',),manual=False)
        await coordinator.reserve_manual(('mephisto',))
        calls=[]
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request:calls.append(request))) as control:
            adapter=AioControllerTransport(AioControllerConfig('https://controller.example','secret'),
                tenant_alias='theraw',request_class='scheduled',client=control,before_request=cycle.checkpoint)
            async with httpx.AsyncClient(transport=adapter) as raw:
                with self.assertRaises(CycleSuperseded):await raw.get('https://aio.example/api/v1/auth/user')
        self.assertEqual(calls,[])


class StartupScheduleTests(unittest.IsolatedAsyncioTestCase):
    def settings(self, timestamp=0):
        return worker.AdvertiserWorkerSettings(
            aio_token='', profiles=('kalisto','mephisto'), catalog_path=Path('unused'),
            request_poll_seconds=.005, sync_seconds=3600, controller_enabled=True,
            controller_base_url='https://controller.example', controller_service_token='test-credential',
            schedule_not_before_epoch=timestamp)

    async def test_deferred_schedule_allows_only_requested_kalisto_until_deadline(self):
        store=MemoryStore(('kalisto',));await store.request('kalisto')
        deferred=asyncio.Event();release=asyncio.Event();scheduled=asyncio.Event();calls=[]
        original_sleep=asyncio.sleep

        async def sleep(delay):
            if delay>100 and not deferred.is_set():
                deferred.set();await release.wait()
            else:
                await original_sleep(delay)

        async def run_once(*args,**kwargs):
            calls.append((kwargs.get('request_class'),kwargs.get('profiles')))
            if kwargs.get('request_class')=='scheduled':scheduled.set()
            return worker.AdvertiserSyncSummary(True,1,1,1,1)

        with (patch.object(worker,'run_once',side_effect=run_once),patch.object(worker.asyncio,'sleep',side_effect=sleep)):
            service=asyncio.create_task(worker._serve_controlled(self.settings(datetime.now(timezone.utc).timestamp()+3600),store))
            try:
                await asyncio.wait_for(deferred.wait(),1)
                await asyncio.wait_for(store.done.wait(),1)
                self.assertEqual(calls,[('manual',('kalisto',))])
                self.assertEqual(store.completed,[('kalisto',True)])
                release.set();await asyncio.wait_for(scheduled.wait(),1)
                self.assertEqual(calls[1],('scheduled',None))
            finally:
                service.cancel()
                with suppress(asyncio.CancelledError):await service

    async def test_expired_schedule_marker_keeps_immediate_start(self):
        store=MemoryStore(());scheduled=asyncio.Event()
        async def run_once(*args,**kwargs):
            if kwargs.get('request_class')=='scheduled':scheduled.set()
            return worker.AdvertiserSyncSummary(True,1,1,1,1)
        with patch.object(worker,'run_once',side_effect=run_once):
            service=asyncio.create_task(worker._serve_controlled(self.settings(1),store))
            try:await asyncio.wait_for(scheduled.wait(),1)
            finally:
                service.cancel()
                with suppress(asyncio.CancelledError):await service

    async def test_schedule_marker_is_opt_in_and_read_from_environment(self):
        with patch.dict('os.environ',{'AIO_TOKEN':'test-token'},clear=True):
            self.assertEqual(worker.AdvertiserWorkerSettings.from_env().schedule_not_before_epoch,0)
            with patch.dict('os.environ',{'AIO_ADVERTISER_SCHEDULE_NOT_BEFORE':'1700000000'}):
                self.assertEqual(worker.AdvertiserWorkerSettings.from_env().schedule_not_before_epoch,1700000000)

    async def test_invalid_schedule_marker_is_rejected(self):
        for value in (-1,float('nan'),float('inf')):
            with self.subTest(value=value),self.assertRaises(RuntimeError):self.settings(value)



if __name__=='__main__':unittest.main()
