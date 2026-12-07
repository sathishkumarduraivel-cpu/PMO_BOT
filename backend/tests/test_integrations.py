import io
import json
import zipfile


def test_only_super_admin_manages_connectors(client, login):
    assert client.get("/api/admin/connectors", headers=login("epmo@pmo.local")).status_code == 403
    r = client.get("/api/admin/connectors", headers=login("admin@pmo.local"))
    assert r.status_code == 200
    ids = {p["id"] for p in r.json()["providers"]}
    assert {"anthropic", "m365", "google_workspace", "zoho_workplace", "azure", "gcp", "aws", "servicenow", "jira"} <= ids


def test_secrets_are_encrypted_and_masked(client, login):
    h = login("admin@pmo.local")
    r = client.put("/api/admin/connectors/servicenow", headers=h,
                   json={"enabled": True, "values": {"instance_url": "https://acme.service-now.com", "username": "pmo",
                                                     "password": "SuperSecret123"}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["values"]["instance_url"] == "https://acme.service-now.com"
    assert "SuperSecret123" not in json.dumps(body) and body["secrets"]["password"].endswith("t123")
    # saving the masked value back must not overwrite the stored secret
    client.put("/api/admin/connectors/servicenow", headers=h, json={"enabled": True, "values": {"password": body["secrets"]["password"]}})
    from app.db import SessionLocal
    from app.integrations.runtime import values
    from app.models import IntegrationConfig
    with SessionLocal() as db:
        row = db.query(IntegrationConfig).filter_by(provider="servicenow").one()
        assert "SuperSecret123" not in row.secrets_enc and values(row)["password"] == "SuperSecret123"


def test_itsm_per_pmo_and_inheritance(client, login):
    h = login("admin@pmo.local")
    tools = client.get("/api/admin/pmo-tools", headers=h).json()
    epmo = next(t for t in tools if t["pmo_type"] == "EPMO")
    assert client.put(f"/api/admin/pmo-tools/{epmo['pmo_id']}/itsm", headers=h, json={"provider": "servicenow"}).status_code == 200
    tools = client.get("/api/admin/pmo-tools", headers=h).json()
    child = next(t for t in tools if t["parent_id"] == epmo["pmo_id"])
    assert child["inherited"]["provider"] == "servicenow"


def test_teams_package_and_tracking(client, login):
    h = login("admin@pmo.local")
    assert client.get("/api/admin/teams/package", headers=h).status_code == 400
    client.put("/api/admin/connectors/m365", headers=h, json={"enabled": False, "values": {"bot_app_id": "11111111-2222-3333-4444-555555555555"}})
    r = client.get("/api/admin/teams/package", headers=h)
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert set(z.namelist()) == {"manifest.json", "color.png", "outline.png"}
    assert json.loads(z.read("manifest.json"))["bots"][0]["botId"].startswith("1111")
    client.post("/api/teams/messages", json={"type": "message", "text": "demo", "from": {"userPrincipalName": "epmo@pmo.local"}})
    client.post("/api/teams/messages", json={"type": "message", "text": "hi", "from": {"userPrincipalName": "nobody@x.com"}})
    st = client.get("/api/admin/teams/status", headers=h).json()
    assert st["stats"]["messages_7d"] >= 1 and st["stats"]["unknown_users_7d"] >= 1
    assert st["messaging_endpoint"].endswith("/api/teams/messages")


def test_bot_introduces_itself(client, login):
    r = client.post("/api/bot/chat", headers=login("dev@pmo.local"), json={"message": "what can you do?", "language": "en"})
    assert "PMO assistant" in r.json()["reply"]
