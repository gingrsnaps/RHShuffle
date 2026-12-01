"""No network, no real credentials: weekly Shuffle and monthly EmpireDrop clocks.

Regression target: admin-saved schedule == public schedule. The 28th-to-28th
calendar month stays at 6 PM Eastern across DST and unequal month lengths.
"""
import copy
from datetime import datetime
import json
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from empiredrop import DEFAULT_RACE, VERIFIED_CURRENT_RACE, CURRENT_RACE_SLUG, current_month, schedule
from race_support import (SHUFFLE_NOV24_START, SHUFFLE_DEC01_END,
                          is_shuffle_week, shuffle_week, EASTERN)


def at(text):
    return int(datetime.fromisoformat(text).replace(tzinfo=EASTERN).timestamp())


class CalendarRulesTests(unittest.TestCase):
    def test_exact_requested_shuffle_week(self):
        self.assertEqual(shuffle_week(at('2026-11-29T12:00')),
                         (SHUFFLE_NOV24_START, SHUFFLE_DEC01_END))
        self.assertTrue(is_shuffle_week(SHUFFLE_NOV24_START, SHUFFLE_DEC01_END))
        self.assertEqual((SHUFFLE_NOV24_START, SHUFFLE_DEC01_END),
                         (at('2026-11-24T18:00'), at('2026-12-01T18:00')))

    def test_shuffle_exact_tuesday_cutoff(self):
        self.assertEqual(shuffle_week(at('2026-12-01T17:59:59')),
                         (SHUFFLE_NOV24_START, SHUFFLE_DEC01_END))
        self.assertEqual(shuffle_week(at('2026-12-01T18:00:00')),
                         (SHUFFLE_DEC01_END, at('2026-12-08T18:00')))

    def test_shuffle_dst_weeks_keep_eastern_six_pm(self):
        self.assertEqual(shuffle_week(at('2026-03-09T12:00'))[1] -
                         shuffle_week(at('2026-03-09T12:00'))[0], 167*3600)
        self.assertEqual(shuffle_week(at('2026-11-02T12:00'))[1] -
                         shuffle_week(at('2026-11-02T12:00'))[0], 169*3600)

    def test_exact_requested_empiredrop_month(self):
        self.assertEqual(current_month(at('2026-11-29T12:00')),
                         (at('2026-11-28T18:00'), at('2026-12-28T18:00')))
        period=schedule({'site_settings':{'start_time':1,'end_time':2},
                         'empiredrop_race':copy.deepcopy(DEFAULT_RACE)},at('2026-11-29T12:00'))
        self.assertEqual(period['mode'],'monthly')
        self.assertEqual(period['start_input'],'2026-11-28T18:00')
        self.assertEqual(period['end_input'],'2026-12-28T18:00')

    def test_empire_boundary_rolls_monthly(self):
        self.assertEqual(current_month(at('2026-12-28T17:59:59')),
                         (at('2026-11-28T18:00'), at('2026-12-28T18:00')))
        self.assertEqual(current_month(at('2026-12-28T18:00:00')),
                         (at('2026-12-28T18:00'), at('2027-01-28T18:00')))
        self.assertEqual(current_month(at('2027-01-01T12:00')),
                         (at('2026-12-28T18:00'), at('2027-01-28T18:00')))

    def test_month_lengths_and_daylight_saving_are_calendar_based(self):
        for text in ('2026-02-28T12:00', '2026-03-28T12:00',
                     '2026-10-29T12:00', '2027-01-29T12:00'):
            first,last=current_month(at(text))
            local1=datetime.fromtimestamp(first,EASTERN)
            local2=datetime.fromtimestamp(last,EASTERN)
            for moment in (local1,local2):
                self.assertEqual((moment.day,moment.hour,moment.minute),(28,18,0))
            self.assertIn((local2.date()-local1.date()).days,(28,29,30,31))
        a,b=current_month(at('2026-03-05T12:00'))
        self.assertEqual(b-a, 28*86400-3600)  # Spring forward.
        a,b=current_month(at('2026-11-05T12:00'))
        self.assertEqual(b-a, 31*86400+3600)  # Fall back.

    def test_monthly_and_shuffle_never_share_periods(self):
        admin={'site_settings':{'start_time':SHUFFLE_NOV24_START,'end_time':SHUFFLE_DEC01_END},
               'empiredrop_race':{'mode':'monthly','day':28,'hour':18}}
        before=schedule(admin,at('2026-11-29T12:00'))
        admin['site_settings']={'start_time':101,'end_time':202}
        self.assertEqual(schedule(admin,at('2026-11-29T12:00')),before)

    def test_custom_empire_dates_are_not_overridden(self):
        admin={'empiredrop_race':{'mode':'custom','start_time':1000,'end_time':5000}}
        self.assertEqual(schedule(admin,at('2026-11-29T12:00'))['start_time'],1000)
        self.assertEqual(schedule(admin,at('2027-06-01T12:00'))['end_time'],5000)

    def test_pure_legacy_schedule_upgrade_preserves_other_admin_fields(self):
        from store_schema import upgrade_store
        from config import Config
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'APP_ENV':'test'},clear=True):
            default=Config(Path(tmp)).site
            fixture=Path(__file__).resolve().parent/'fixtures'/'legacy_seed.json'
            candidate=json.loads(fixture.read_text(encoding='utf-8'))
            candidate['site_settings'].update(start_time=1785880800,end_time=1786485600)
            candidate['empiredrop_race']={'mode':'custom','start_time':1795906800,'end_time':1798498800}
            candidate['custom_note']='keep'
            upgraded,changed=upgrade_store(candidate,default,{})
            self.assertTrue(changed)
            self.assertEqual((upgraded['site_settings']['start_time'],upgraded['site_settings']['end_time']),
                             (SHUFFLE_NOV24_START,SHUFFLE_DEC01_END))
            self.assertEqual(upgraded['empiredrop_race']['mode'],'custom')
            self.assertTrue(upgraded['shuffle_weekly'])
            self.assertEqual(upgraded['custom_note'],'keep')


@unittest.skipUnless(importlib.util.find_spec("werkzeug") is not None, "Install Werkzeug/Flask for persistent-store integration tests")
class SavedStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env=patch.dict(os.environ,{'APP_ENV':'test','ADMIN_BOOTSTRAP_PASS':'test-only'}, clear=True)
        self.env.start();self.addCleanup(self.env.stop)
        from config import Config
        self.config=Config(Path(self.tmp.name))

    def test_first_run_bundle_uses_correct_windows(self):
        from storage import Store
        st=Store(self.config);self.addCleanup(st.close)
        _,admin=st.admin()
        self.assertEqual((admin['site_settings']['start_time'],admin['site_settings']['end_time']),
                         (SHUFFLE_NOV24_START,SHUFFLE_DEC01_END))
        self.assertTrue(admin['shuffle_weekly'])
        self.assertEqual(admin['empiredrop_race'], VERIFIED_CURRENT_RACE)
        self.assertEqual(admin['empiredrop_api']['race_slug'], CURRENT_RACE_SLUG)

    def test_legacy_state_is_migrated_and_backed_up(self):
        from storage import Store
        st=Store(self.config)
        with st.connection(transaction=True) as doc:
            doc['admin']['site_settings'].update(start_time=1785880800,end_time=1786485600)
            doc['admin']['empiredrop_race']={'mode':'custom','start_time':1795906800,'end_time':1798498800}
            doc['admin'].pop('shuffle_weekly',None)
            doc['admin'].pop('migrations',None)
            doc['admin']['custom_preserved_note']='leave-alone'
        reopened=Store(self.config)
        _,admin=reopened.admin()
        self.assertEqual((admin['site_settings']['start_time'],admin['site_settings']['end_time']),
                         (SHUFFLE_NOV24_START,SHUFFLE_DEC01_END))
        self.assertEqual(admin['empiredrop_race']['mode'],'custom')
        self.assertTrue(admin['shuffle_weekly'])
        self.assertEqual(admin['custom_preserved_note'],'leave-alone')
        self.assertTrue(list((self.config.root/'data/recovery').glob('*.json')))

    def test_expired_shuffle_week_rolls_and_preserves_selected_empire(self):
        from runtime import Runtime
        app=Runtime(self.config)
        self.addCleanup(app.store.close)
        before=copy.deepcopy(app.admin['empiredrop_race'])
        with patch('runtime.time.time',return_value=at('2026-12-01T18:00')):
            public=app.public()
            _,stored=app.store.admin()
        self.assertEqual((public['site']['start_time'],public['site']['end_time']),
                         (SHUFFLE_DEC01_END,at('2026-12-08T18:00')))
        self.assertEqual(stored['empiredrop_race'],before)
        self.assertEqual(len(stored['race_history']),1)
        self.assertEqual(stored['race_history'][0]['site_settings']['start_time'],SHUFFLE_NOV24_START)
        self.assertTrue(list((self.config.root/'data/recovery').glob('*.json')))
        self.assertEqual(public['empiredrop']['schedule']['start_time'],before['start_time'])


if __name__=='__main__':unittest.main()
