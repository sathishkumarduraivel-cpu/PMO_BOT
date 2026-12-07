def test_login_rejects_bad_password(client):
    assert client.post("/api/auth/login", json={"email": "epmo@pmo.local", "password": "nope"}).status_code == 401


def test_epmo_head_sees_whole_portfolio(client, login):
    projects = client.get("/api/projects", headers=login("epmo@pmo.local")).json()
    assert len(projects) >= 9


def test_client_stakeholder_only_sees_their_account(client, login):
    h = login("client@pmo.local")
    projects = client.get("/api/projects", headers=h).json()
    assert projects and all("Apollo" in p["pmo"] or p["pmo"] == "Patient Portal Squad" for p in projects)
    other = client.get("/api/projects", headers=login("epmo@pmo.local")).json()
    bank = next(p for p in other if p["pmo"].startswith("Northwind"))
    assert client.get(f"/api/projects/{bank['id']}", headers=h).status_code == 403


def test_finance_hidden_without_permission(client, login):
    dash = client.get("/api/dashboards/epmo", headers=login("client@pmo.local")).json()
    assert dash["finance_visible"] is False


def test_pmo_roles_cascade_to_sub_pmos(client, login):
    # Dev PMO lead manages the Apollo account PMO (a child of Development PMO) without a direct membership there
    me = client.get("/api/me", headers=login("dev.lead@pmo.local")).json()
    pmos = {p["name"]: p["id"] for p in client.get("/api/pmos", headers=login("admin@pmo.local")).json()}
    assert "template.manage" in me["permissions"]["by_pmo"][str(pmos["Apollo Health Account PMO"])]


def test_team_member_cannot_admin(client, login):
    h = login("dev@pmo.local")
    assert client.get("/api/admin/users", headers=h).status_code == 403
    assert client.put("/api/admin/roles", headers=h, json={"name": "X", "label": "X", "scope": "GLOBAL", "permissions": []}).status_code == 403
