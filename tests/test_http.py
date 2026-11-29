"""Full HTTP tests (run once requirements.txt is installed). No provider HTTP traffic."""
import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
try:
    import flask
    HAS_FLASK=True
except ImportError:
    HAS_FLASK=False

@unittest.skipUnless(HAS_FLASK,'Install Flask/Waitress dependencies to execute integration tests')
class HTTPTests(unittest.TestCase):
    def setUp(self):
        from wager_backend import create_app
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ,{'APP_ENV':'test','ADMIN_BOOTSTRAP_PASS':'testing-password-only'},clear=True):
            self.app=create_app(Path(self.temp.name),testing=True)
        self.addCleanup(self.app.extensions['runtime'].store.close)
        self.client=self.app.test_client()
        with self.client.session_transaction() as session:
            session.update(user='gingrsnaps',auth_version=1,csrf='test-csrf')
    def test_pages_have_provider_tabs(self):
        page=self.client.get('/')
        self.assertEqual(page.status_code,200)
        self.assertIn('shuffleBoard',page.text);self.assertIn('empireBoard',page.text)
        self.assertIn('https://empiredrop.com/c/red',page.text)
    def test_retired_routes_are_not_active(self):
        for url in ('/play','/gaming','/play/api/state','/admin/boss/status','/admin/gaming'):
            with self.subTest(url=url):self.assertEqual(self.client.get(url).status_code,404)
    def test_admin_has_only_two_provider_sections(self):
        html=self.client.get('/admin?tab=overview').text
        self.assertIn('EmpireDrop',html);self.assertIn('Shuffle',html)
        self.assertNotIn('Community boss',html)
    def test_independent_dates_survive_process_restart(self):
        from wager_backend import create_app
        from empiredrop import schedule_token
        runtime=self.app.extensions['runtime'];before=json.dumps(runtime.admin['site_settings'],sort_keys=True)
        token=schedule_token(runtime.admin)
        result=self.client.post('/admin/empiredrop/schedule',data=dict(
            csrf='test-csrf',mode='custom',schedule_token=token,revision=runtime.revision,
            start_et='2026-11-28T18:00',end_et='2026-12-28T18:00'))
        self.assertEqual(result.status_code,303,result.text)
        self.assertEqual(before,json.dumps(runtime.admin['site_settings'],sort_keys=True))
        with patch.dict(os.environ,{'APP_ENV':'test','ADMIN_BOOTSTRAP_PASS':'testing-password-only'},clear=True):
            again=create_app(Path(self.temp.name),testing=True)
        self.addCleanup(again.extensions['runtime'].store.close)
        self.assertEqual(again.extensions['runtime'].empiredrop._schedule()['end_input'],'2026-12-28T18:00')
    def test_saved_api_config_does_not_modify_shuffle(self):
        from empiredrop import DEFAULTS
        runtime=self.app.extensions['runtime'];before=runtime.store.live('shuffle')
        fields={k:str(v) for k,v in DEFAULTS.items() if k not in ('code_scoped','verified_contract')}
        fields.update(csrf='test-csrf',revision=str(runtime.revision),empire_api_token=hashlib.sha256(json.dumps(runtime.admin.get('empiredrop_api',{}),sort_keys=True).encode()).hexdigest()[:24])
        response=self.client.post('/admin/empiredrop/config',data=fields)
        self.assertEqual(response.status_code,303,response.text)
        self.assertEqual(before,runtime.store.live('shuffle'))
    def test_empire_slug_save_does_not_reset_shuffle(self):
        rt=self.app.extensions['runtime'];before=rt.store.live('shuffle')
        token=hashlib.sha256(json.dumps(rt.admin.get('empiredrop_api',{}),sort_keys=True).encode()).hexdigest()[:24]
        response=self.client.post('/admin/empiredrop/config',data={'csrf':'test-csrf',
            'empire_api_token':token,'race_slug':'my-real-partner-race'})
        self.assertEqual(response.status_code,303,response.text)
        self.assertEqual(rt.empiredrop._settings()['race_slug'],'my-real-partner-race')
        self.assertEqual(before,rt.store.live('shuffle'))
    def test_public_feed_never_returns_full_names(self):
        value=self.client.get('/public-state').json
        self.assertNotIn('secret_key',json.dumps(value))
        self.assertIn('empiredrop',value)
    def test_health_routes(self):
        self.assertEqual(self.client.get('/healthz').status_code,200)
        self.assertEqual(self.client.get('/readyz').status_code,200)

if __name__=='__main__':unittest.main()
