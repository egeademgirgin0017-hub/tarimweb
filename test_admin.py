import requests
import json
from app import create_app
from app.database import db
from app.authentication.routes import _make_token
from datetime import datetime, timedelta, UTC

# First, create a test user with known password for login testing
app = create_app()
ctx = app.app_context()
ctx.push()

# Create a test admin user with known password
from werkzeug.security import generate_password_hash
test_email = "testadmin@example.com"
existing = db.users.find_one({"email": test_email})
if not existing:
    db.users.insert_one({
        "email": test_email,
        "name": "Test Admin",
        "password_hash": generate_password_hash("test1234"),
        "role": "admin",
        "created_at": datetime.now(UTC).replace(tzinfo=None)
    })
    print(f"Created test admin user: {test_email}")
else:
    print(f"Test admin user already exists: {test_email}")

# Test 1: Login with test admin user
print("\n=== TEST 1: Login ===")
login_data = {"email": test_email, "password": "test1234"}
resp = requests.post("http://localhost:8090/api/authentication/login", json=login_data)
print(f"Status: {resp.status_code}")

if resp.status_code == 200:
    token = resp.json().get("token")
    print(f"Token from JSON: {token}")
    
    # Debug: Show all cookies in the jar
    print(f"\n=== Cookie Jar Debug ===")
    for cookie in resp.cookies:
        print(f"  Cookie: {cookie.name}={cookie.value[:30]}... domain={cookie.domain} path={cookie.path} secure={cookie.secure}")
    
    # Test 2: Access admin dashboard with cookies from login response
    print("\n=== TEST 2: Admin Dashboard (with cookies from login) ===")
    resp2 = requests.get("http://localhost:8090/admin/dashboard", cookies=resp.cookies, allow_redirects=False)
    print(f"Status: {resp2.status_code}")
    print(f"Location: {resp2.headers.get('Location', 'NONE')}")
    
    # Test 3: Access admin dashboard with Bearer token
    print("\n=== TEST 3: Admin Dashboard (with Bearer token) ===")
    resp3 = requests.get("http://localhost:8090/admin/dashboard", headers={"Authorization": f"Bearer {token}"}, allow_redirects=False)
    print(f"Status: {resp3.status_code}")
    print(f"Location: {resp3.headers.get('Location', 'NONE')}")
    
    # Test 4: Access admin dashboard with manually set cookie
    print("\n=== TEST 4: Admin Dashboard (with manually set cookie) ===")
    resp4 = requests.get("http://localhost:8090/admin/dashboard", cookies={"token": token}, allow_redirects=False)
    print(f"Status: {resp4.status_code}")
    print(f"Location: {resp4.headers.get('Location', 'NONE')}")
    
    # Test 5: Access admin dashboard with session and cookies
    print("\n=== TEST 5: Admin Dashboard (with session + cookies) ===")
    session = requests.Session()
    session.cookies.update(resp.cookies)
    resp5 = session.get("http://localhost:8090/admin/dashboard", allow_redirects=False)
    print(f"Status: {resp5.status_code}")
    print(f"Location: {resp5.headers.get('Location', 'NONE')}")
    
    # Test 6: Access admin dashboard with cookie but fix domain
    print("\n=== TEST 6: Admin Dashboard (with cookie, fixed domain) ===")
    from http.cookiejar import Cookie
    import time
    cookie = Cookie(
        version=0, name='token', value=token,
        port=None, port_specified=False,
        domain='localhost', domain_specified=True, domain_initial_dot=False,
        path='/', path_specified=True,
        secure=False, expires=int(time.time()) + 7200,
        discard=False, comment=None, comment_url=None,
        rest={'HttpOnly': None}, rfc2109=False
    )
    jar = requests.cookies.RequestsCookieJar()
    jar.set_cookie(cookie)
    resp6 = requests.get("http://localhost:8090/admin/dashboard", cookies=jar, allow_redirects=False)
    print(f"Status: {resp6.status_code}")
    print(f"Location: {resp6.headers.get('Location', 'NONE')}")
else:
    print("Login failed!")
