import pytest
from app import create_app

@pytest.fixture
def client():
    app=create_app({'TESTING':True,'SECRET_KEY':'test','SQLALCHEMY_DATABASE_URI':'sqlite:///:memory:'})
    with app.test_client() as client:
        yield client
    with app.app_context():
        app.db.drop_all()

def register_and_login(client):
    client.post('/register',data={'name':'Test User','email':'user@example.com','password':'password123'})
    return client.post('/login',data={'email':'user@example.com','password':'password123'},follow_redirects=True)

def test_home_loads(client):
    assert client.get('/').status_code==200

def test_register_login(client):
    register_and_login(client)
    assert b'Your recycling activity' in client.get('/dashboard').data

def test_report_submit_and_display(client):
    register_and_login(client)
    response=client.post('/report',data={'item_name':'Old Laptop','category':'Laptop/Computer','quantity':'1','condition':'Damaged','address':'Test address','description':'Screen cracked'},follow_redirects=True)
    assert response.status_code==200
    assert b'Old Laptop' in response.data

def test_admin_status_update(client):
    app=create_app({'TESTING':True,'SECRET_KEY':'test','SQLALCHEMY_DATABASE_URI':'sqlite:///:memory:'})
    with app.app_context():
        admin=app.User(name='Admin',email='admin@example.com',password_hash='x',role='admin')
        user=app.User(name='User',email='u@example.com',password_hash='x')
        app.db.session.add_all([admin,user]); app.db.session.commit()
        report=app.Report(item_name='Phone',category='Mobile Phone',quantity=1,condition='Working',address='Address',user_id=user.id)
        app.db.session.add(report);app.db.session.commit(); rid=report.id
    with app.test_client() as c:
        with c.session_transaction() as s: s.update(user_id=admin.id,name='Admin',role='admin')
        response=c.post(f'/admin/report/{rid}/status',data={'status':'Collected'},follow_redirects=True)
        assert response.status_code==200
        with app.app_context(): assert app.db.session.get(app.Report,rid).status=='Collected'
