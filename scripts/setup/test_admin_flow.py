import os

os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import requests

LOGIN = "http://127.0.0.1:8090/api/authentication/login"
creds = {"email": "egeademgirgin0017@gmail.com", "password": "admin123"}

r = requests.post(LOGIN, json=creds)
print("login_status:", r.status_code)
print(
    "login_body keys:",
    (
        list(r.json().keys())
        if r.headers.get("content-type", "").startswith("application/json")
        else r.text[:100]
    ),
)

tok = r.json().get("token", "")
print("token_len:", len(tok))

h = {"Authorization": "Bearer " + tok}
print("users_me:", requests.get("http://127.0.0.1:8090/api/users/me", headers=h).json())
stats = requests.get("http://127.0.0.1:8090/api/admin/stats", headers=h)
print("stats_status:", stats.status_code, "body:", stats.json())
users = requests.get("http://127.0.0.1:8090/api/admin/users", headers=h)
print("users_status:", users.status_code, "count:", len(users.json().get("users", [])))
