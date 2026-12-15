from app.models.enums import Skill


def test_health(client) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_every_skill_has_an_italian_label(client) -> None:
    body = client.get("/reference/skills").json()
    assert {s["code"] for s in body} == {s.value for s in Skill}
    assert all(s["label_it"] for s in body)
