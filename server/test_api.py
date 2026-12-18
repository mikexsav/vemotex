import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.previous = app.DATABASE, app.ARTIFACTS
        app.DATABASE = Path(self.tmp.name) / 'test.db'
        app.ARTIFACTS = Path(self.tmp.name) / 'artifacts'
        self.context = TestClient(app.app)
        self.client = self.context.__enter__()
        self.initial_count=len(app.list_runs())
    def tearDown(self):
        self.context.__exit__(None, None, None)
        app.DATABASE, app.ARTIFACTS = self.previous
        self.tmp.cleanup()
    def login(self, code='дис'):
        response=self.client.post('/api/auth/login',json={'code':code,'password':'2026'})
        self.assertEqual(response.status_code,200)
        return response.json()
    def test_auth_required_and_logout_revokes(self):
        self.assertEqual(self.client.get('/api/workspace').status_code,401)
        session=self.login()
        self.assertEqual(self.client.get('/api/auth/me').json()['role'],'dispatcher')
        self.client.post('/api/auth/logout')
        self.assertEqual(self.client.get('/api/workspace',headers={'Authorization':'Bearer '+session['token']}).status_code,401)
    def test_invalid_password_and_rate_limit(self):
        for _ in range(8):
            self.assertEqual(self.client.post('/api/auth/login',json={'code':'дис','password':'bad'}).status_code,401)
        self.assertEqual(self.client.post('/api/auth/login',json={'code':'дис','password':'bad'}).status_code,429)
    def test_roles(self):
        self.login('оп')
        self.assertEqual(self.client.get('/api/workspace').status_code,200)
        self.assertEqual(self.client.get('/api/audit').status_code,403)
        self.assertEqual(self.client.post('/api/jobs',json={'scenario':'01_clear'}).status_code,403)
        self.assertEqual(self.client.post('/api/import',json={'report':'{}','log':'{}'}).status_code,403)
    def test_guest_login_grants_dispatcher_access_only_when_enabled(self):
        with patch.object(app, 'GUEST_LOGIN_ENABLED', False):
            self.assertEqual(self.client.get('/api/auth/options').json(), {'guest': False})
            self.assertEqual(self.client.post('/api/auth/guest').status_code, 404)
        with patch.object(app, 'GUEST_LOGIN_ENABLED', True):
            self.assertEqual(self.client.get('/api/auth/options').json(), {'guest': True})
            response = self.client.post('/api/auth/guest')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['user'], {'code': 'guest', 'name': 'Гость', 'role': 'dispatcher'})
            self.assertEqual(self.client.get('/api/workspace').status_code, 200)
            self.assertEqual(self.client.get('/api/audit').status_code, 200)
            self.assertEqual(self.client.post('/api/auth/logout').status_code, 200)
            self.assertEqual(self.client.get('/api/workspace').status_code, 401)
            token = self.client.post('/api/auth/guest').json()['token']
        with patch.object(app, 'GUEST_LOGIN_ENABLED', False):
            self.assertEqual(self.client.get('/api/workspace', headers={'Authorization': 'Bearer ' + token}).status_code, 401)
    def test_guest_login_sets_a_secure_cookie_on_https(self):
        with patch.object(app, 'GUEST_LOGIN_ENABLED', True):
            with TestClient(app.app, base_url='https://example.test') as client:
                response = client.post('/api/auth/guest')
                self.assertEqual(response.status_code, 200)
                cookie = response.headers['set-cookie'].lower()
                self.assertIn('; secure', cookie)
                self.assertIn('; httponly', cookie)
                self.assertIn('; samesite=strict', cookie)
                self.assertEqual(client.get('/api/auth/me').json()['code'], 'guest')

    def test_real_artifacts_only(self):
        self.login()
        data=self.client.get('/api/workspace').json()
        self.assertEqual(len(data['runs']),self.initial_count)
        self.assertNotIn('robots',data)
        for run in data['runs']:
            detail=self.client.get('/api/runs/'+run['id']).json()
            self.assertEqual(run['ticks'],len(detail['ticks']))
            self.assertEqual(run['score'],detail['report']['score'])
            self.assertEqual(run['duration'],detail['ticks'][-1]['t'])
        self.assertEqual(self.client.post('/api/episodes/'+data['runs'][0]['id']+'/999999/acknowledge').status_code,404)
    def test_import_validation_and_deduplication(self):
        self.login()
        path=next((app.BASE/'test-results/vector').glob('*.json'))
        report=path.read_text(encoding='utf-8'); log=path.with_suffix('.jsonl').read_text(encoding='utf-8')
        self.assertEqual(self.client.post('/api/import',json={'report':report,'log':log}).status_code,200)
        self.assertEqual(len(self.client.get('/api/workspace').json()['runs']),self.initial_count)
        obj=json.loads(report);obj['seed']+=100
        self.assertEqual(self.client.post('/api/import',json={'report':json.dumps(obj),'log':log}).status_code,422)
        self.assertEqual(self.client.post('/api/import',json={'report':'[]','log':'[]'}).status_code,422)
    def test_personal_preferences_and_shared_data(self):
        self.login()
        original=self.client.get('/api/workspace').json()['runs']
        self.assertEqual(self.client.put('/api/preferences',json={'speed':25}).status_code,200)
        self.client.post('/api/auth/logout');self.login('оп')
        self.assertEqual(self.client.get('/api/preferences').json()['speed'],10)
        self.assertEqual(self.client.get('/api/workspace').json()['runs'],original)
    def test_passwords_hashed_and_origin_checked(self):
        self.login()
        with app.db() as conn:
            row=conn.execute('SELECT * FROM employees WHERE code=?',('дис',)).fetchone()
            self.assertNotEqual(row['password_hash'],'2026')
            self.assertEqual(len(row['password_hash']),64)
        self.assertEqual(self.client.put('/api/preferences',json={},headers={'Origin':'https://unrelated.example'}).status_code,403)
    def test_operator_confirmation_visible_to_dispatcher(self):
        self.login('оп')
        episode=self.client.get('/api/workspace').json()['episodes'][0]
        rid,index=episode['id'].split(':')
        path=f'/api/episodes/{rid}/{index}/acknowledge'
        self.assertEqual(self.client.post(path).status_code,200)
        self.assertEqual(self.client.post(path).status_code,200)
        self.client.post('/api/auth/logout');self.login()
        updated=next(e for e in self.client.get('/api/workspace').json()['episodes'] if e['id']==episode['id'])
        self.assertEqual(updated['confirmation']['actor'],'оп')
        audit=self.client.get('/api/audit').json()
        self.assertEqual(sum(a['action']=='Эпизод принят' for a in audit),1)
    def test_eight_test_profiles_and_acquisition_coordinates(self):
        self.login()
        data=self.client.get('/api/workspace').json()
        self.assertEqual(len(data['test_catalog']),8)
        self.assertEqual(sum(t['source']=='engineering' for t in data['test_catalog']),4)
        unknown=next(r for r in data['runs'] if r['scenario']=='v_unknown_start')
        event=next(e for e in unknown['events'] if e['type']=='localized')
        detail=self.client.get('/api/runs/'+unknown['id']).json()
        tick=next(t for t in detail['ticks'] if t['t']==event['t'])
        self.assertEqual([event['x'],event['y']],tick['pe'][:2])
        self.assertFalse(unknown['test_profile']['official'])
        self.assertEqual(self.client.post('/api/jobs',json={'scenario':'v_unknown_start','controller':'baseline'}).status_code,422)

    def test_route_permissions_and_return_confirmation(self):
        previous_simulator=app.SIMULATOR
        app.SIMULATOR=Path(self.tmp.name) / 'simulator'
        scenarios=app.SIMULATOR / 'scenarios'
        scenarios.mkdir(parents=True)
        simulator_entry=app.SIMULATOR / 'amrsim' / '__main__.py'
        simulator_entry.parent.mkdir(parents=True)
        simulator_entry.write_text('',encoding='utf-8')
        (scenarios / '01_clear.json').write_text(json.dumps({'missions':[
            {'from':'warehouse','to':'shop_a'},
            {'from':'shop_a','to':'warehouse'},
        ]}),encoding='utf-8')
        try:
            self.login('оп')
            payload={'origin':'warehouse','destination':'shop_a','scenario':'01_clear','seed':7,'round_trip':True}
            response=self.client.post('/api/routes',json=payload)
            self.assertEqual(response.status_code,201,response.text)
            rid=response.json()['id']
            self.assertEqual(response.json()['operator'],'оп')
            self.assertEqual(self.client.post('/api/routes/'+rid+'/confirm-return').status_code,409)
            self.assertEqual(self.client.post('/api/routes/'+rid+'/reassign',json={'operator':'оп'}).status_code,403)
            self.assertEqual(self.client.post('/api/routes',json={**payload,'destination':'shop_b'}).status_code,422)
            self.client.post('/api/auth/logout');self.login()
            self.assertEqual(self.client.post('/api/routes/'+rid+'/reassign',json={'operator':'дис'}).status_code,422)
            with app.db() as conn:
                conn.execute("UPDATE route_tasks SET status='awaiting_return' WHERE id=?",(rid,))
            self.assertEqual(self.client.post('/api/routes/'+rid+'/cancel').status_code,200)
            self.assertEqual(self.client.post('/api/routes/'+rid+'/confirm-return').status_code,409)
            notifications=self.client.get('/api/workspace').json()['notifications']
            self.assertEqual(notifications,[])
        finally:
            app.SIMULATOR=previous_simulator

if __name__=='__main__': unittest.main()
