import datetime as dt


def _ids(client, h):
    pmos = {p["name"]: p["id"] for p in client.get("/api/pmos", headers=h).json()}
    projects = {p["code"]: p["id"] for p in client.get("/api/projects", headers=h).json()}
    return pmos, projects


def test_new_project_wizard_creates_pmo_and_compliance(client, login):
    h = login("epmo@pmo.local")
    pmos, _ = _ids(client, h)
    types = {t["code"]: t for t in client.get("/api/catalog/project-types", headers=h).json()}
    hipaa = [f["id"] for f in types["HEALTHCARE"]["required_frameworks"]]
    r = client.post("/api/projects", headers=h, json={
        "name": "Tele-ICU Rollout", "category": "HEALTHCARE", "framework_ids": hipaa,
        "start_date": str(dt.date.today()), "end_date": str(dt.date.today() + dt.timedelta(days=200)),
        "new_pmo": {"name": "Tele-ICU PMO", "pmo_type": "PROJECT", "parent_id": pmos["Development PMO"]}})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["pmo"] == "Tele-ICU PMO" and p["controls_created"] > 0
    comp = client.get(f"/api/projects/{p['id']}/compliance", headers=h).json()
    assert {"HIPAA"} <= {f["code"] for f in comp["frameworks"]}


def test_custom_compliance_upload(client, login):
    h = login("epmo@pmo.local")
    pmos, projects = _ids(client, h)
    csv = "ref,title,domain,phase,evidence,severity\nC-1,Encrypt client exports,Data,Execution,Config screenshot,HIGH\n" \
          "C-2,Quarterly access review,Access,Closure,Review log,MEDIUM\n"
    r = client.post("/api/compliance/frameworks", headers=h, files={"file": ("controls.csv", csv, "text/csv")},
                    data={"name": "Client InfoSec Addendum", "pmo_id": pmos["Apollo Health Account PMO"], "project_id": projects["EHR-05"]})
    assert r.status_code == 200, r.text
    assert r.json()["controls_count"] == 2


def test_sow_upload_and_apply(client, login):
    h = login("health.pm@pmo.local")
    pmos, projects = _ids(client, login("epmo@pmo.local"))
    sow = ("STATEMENT OF WORK - EHR Integration Hub\nScope: Build FHIR integration APIs.\n"
           "Milestones:\n- Interface design sign-off: 15 Jan 2027\n- Go-live: 30 Jun 2027\n"
           "Deliverables:\n- Integration test report due 01 May 2027\nAssumptions:\n- Client provides sandbox access\n")
    up = client.post(f"/api/pmos/{pmos['Apollo Health Account PMO']}/knowledge", headers=h,
                     files={"file": ("sow.txt", sow, "text/plain")}, data={"doc_type": "SOW", "project_id": projects["EHR-05"]})
    assert up.status_code == 200, up.text
    applied = client.post(f"/api/knowledge/{up.json()['id']}/apply", headers=h)
    assert applied.status_code == 200, applied.text
    assert applied.json()["created"]["milestones"] >= 1


def test_bot_rrf_needs_approval_then_allocates(client, login):
    h = login("epmo@pmo.local")
    r = client.post("/api/bot/chat", headers=h, json={"message": "Raise an RRF for a React developer on Patient Portal 2.0 from next week for 3 months"})
    assert r.status_code == 200, r.text
    actions = r.json()["actions"]
    assert actions, r.json()["reply"]
    ok = client.post(f"/api/bot/actions/{actions[0]['id']}/approve", headers=h)
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "EXECUTED"


def test_bot_respects_rbac(client, login):
    r = client.post("/api/bot/chat", headers=login("client@pmo.local"), json={"message": "status of Core Banking Open APIs"})
    assert r.status_code == 200
    assert "Northwind" not in r.json()["reply"] or "access" in r.json()["reply"].lower()


def test_tamil_query(client, login):
    r = client.post("/api/bot/chat", headers=login("epmo@pmo.local"), json={"message": "Patient Portal 2.0 திட்டத்தின் நிலை என்ன?"})
    assert r.status_code == 200 and r.json()["reply"]
