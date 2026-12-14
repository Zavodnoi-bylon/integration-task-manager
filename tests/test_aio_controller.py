import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch
from uuid import UUID

import httpx

from app.integrations.aio.advertisers import AioAdvertiserClient, discover_available_tenants
from app.integrations.aio.client import AioApiError, AioClientConfig
from app.integrations.aio.controller import AioControllerConfig, AioControllerTransport
from app.workers.aio_advertisers import (
    AdvertiserSyncSummary, AdvertiserWorkerSettings, TENANT_CONTROLLER_ALIASES,
    run_once, serve,
)

IDENTIFIER='11111111-1111-4111-8111-111111111111'
CONFIG=AioControllerConfig('https://controller.example', 'service-secret')


def terminal(job='job-1', body=None, status=200, headers=None):
    return {'id':job,'state':'succeeded','http_status':status,
            'headers':headers or {},'body':body if isinstance(body,str) else json.dumps(body),'error':None}


class Clock:
    def __init__(self): self.now=0.0; self.delays=[]
    def __call__(self): return self.now
    async def sleep(self, value): self.delays.append(value);self.now+=value


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    async def transport(self, handler, *, alias='theraw', config=CONFIG, request_class='manual'):
        control=httpx.AsyncClient(transport=httpx.MockTransport(handler))
        clock=Clock()
        adapter=AioControllerTransport(config,tenant_alias=alias,request_class=request_class,
                                        client=control,sleep=clock.sleep,clock=clock)
        raw=httpx.AsyncClient(base_url='https://aio.example',transport=adapter)
        self.addAsyncCleanup(raw.aclose);self.addAsyncCleanup(control.aclose)
        return raw,clock

    async def test_discovery_uses_scoped_operation_and_never_forwards_aio_token(self):
        calls=[]
        def handler(request):
            calls.append(request)
            self.assertEqual(request.headers['authorization'],'Bearer service-secret')
            self.assertEqual(request.url.host,'controller.example')
            self.assertNotIn('aio-secret',str(request.url)+request.content.decode()+str(request.headers))
            if request.method=='POST':return httpx.Response(202,json={'id':'job-1','state':'queued'})
            self.assertEqual(request.url.params['wait'],'20')
            return httpx.Response(200,json=terminal(body={'available_tenants':[{'tenant':{'uuid':IDENTIFIER,'name':'Example'}}]}))
        raw,_=await self.transport(handler,alias='theraw')
        result=await discover_available_tenants(token='aio-secret',client=raw)
        self.assertEqual(result[0].uuid,IDENTIFIER)
        data=json.loads(calls[0].content)
        self.assertEqual({key:value for key,value in data.items() if key!='idempotency_key'},
                         {'operation':'tenants','tenant':'theraw','request_class':'manual','payload':{}})
        UUID(data['idempotency_key'])

    async def test_existing_page_and_parameter_parsers_consume_unmodified_response(self):
        submissions=[]
        def handler(request):
            data=json.loads(request.content);submissions.append(data)
            if data['operation']=='tables':
                body={'MTK\\Settings\\Advertisers':{'response':{'rows':[], 'next':False}}}
            else:
                body={'fields':[{'name':'settings','value':json.dumps({'parameters':'?click={{aio.visit.uuid}}&a=%2F+'})}]}
            return httpx.Response(200,json=terminal(body=body,headers={'x-ratelimit-remaining':'40','set-cookie':'secret','x-private':'hidden'}))
        raw,_=await self.transport(handler)
        async with AioAdvertiserClient(AioClientConfig('aio-secret','tenant-secret'),client=raw) as client:
            self.assertFalse((await client.fetch_page(2)).has_next)
            self.assertEqual(await client.fetch_url_parameters(IDENTIFIER),'?click={{aio.visit.uuid}}&a=%2F+')
        self.assertEqual(submissions[0]['payload'], AioAdvertiserClient(AioClientConfig('x','y')).build_list_payload(2))
        self.assertEqual(submissions[1]['payload'], {'uuids':[IDENTIFIER],'action':'Advertiser\\Create','arguments':[],'repository':'Eloquent\\AdvertiserRepository'})
        self.assertNotEqual(submissions[0]['idempotency_key'],submissions[1]['idempotency_key'])
        self.assertNotIn('tenant-secret',json.dumps(submissions))

    async def test_lost_submit_response_replays_identical_uuid_body_without_new_job(self):
        posts=[]
        def handler(request):
            if request.method=='POST':
                posts.append(json.loads(request.content))
                if len(posts)==1:raise httpx.ReadError('secret must not leak')
                return httpx.Response(202,json={'id':'job-1','state':'running'})
            return httpx.Response(200,json=terminal(body={'ok':True}))
        raw,clock=await self.transport(handler,alias='theraw')
        response=await raw.get('/api/v1/auth/user?token=aio-secret')
        self.assertEqual(response.json(),{'ok':True});self.assertEqual(len(posts),2)
        self.assertEqual(posts[0],posts[1]);self.assertEqual(clock.delays,[1.0])

    async def test_poll_network_retry_uses_same_job_without_resubmission(self):
        posts=[];polls=[]
        def handler(request):
            if request.method=='POST':
                posts.append(request);return httpx.Response(202,json={'id':'job-1','state':'queued'})
            polls.append(request.url.path)
            if len(polls)==1:raise httpx.ReadError('do not leak')
            return httpx.Response(200,json=terminal(body={}))
        raw,_=await self.transport(handler,alias='theraw')
        await raw.get('/api/v1/auth/user')
        self.assertEqual(len(posts),1);self.assertEqual(polls,['/api/aio-controller/v1/requests/job-1']*2)

    async def test_terminal_aio_retry_is_a_new_upstream_attempt_with_new_uuid(self):
        posts=[];delays=[]
        async def sleep(value):delays.append(value)
        def handler(request):
            posts.append(json.loads(request.content))
            if len(posts)==1:return httpx.Response(200,json=terminal(status=429,body='quota',headers={'retry-after':'2'}))
            return httpx.Response(200,json=terminal(body={'MTK\\Settings\\Advertisers':{'response':{'rows':[],'next':False}}}))
        raw,_=await self.transport(handler)
        async with AioAdvertiserClient(AioClientConfig('aio-secret','tenant'),client=raw,sleep=sleep) as client:
            await client.fetch_page(1)
        self.assertEqual(len(posts),2);self.assertNotEqual(posts[0]['idempotency_key'],posts[1]['idempotency_key'])
        self.assertEqual(delays,[2.0])

    async def test_terminal_upstream_network_error_allows_explicit_caller_retry(self):
        posts=[]
        def handler(request):
            posts.append(json.loads(request.content))
            if len(posts)==1:return httpx.Response(200,json={'id':'job-1','state':'failed','http_status':None,'error':'upstream_transport_error'})
            return httpx.Response(200,json=terminal(body={'MTK\\Settings\\Advertisers':{'response':{'rows':[],'next':False}}}))
        raw,_=await self.transport(handler)
        async with AioAdvertiserClient(AioClientConfig('aio-secret','tenant'),client=raw,sleep=Clock().sleep) as client:
            await client.fetch_page(1)
        self.assertEqual(len(posts),2);self.assertNotEqual(posts[0]['idempotency_key'],posts[1]['idempotency_key'])

    async def test_unknown_queue_outcome_does_not_start_a_new_job_or_direct_aio_fallback(self):
        calls=[]
        def handler(request):calls.append(request);raise httpx.ReadError('service-secret')
        raw,_=await self.transport(handler)
        async with AioAdvertiserClient(AioClientConfig('aio-secret','tenant'),client=raw) as client:
            with self.assertRaises(AioApiError) as error:await client.fetch_page(1)
        self.assertEqual(len(calls),3)
        self.assertEqual(len({json.loads(call.content)['idempotency_key'] for call in calls}),1)
        self.assertNotIn('secret',str(error.exception))

    async def test_pending_deadline_does_not_resubmit(self):
        posts=[]
        def handler(request):
            if request.method=='POST':posts.append(request)
            return httpx.Response(202,json={'id':'job-1','state':'queued'})
        raw,_=await self.transport(handler,config=replace(CONFIG,max_wait_seconds=2))
        async with AioAdvertiserClient(AioClientConfig('aio-secret','tenant'),client=raw) as client:
            with self.assertRaisesRegex(AioApiError,'wait expired'):await client.fetch_page(1)
        self.assertEqual(len(posts),1)

    async def test_unknown_operation_table_actions_write_or_uuid_never_reach_controller(self):
        calls=[]
        def handler(request):calls.append(request);raise AssertionError('Forbidden')
        raw,_=await self.transport(handler)
        requests=[('POST','/api/v1/actions/run',{}),('POST','/api/v1/tables/data',{'request':{'foreign':{}}}),
                  ('POST','/api/v1/actions/data',{'uuids':[IDENTIFIER],'action':'Update','arguments':[],'repository':'Eloquent\\AdvertiserRepository'}),
                  ('POST','/api/v1/actions/data',{'uuids':['invalid'],'action':'Advertiser\\Create','arguments':[],'repository':'Eloquent\\AdvertiserRepository'})]
        for method,path,payload in requests:
            with self.subTest(path=path,payload=payload),self.assertRaises(AioApiError):await raw.request(method,path,json=payload)
        self.assertEqual(calls,[])

    async def test_malformed_or_cross_job_envelopes_and_access_denial_fail_closed(self):
        for status,payload in [(401,{'detail':'service-secret'}),(409,{}),(200,{'id':'../bad','state':'queued'}),
                               (200,{'id':'job-1','state':[]}), (200,{'id':'job-1','state':'succeeded','http_status':True,'body':{}})]:
            with self.subTest(status=status,payload=payload):
                raw,_=await self.transport(lambda request:httpx.Response(status,json=payload),alias='theraw')
                with self.assertRaises(AioApiError) as error:await raw.get('/api/v1/auth/user')
                self.assertNotIn('service-secret',str(error.exception))
        def handler(request):
            return httpx.Response(202,json={'id':'job-1','state':'queued'}) if request.method=='POST' else httpx.Response(200,json=terminal(job='foreign-job'))
        raw,_=await self.transport(handler,alias='theraw')
        with self.assertRaises(AioApiError):await raw.get('/api/v1/auth/user')

    async def test_raw_utf8_numeric_lexemes_and_only_quota_headers_are_preserved(self):
        body='{"amount":0.123456789012345678901234567890,"label":"Параметры"}'
        def handler(request):
            return httpx.Response(200,json=terminal(body=body,headers={'x-heavy-limit-used':'0.5','x-concurrency-limit-max':'3','set-cookie':'private','authorization':'private'}))
        raw,_=await self.transport(handler)
        response=await raw.get('/api/v1/auth/user')
        self.assertEqual(response.content,body.encode('utf-8'))
        self.assertEqual(response.headers['x-heavy-limit-used'],'0.5')
        self.assertEqual(response.headers['x-concurrency-limit-max'],'3')
        self.assertNotIn('set-cookie',response.headers);self.assertNotIn('authorization',response.headers)

    async def test_unknown_upstream_outcome_is_not_an_automatic_new_read_attempt(self):
        calls=[]
        def handler(request):
            calls.append(request)
            return httpx.Response(200,json={'id':'job-1','state':'failed','http_status':None,'body':None,'headers':{},'error':'upstream_outcome_unknown'})
        raw,_=await self.transport(handler)
        async with AioAdvertiserClient(AioClientConfig('aio-secret','tenant'),client=raw) as client:
            with self.assertRaisesRegex(AioApiError,'outcome is unknown'):await client.fetch_page(1)
        self.assertEqual(len(calls),1)

    def test_config_requires_https_origin_and_secret_is_not_in_repr(self):
        self.assertNotIn('service-secret',repr(CONFIG))
        for value in ('http://controller.example','https://user:pass@controller.example','https://controller.example/path','https://controller.example?token=x'):
            with self.assertRaises(ValueError):AioControllerConfig(value,'secret')
        for alias,kind in [('other','manual'),('theraw','other')]:
            with self.assertRaises(ValueError):AioControllerTransport(CONFIG,tenant_alias=alias,request_class=kind)


class WorkerClassificationTests(unittest.IsolatedAsyncioTestCase):
    def settings(self, enabled=False):
        return AdvertiserWorkerSettings(aio_token='aio-secret',profiles=('kalisto','mephisto'),catalog_path=Path('unused'),
                                         controller_enabled=enabled,controller_base_url='https://controller.example',controller_service_token='service-secret')

    def test_default_off_keeps_direct_token_requirement_and_enabled_needs_only_service_credential(self):
        with patch.dict(os.environ,{'AIO_TOKEN':'aio-secret'},clear=True):
            self.assertFalse(AdvertiserWorkerSettings.from_env().controller_enabled)
        with patch.dict(os.environ,{},clear=True),self.assertRaises(RuntimeError):AdvertiserWorkerSettings.from_env()
        with patch.dict(os.environ,{'AIO_ADVERTISER_CONTROLLER_ENABLED':'true','AIO_CONTROLLER_BASE_URL':'https://controller.example','AIO_CONTROLLER_SERVICE_TOKEN':'service-secret'},clear=True):
            settings=AdvertiserWorkerSettings.from_env()
            self.assertTrue(settings.controller_enabled);self.assertEqual(settings.aio_token,'')
        with patch.dict(os.environ,{'AIO_ADVERTISER_CONTROLLER_ENABLED':'true'},clear=True),self.assertRaises(ValueError):AdvertiserWorkerSettings.from_env()

    async def test_coincident_manual_keeps_only_claimed_profile_high_priority(self):
        tenants=[type('Tenant',(),{'uuid':key,'name':alias})() for key,alias in TENANT_CONTROLLER_ALIASES.items()]
        calls=[]
        def raw(settings,alias,kind):
            calls.append((alias,kind));return httpx.AsyncClient(transport=httpx.MockTransport(lambda request:None))
        with (patch('app.workers.aio_advertisers.database_conninfo',return_value='unused'),
              patch('app.workers.aio_advertisers.discover_available_tenants',new=AsyncMock(return_value=tenants)) as discovery,
              patch('app.workers.aio_advertisers._controller_http_client',side_effect=raw),
              patch('app.workers.aio_advertisers.run_cycle',new=AsyncMock(return_value=AdvertiserSyncSummary(False,1,1,1,1)))):
            await run_once(self.settings(True),manual_profiles=('mephisto',))
        self.assertEqual(calls,[('theraw','manual'),('ai-buying-g','scheduled'),('ta','scheduled'),('theraw','manual')])
        self.assertEqual(discovery.call_args.kwargs['token'],'controller-managed')

    async def test_serve_forwards_claimed_profiles_even_when_schedule_is_due(self):
        store=type('Store',(),{})()
        store.verify_schema=AsyncMock();store.claim_refresh_profiles=AsyncMock(side_effect=[('mephisto',),asyncio.CancelledError()])
        store.complete_refresh_profiles=AsyncMock()
        with (patch('app.workers.aio_advertisers.database_conninfo',return_value='unused'),
              patch('app.workers.aio_advertisers.AioAdvertiserStore',return_value=store),
              patch('app.workers.aio_advertisers.run_once',new=AsyncMock(return_value=AdvertiserSyncSummary(False,1,1,1,1))) as run):
            with self.assertRaises(asyncio.CancelledError):await serve(self.settings())
        self.assertIsNone(run.call_args.kwargs['profiles'])
        self.assertEqual(run.call_args.kwargs['manual_profiles'],('mephisto',))
        store.complete_refresh_profiles.assert_awaited_once_with(('mephisto',),succeeded=True)


if __name__=='__main__':unittest.main()
