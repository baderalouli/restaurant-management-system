import os, sys, tempfile
_tmp=tempfile.mkdtemp(prefix="rms_test_")
os.environ["DATABASE_URL"]=f"sqlite:///{_tmp}/test.db"
os.environ["SECRET_KEY"]="test-secret"
sys.path.insert(0, os.path.join(os.path.dirname(__file__),"..","..","apps","backend"))
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.seed import seed
@pytest.fixture(scope="session")
def client():
    seed()
    with TestClient(app) as c: yield c
def login(client,u,p):
    r=client.post("/api/auth/login",json={"username":u,"password":p}); assert r.status_code==200,r.text
    return {"Authorization":f"Bearer {r.json()['access_token']}"}
@pytest.fixture(scope="session")
def admin(client): return login(client,"admin","Admin123!")
@pytest.fixture(scope="session")
def manager(client): return login(client,"manager","Manager123!")
@pytest.fixture(scope="session")
def cashier(client): return login(client,"cashier","Cashier123!")
@pytest.fixture(scope="session")
def kitchen(client): return login(client,"kitchen","Kitchen123!")
