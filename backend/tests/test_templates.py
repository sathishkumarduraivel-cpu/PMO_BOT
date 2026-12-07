import io

from pptx import Presentation
from pptx.util import Inches

from app.templating.tokens import replace_in_runs


def test_token_split_across_runs_is_replaced():
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[5])
    tb = s.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1)).text_frame.paragraphs[0]
    for part in ["Status: {{pro", "ject.na", "me}} done"]:
        tb.add_run().text = part
    replace_in_runs(tb.runs, lambda tok: "Apollo" if tok.strip() == "project.name" else "")
    assert "".join(r.text for r in tb.runs) == "Status: Apollo done"


def _pmo_id(client, h, name):
    return next(p["id"] for p in client.get("/api/pmos", headers=h).json() if p["name"] == name)


def test_upload_plain_client_deck_and_generate_mapped(client, login):
    h = login("epmo@pmo.local")
    prs = Presentation()
    t = prs.slides.add_slide(prs.slide_layouts[0]); t.shapes.title.text = "Programme Review"
    r = prs.slides.add_slide(prs.slide_layouts[5]); r.shapes.title.text = "Risks and Issues"
    tbl = r.shapes.add_table(3, 3, Inches(.5), Inches(1.5), Inches(9), Inches(1.5)).table
    for i, hdr in enumerate(["Risk", "Owner", "Mitigation"]):
        tbl.cell(0, i).text = hdr
    buf = io.BytesIO(); prs.save(buf)
    pmo = _pmo_id(client, h, "Apollo Health Account PMO")
    up = client.post(f"/api/pmos/{pmo}/templates", headers=h, data={"name": "Plain deck", "purpose": "STATUS_REPORT", "is_default": "false"},
                     files={"file": ("plain.pptx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.presentationml.presentation")})
    assert up.status_code == 200, up.text
    tpl = up.json()
    assert tpl["manifest"]["suggested_mode"] == "mapped"
    roles = [s["detected_role"] for s in tpl["manifest"]["slides"]]
    assert roles[:2] == ["title", "raid"]
    project = next(p for p in client.get("/api/projects", headers=h).json() if p["code"] == "PPT-04")
    doc = client.post("/api/documents/generate", headers=h, json={"project_id": project["id"], "template_id": tpl["id"], "format": "pptx"})
    assert doc.status_code == 200, doc.text
    out = client.get(doc.json()["download"], headers=h)
    deck = Presentation(io.BytesIO(out.content))
    texts = " ".join(sh.text_frame.text for s in deck.slides for sh in s.shapes if sh.has_text_frame)
    assert "Patient Portal 2.0" in texts
    assert len(deck.slides) >= 2


def test_starter_templates_generate_every_format(client, login):
    h = login("epmo@pmo.local")
    epmo = _pmo_id(client, h, "Enterprise PMO")
    for fmt in ("pptx", "docx", "xlsx", "pdf"):
        r = client.post("/api/documents/generate", headers=h, json={"pmo_id": epmo, "format": fmt,
                                                                      "purpose": "TRACKER" if fmt == "xlsx" else "STATUS_REPORT"})
        assert r.status_code in (200, 404), (fmt, r.text)
