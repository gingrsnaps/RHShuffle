"""Isolated synthetic tests. No live EmpireDrop requests or real credentials."""
import copy
from decimal import Decimal
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import unittest
from unittest.mock import patch

from empiredrop import (
    CODE, DEFAULT_RACE, DEFAULTS, EmpireDropBoard, current_week, schedule,
    schedule_token, scope_id, parse_rows, extract_page, validate_settings,
)
from integrations import ProviderError


class FakeStore:
    def __init__(self):
        self._admin = {
            'secret_key': 'synthetic-placeholder'*4,
            'site_settings': {'start_time': 1, 'end_time': 2},
            'empiredrop_race': copy.deepcopy(DEFAULT_RACE),
        }
        self.saved = {}
    def admin(self): return 1, copy.deepcopy(self._admin)
    def live(self, name): return copy.deepcopy(self.saved.get(name))
    def publish(self, name, value, expected_revision=None): self.saved[name] = copy.deepcopy(value)


class FakeConfig:
    empiredrop = DEFAULTS
    credentials = {'empiredrop_public_key': 'synthetic-public', 'empiredrop_private_key': 'synthetic-private'}
    sources = {'empiredrop_public_key':'unit fixture','empiredrop_private_key':'unit fixture'}


class EmpireDropTests(unittest.TestCase):
    def test_referral_literal(self): self.assertEqual(CODE,'red')
    def test_fixed_start_and_end(self):
        # Pin the as-of date: a monthly calendar must roll after Dec 28.
        now = datetime(2026, 11, 29, 12, tzinfo=ZoneInfo('America/New_York')).timestamp()
        board = schedule({}, now)
        east = ZoneInfo('America/New_York')
        self.assertEqual(datetime.fromtimestamp(board['start_time'],east).strftime('%Y-%m-%d %H:%M %Z'),'2026-11-28 18:00 EST')
        self.assertEqual(datetime.fromtimestamp(board['end_time'],east).strftime('%Y-%m-%d %H:%M %Z'),'2026-12-28 18:00 EST')
        self.assertEqual(board['end_time']-board['start_time'], 30*86400)
    def test_site_shuffle_dates_do_not_affect_empire(self):
        a = schedule({'site_settings':{'start_time':1,'end_time':2}})
        b = schedule({'site_settings':{'start_time':50,'end_time':4000000}})
        self.assertEqual(a,b)
    def test_explicit_custom_date(self):
        self.assertEqual(schedule({'empiredrop_race':{'mode':'custom','start_time':111,'end_time':222}})['end_time'],222)
    def test_reject_invalid_custom_date(self):
        with self.assertRaises(ValueError): schedule({'empiredrop_race':{'mode':'custom','start_time':222,'end_time':111}})
    def test_weekly_tuesday_clock(self):
        a,b = current_week(datetime(2026,11,29,tzinfo=ZoneInfo('America/New_York')).timestamp())
        for stamp in (a,b):
            self.assertEqual(datetime.fromtimestamp(stamp,ZoneInfo('America/New_York')).strftime('%A %H:%M'),'Tuesday 18:00')
    def test_weekly_spring_dst(self):
        a,b=current_week(datetime(2026,3,9,tzinfo=ZoneInfo('America/New_York')).timestamp())
        self.assertEqual(b-a,167*3600)
    def test_weekly_fall_dst(self):
        a,b=current_week(datetime(2026,11,2,tzinfo=ZoneInfo('America/New_York')).timestamp())
        self.assertEqual(b-a,169*3600)
    def test_section_token_ignores_shuffle(self):
        first={'site_settings':{'start_time':1}}
        second={'site_settings':{'start_time':6000}}
        self.assertEqual(schedule_token(first),schedule_token(second))
    def test_section_token_changes_with_empire(self):
        self.assertNotEqual(schedule_token({}), schedule_token({'empiredrop_race':{'mode':'custom','start_time':111,'end_time':222}}))
    def test_https_reject_bad_hosts(self):
        for bad in ('http://api.empiredrop.com/x','https://api.empiredrop.com@evil.test/v1','https://evil.test/data',
                    'https://api.empiredrop.com/valid?key=abc'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):validate_settings({'api_url':bad})
    def test_no_secret_header_abuse(self):
        with self.assertRaises(ValueError):validate_settings({'private_header':'Authorization'})
    def test_code_only(self):
        rows=parse_rows({'data':[{'username':'No','referralCode':'other','totalWagered':900},
                                 {'username':'Red One','referralCode':'red','totalWagered':100}]})
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['username'],'Red One')
    def test_max_in_aggregate_not_sum(self):
        a=parse_rows([{'username':'Example','referralCode':'red','totalWagered':300},
                      {'username':'Example','referralCode':'red','totalWagered':200}])
        self.assertEqual(a[0]['wager'],'€300.00')
    def test_transactions_require_unique_ids(self):
        rows=parse_rows([{'username':'Example','referralCode':'red','totalWagered':300,'tx':'1'},
                         {'username':'Example','referralCode':'red','totalWagered':200,'tx':'1'},
                         {'username':'Example','referralCode':'red','totalWagered':200,'tx':'2'}],
                         settings={'record_mode':'transactions','transaction_id_field':'tx'})
        self.assertEqual(rows[0]['wager'],'€500.00')
    def test_transaction_without_id_rejected(self):
        with self.assertRaises(ProviderError): parse_rows([{'username':'A','referralCode':'red','totalWagered':5}],
                            settings={'record_mode':'transactions','transaction_id_field':'tx'})
    def test_unverified_code_not_assumed(self):
        with self.assertRaises(ProviderError):parse_rows([{'username':'A','totalWagered':500}])
    def test_deposit_is_not_wager(self):
        with self.assertRaises(ProviderError):parse_rows([{'username':'A','referralCode':'red','deposits':500}])
    def test_invalid_numeric_rows_not_published(self):
        for amount in ('NaN','Infinity',-1):
            with self.subTest(amount=amount),self.assertRaises(ProviderError):parse_rows([{'username':'A','referralCode':'red','totalWagered':amount}])
    def test_hidden_keys_in_public(self):
        store=FakeStore();board=EmpireDropBoard(FakeConfig(),store)
        with board.lock:
            board.saved=dict(scope=scope_id(schedule(store._admin)),rows=[{'rank':1,'username':'SampleRed','wager':'$42.00'}],updated_at=1)
        public=board.public()
        self.assertEqual(public['rows'][0]['username'],'Sa******')
        self.assertEqual(len(public['rows'][0]['id']),16)
        self.assertNotIn('synthetic-private',json.dumps(public))
    def test_older_euro_snapshot_is_not_mislabelled_as_usd(self):
        store=FakeStore();board=EmpireDropBoard(FakeConfig(),store)
        with board.lock:
            board.saved=dict(scope=scope_id(schedule(store._admin)),
                rows=[{'rank':1,'username':'SampleRed','wager':'€42.00'}],updated_at=1)
        result=board.public()
        self.assertEqual(result['rows'],[])
        self.assertIn('older currency',result['label'])
    def test_failed_connection_keeps_previous(self):
        store=FakeStore();board=EmpireDropBoard(FakeConfig(),store)
        state=dict(scope=scope_id(schedule(store._admin)),rows=[{'rank':1,'username':'SampleRed','wager':'$42.00'}],updated_at=1)
        store.saved['empiredrop']=copy.deepcopy(state)
        board.saved=copy.deepcopy(state)
        with patch.object(board,'_request',side_effect=ProviderError('Synthetic connection failed',kind='connection')):
            board.check()
        self.assertEqual(board.saved['rows'],state['rows'])
        self.assertEqual(board.saved['updated_at'],1)
        self.assertIn('connection failed',board.saved['error'])
    def test_fetch_requests_official_partner_path(self):
        from empiredrop import LEGACY_ROOT
        board=EmpireDropBoard(FakeConfig(),FakeStore())
        period=schedule({})
        with patch.object(board,'_request',side_effect=ProviderError('fake network disabled',kind='connection')) as request:
            with self.assertRaises(ProviderError):board.fetch(period)
        request.assert_called_once_with(LEGACY_ROOT+'synthetic-public',legacy=True,
                                        params={'start_timestamp':period['start_time'], 'end_timestamp':period['end_time']})
    def test_provider_page_envelope(self):
        self.assertEqual(len(extract_page({'data':{'rows':[{'username':'A'}]}})[0]),1)
    def test_no_live_key_output(self):
        board=EmpireDropBoard(FakeConfig(),FakeStore())
        self.assertNotIn('synthetic-private',str(board.private_status()))

if __name__=='__main__':unittest.main()


class OfficialPartnerAPIContractTests(unittest.TestCase):
    """Fixture-based OpenAPI v2.0.1 tests; never contact live EmpireDrop."""
    def setUp(self):
        from datetime import timezone
        self.store=FakeStore();self.config=FakeConfig()
        self.config.empiredrop={**DEFAULTS,'race_slug':'november-wager-race-2026'}
        self.board=EmpireDropBoard(self.config,self.store)
        fx=patch.object(self.board,'_usd_rate',return_value=(Decimal('1.10'),'2026-11-27',1795740000))
        fx.start();self.addCleanup(fx.stop)
        self.site=schedule(self.store._admin)
        def iso(epoch):
            return datetime.fromtimestamp(epoch,ZoneInfo('UTC')).isoformat().replace('+00:00','Z')
        self.race=dict(slug='november-wager-race-2026',name='November Wager Race',
                       start_date=iso(self.site['start_time']),end_date=iso(self.site['end_time']-1),
                       type='WAGER',engine='RANKING',currency='EUR',
                       cache_duration=300,ranks_limit=15,is_active=True)
        self.entries=[{'rank':1,'total':12345,'unit':'EUR',
                       'user':{'hash_id':'player-01','name':'Al******'}},
                      {'rank':2,'total':400,'unit':'EUR',
                       'user':{'hash_id':'player-02','name':'Bo******'}}]
    def test_list_and_detail_official_payloads(self):
        from empiredrop import API_ROOT
        self.config.empiredrop={**DEFAULTS,'race_slug':''}
        def reply(url,**kwargs):
            if kwargs.get('legacy'):
                raise ProviderError('Legacy endpoint retired',kind='not_found')
            if url==API_ROOT:
                return {'races':[self.race]}
            self.assertEqual(url,API_ROOT+'/'+self.race['slug'])
            return {'race':self.race,'ranking':self.entries}
        with patch.object(self.board,'_request',side_effect=reply) as req:
            rows,meta=self.board.fetch_details(self.site)
        self.assertEqual(req.call_count,3)
        self.assertEqual(rows[0]['wager'],'$135.80')
        self.assertEqual(rows[1]['wager'],'$4.40')
        self.assertEqual(rows[0]['provider_id'],'player-01')
        self.assertEqual(meta['currency'],'USD')
        self.assertEqual(meta['cache_duration'],300)
    def test_explicit_slug_skips_running_races_listing(self):
        from empiredrop import API_ROOT
        with patch.object(self.board,'_request',return_value={'race':self.race,'ranking':self.entries}) as req:
            rows,meta=self.board.fetch_details(self.site)
        req.assert_called_once_with(API_ROOT+'/'+self.race['slug'])
        self.assertEqual(len(rows),2)
    def test_wrong_provider_dates_are_rejected(self):
        bad={**self.race,'end_date':'2026-12-15T00:00:00Z'}
        with self.assertRaises(ProviderError) as error:
            self.board._parse_detail({'race':bad,'ranking':self.entries},self.site)
        self.assertEqual(error.exception.kind,'schedule')
    def test_deposit_and_raffle_not_wager(self):
        for field,value in [('type','DEPOSIT'),('engine','RAFFLE')]:
            with self.subTest(field=field),self.assertRaises(ProviderError):
                self.board._parse_detail({'race':{**self.race,field:value},'ranking':self.entries},self.site)
    def test_requires_currency_units_and_integer_minor_amounts(self):
        bads=[{'rank':1,'total':12345,'unit':'TICKETS','user':{'hash_id':'a','name':'A'}},
              {'rank':1,'total':'12345','unit':'EUR','user':{'hash_id':'a','name':'A'}},
              {'rank':1,'total':-99,'unit':'EUR','user':{'hash_id':'a','name':'A'}}]
        for item in bads:
            with self.subTest(item=item),self.assertRaises(ProviderError):
                self.board._parse_detail({'race':self.race,'ranking':[item]},self.site)
    def test_tied_ranks_preserve_both_players_in_separate_slots(self):
        entries=[self.entries[0],{**self.entries[1],'rank':1}]
        rows,_=self.board._parse_detail({'race':self.race,'ranking':entries},self.site)
        self.assertEqual(len(rows),2)
        self.assertEqual([r['rank'] for r in rows],[1,2])
        self.assertEqual([r['source_rank'] for r in rows],[1,1])
    def test_duplicate_provider_id_rejected(self):
        with self.assertRaises(ProviderError):
            self.board._parse_detail({'race':self.race,'ranking':[self.entries[0],self.entries[0]]},self.site)
    def test_complete_check_persists_slug_and_respects_cache_duration(self):
        with patch.object(self.board,'_request',return_value={'race':self.race,'ranking':self.entries}):
            state=self.board.check()
        self.assertEqual(self.board.interval,300)
        self.assertEqual(state['race_slug'],self.race['slug'])
        self.assertEqual(len(self.board.public()['rows']),2)
        self.assertNotIn('player-01',str(self.board.public()))
    def test_failed_check_preserves_last_good_with_slug(self):
        with patch.object(self.board,'_request',return_value={'race':self.race,'ranking':self.entries}):self.board.check()
        before=self.board.saved['rows'][:]
        with patch.object(self.board,'_request',side_effect=ProviderError('Synthetic rate limit',kind='rate_limit')):
            self.board.check()
        self.assertEqual(self.board.saved['rows'],before)
        self.assertTrue(self.board.saved['error'])
    def test_ambiguous_discovery_never_chooses_random_slug(self):
        self.config.empiredrop={**DEFAULTS,'race_slug':''}
        with patch.object(self.board,'_request',side_effect=ProviderError('Legacy endpoint retired',kind='not_found')):
            with patch.object(self.board,'list_races',return_value=[self.race,{**self.race,'slug':'alternate-race'}]):
                with self.assertRaises(ProviderError):self.board.fetch_details(self.site)
    def test_headers_and_no_redirects(self):
        from empiredrop import API_ROOT
        class FakeResponse:
            status_code=200
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def iter_content(self,size):yield json.dumps({'races':[]}).encode()
        with patch('empiredrop.requests.get',return_value=FakeResponse()) as req:
            self.board.list_races()
        self.assertEqual(req.call_args.args[0],API_ROOT)
        self.assertFalse(req.call_args.kwargs['allow_redirects'])
        self.assertEqual(req.call_args.kwargs['headers']['X-Public-Key'],'synthetic-public')
        self.assertEqual(req.call_args.kwargs['headers']['X-Private-Key'],'synthetic-private')
    def test_ended_race_retains_prior_rankings(self):
        with patch.object(self.board,'_request',return_value={'race':self.race,'ranking':self.entries}):self.board.check()
        old=self.board.saved['rows'][:]
        with patch.object(self.board,'_request',return_value={'race':{**self.race,'is_active':False},'ranking':[]}):self.board.check()
        self.assertEqual(old,self.board.saved['rows'])
        self.assertEqual(self.board.saved['error_kind'],'closed')
    def test_legacy_exact_date_window_and_usd_conversion(self):
        from empiredrop import LEGACY_ROOT
        self.config.empiredrop={**DEFAULTS,'race_slug':''}
        data={'cache_duration':120,'ranking':[
            {'rank':1,'total':12345,'currency':'EUR','active':True,
             'user':{'hash_id':'empire-a','name':'First****'}},
            {'rank':2,'total':400,'currency':'EUR','active':True,
             'user':{'hash_id':'empire-b','name':'Second****'}}]}
        with patch.object(self.board,'_request',return_value=data) as request:
            rows,details=self.board.fetch_details(self.site)
        request.assert_called_once_with(LEGACY_ROOT+'synthetic-public',legacy=True,
            params={'start_timestamp':self.site['start_time'],'end_timestamp':self.site['end_time']})
        self.assertEqual([r['wager'] for r in rows],['$135.80','$4.40'])
        self.assertEqual(details['source_mode'],'legacy_date_range')
        self.assertEqual(details['cache_duration'],120)
        self.assertEqual(details['source_currency'],'EUR')
        self.assertEqual(details['currency'],'USD')

    def test_usd_native_amount_is_not_converted_twice(self):
        self.config.empiredrop={**DEFAULTS,'race_slug':''}
        with patch.object(self.board,'_request',return_value={'ranking':[
            {'rank':1,'total':12455,'currency':'USD','user':{'hash_id':'a','name':'A'}}]}) as request:
            with patch.object(self.board,'_usd_rate',side_effect=AssertionError('USD must not need FX')):
                rows,details=self.board.fetch_details(self.site)
        self.assertEqual(rows[0]['wager'],'$124.55')
        self.assertEqual(details['source_currency'],'USD')

    def test_legacy_bad_currency_never_published(self):
        self.config.empiredrop={**DEFAULTS,'race_slug':''}
        with patch.object(self.board,'_request',return_value={'ranking':[
             {'rank':1,'total':100,'currency':'GBP','user':{'hash_id':'a','name':'A'}}]}):
            with self.assertRaises(ProviderError): self.board.fetch_details(self.site)

    def test_reference_currency_without_rate_does_not_relabel_euros(self):
        self.config.empiredrop={**DEFAULTS,'race_slug':''}
        with patch.object(self.board,'_request',return_value={'ranking':[
            {'rank':1,'total':100,'currency':'EUR','user':{'hash_id':'a','name':'A'}}]}):
            with patch.object(self.board,'_usd_rate',side_effect=ProviderError('no rate',kind='currency')):
                with self.assertRaises(ProviderError):self.board.fetch_details(self.site)

    def test_anonymous_provider_names_are_not_falsely_unmasked(self):
        with patch.object(self.board,'_request',return_value={'race':self.race,'ranking':self.entries}):self.board.check()
        self.assertEqual(self.board.private_status()['rows'][0]['username'],'Al******')

class CompatibilityAndCurrencyTests(unittest.TestCase):
    """No live network calls: older date-window API and USD FX cache checks."""
    def setUp(self):
        self.board=EmpireDropBoard(FakeConfig(),FakeStore())
    def test_legacy_http_uses_private_header_and_exact_timestamps(self):
        from empiredrop import LEGACY_ROOT
        class Response:
            status_code=200
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def iter_content(self,size): yield b'{"ranking":[]}'
        site=schedule({})
        with patch('empiredrop.requests.get',return_value=Response()) as get:
            value=self.board._request(LEGACY_ROOT+'synthetic-public',legacy=True,
                    params={'start_timestamp':site['start_time'],'end_timestamp':site['end_time']})
        self.assertEqual(value,{'ranking':[]})
        options=get.call_args.kwargs
        self.assertEqual(set(options['headers'])&{'X-Public-Key','X-Private-Key'},{'X-Private-Key'})
        self.assertFalse(options['allow_redirects'])
        self.assertEqual(options['params']['start_timestamp'],site['start_time'])
        self.assertEqual(options['params']['end_timestamp'],site['end_time'])
    def test_fx_reference_is_cached_and_never_guessed(self):
        class Response:
            status_code=200
            def json(self): return dict(base='EUR',quote='USD',rate=1.13,date='2026-11-27')
        with patch('empiredrop.requests.get',return_value=Response()) as request:
            result=self.board._usd_rate()
            again=self.board._usd_rate()
        self.assertEqual(result[0],Decimal('1.13'))
        self.assertEqual(again,result)
        self.assertEqual(request.call_count,1)
        with patch('empiredrop.requests.get',side_effect=ValueError('offline')):
            self.board.fx_cache['fx_checked_at']=int(time.time())-13*3600
            cached=self.board._usd_rate()
        self.assertEqual(cached[0],Decimal('1.13'))
    def test_no_fx_rate_is_not_dollar_labelled(self):
        with patch('empiredrop.requests.get',side_effect=ValueError('offline')):
            with self.assertRaises(ProviderError) as error:self.board._usd_rate()
        self.assertEqual(error.exception.kind,'currency')
