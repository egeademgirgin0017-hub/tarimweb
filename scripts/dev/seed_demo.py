"""test-requests JSON'larıyla kayıt, tarla, cihaz ve sahte sensör verisi basar."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUESTS_DIR = ROOT / "test-requests"
BASE_URL = "http://127.0.0.1:5000"


def load_json(name: str) -> dict:
    return json.loads((REQUESTS_DIR / name).read_text(encoding="utf-8"))


def api(
    path: str,
    method: str = "GET",
    body: dict | None = None,
    headers: dict | None = None,
):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"error": raw}
        return exc.code, payload


def main() -> int:
    user = load_json("register_user.json")
    login = load_json("login_user.json")
    farm = load_json("create_farm.json")
    device = load_json("register_device.json")
    reading = load_json("send_sensor_data.json")

    status, body = api("/api/users/register", "POST", user)
    if status not in (201, 409):
        print("Kayıt başarısız:", status, body)
        return 1
    if status == 409:
        print("Kullanıcı zaten var, giriş deneniyor.")
    else:
        print("Kullanıcı oluşturuldu:", body.get("user_id"))

    status, body = api("/api/authentication/login", "POST", login)
    if status != 200 or not body.get("token"):
        print("Giriş başarısız:", status, body)
        return 1

    token = body["token"]
    auth = {"Authorization": "Bearer " + token}
    print("Giriş tamam:", body.get("email") or login["email"])

    status, body = api("/api/farms", "POST", farm, auth)
    if status != 201:
        print("Tarla oluşturulamadı:", status, body)
        return 1
    farm_id = body["farm_id"]
    print("Tarla:", farm_id)

    device_payload = {**device, "farm_id": farm_id}
    status, body = api("/api/devices/register", "POST", device_payload, auth)
    if status != 201:
        print("Cihaz kaydı başarısız:", status, body)
        return 1
    device_id = body["device_id"]
    device_token = body["device_token"]
    print("Cihaz:", device_id)

    for i in range(12):
        payload = {
            "temperature": reading["temperature"] + (i % 3) * 0.4,
            "humidity": reading["humidity"] + (i % 4),
            "soil_moisture": reading["soil_moisture"] + (i % 5) - 2,
            "light": reading["light"] + i * 8,
        }
        status, body = api(
            "/api/sensors/data",
            "POST",
            payload,
            {"device-token": device_token},
        )
        if status != 201:
            print("Sensör POST başarısız:", status, body)
            return 1

    status, body = api(
        "/api/sensors/data/" + device_id + "?limit=12", "GET", headers=auth
    )
    print("Okuma sayısı:", body.get("count"), "HTTP", status)
    print("Panel: http://127.0.0.1:5000/dashboard  (ciftci2@test.com / 12345678)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
