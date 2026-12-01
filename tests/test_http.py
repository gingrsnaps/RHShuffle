"""Full HTTP tests (run once requirements.txt is installed). No provider HTTP traffic."""
import hashlib,io,json,os,re,tempfile,unittest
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
        clock=patch('time.time',return_value=1796126400)  # Dec 1, 2026, noon UTC, before the Tuesday cutoff.
        clock.start();self.addCleanup(clock.stop)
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
    def test_obsolete_separate_schedule_write_is_rejected(self):
        from empiredrop import schedule_token
        runtime=self.app.extensions['runtime'];before=runtime.config.state_path.read_bytes()
        token=schedule_token(runtime.admin)
        result=self.client.post('/admin/empiredrop/schedule',data=dict(
            csrf='test-csrf',mode='custom',schedule_token=token,revision=runtime.revision,
            start_et='2026-11-28T18:00',end_et='2026-12-28T18:00'))
        self.assertEqual(result.status_code,409,result.text)
        self.assertEqual(result.json['code'],'editor_updated')
        self.assertEqual(before,runtime.config.state_path.read_bytes())
    def test_obsolete_api_config_write_does_not_modify_shuffle(self):
        from empiredrop import DEFAULTS
        runtime=self.app.extensions['runtime'];before=runtime.store.live('shuffle')
        fields={k:str(v) for k,v in DEFAULTS.items() if k not in ('code_scoped','verified_contract')}
        fields.update(csrf='test-csrf',revision=str(runtime.revision),empire_api_token=hashlib.sha256(json.dumps(runtime.admin.get('empiredrop_api',{}),sort_keys=True).encode()).hexdigest()[:24])
        response=self.client.post('/admin/empiredrop/config',data=fields)
        self.assertEqual(response.status_code,409,response.text)
        self.assertEqual(response.json['code'],'editor_updated')
        self.assertEqual(before,runtime.store.live('shuffle'))
    def test_unverified_slug_cannot_replace_published_source(self):
        rt=self.app.extensions['runtime'];before=rt.config.state_path.read_bytes()
        original_slug=rt.empiredrop._settings()['race_slug']
        token=hashlib.sha256(json.dumps(rt.admin.get('empiredrop_api',{}),sort_keys=True).encode()).hexdigest()[:24]
        response=self.client.post('/admin/empiredrop/config',data={'csrf':'test-csrf',
            'empire_api_token':token,'race_slug':'my-real-partner-race'})
        self.assertEqual(response.status_code,409,response.text)
        self.assertEqual(response.json['code'],'editor_updated')
        self.assertEqual(rt.empiredrop._settings()['race_slug'],original_slug)
        self.assertEqual(before,rt.config.state_path.read_bytes())
    def test_public_feed_never_returns_full_names(self):
        value=self.client.get('/public-state').json
        self.assertNotIn('secret_key',json.dumps(value))
        self.assertIn('empiredrop',value)
    def test_race_backup_restore_preserves_explicit_weekly_mode(self):
        rt=self.app.extensions['runtime']
        rt.commit({**rt.admin,'shuffle_weekly':False},rt.revision)
        backup=self.client.get('/admin/backup').json
        self.assertIs(backup['shuffle_weekly'],False)
        rt.commit({**rt.admin,'shuffle_weekly':True},rt.revision)
        empire_before=json.dumps(rt.admin['empiredrop_race'],sort_keys=True)
        preview=self.client.post('/admin/action',data={
            'csrf':'test-csrf','action':'preview_restore','tab':'settings','revision':str(rt.revision),
            'backup':(io.BytesIO(json.dumps(backup).encode()),'synthetic-backup.json'),
        },content_type='multipart/form-data')
        self.assertEqual(preview.status_code,200,preview.text)
        token=re.search(r'name="restore_token" value="([^"]+)"',preview.text)
        self.assertIsNotNone(token)
        restored=self.client.post('/admin/action',data={
            'csrf':'test-csrf','action':'restore','tab':'settings',
            'revision':str(rt.revision),'restore_token':token.group(1),
        })
        self.assertEqual(restored.status_code,303,restored.text)
        self.assertIs(rt.store.admin()[1]['shuffle_weekly'],False)
        self.assertEqual(json.dumps(rt.admin['empiredrop_race'],sort_keys=True),empire_before)
    def test_health_routes(self):
        self.assertEqual(self.client.get('/healthz').status_code,200)
        self.assertEqual(self.client.get('/readyz').status_code,200)

if __name__=='__main__':unittest.main()
