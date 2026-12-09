def test_requires_auth(client):
    assert client.get("/api/v1/projects").status_code == 401
    assert client.get("/api/v1/auth/setup").json() == {"needs_setup": True}


def test_setup_only_once_and_login(client):
    body = {"name": "Sanne", "email": "Sanne@Example.com", "password": "geheim123"}
    assert client.post("/api/v1/auth/setup", json=body).status_code == 201
    assert client.post("/api/v1/auth/setup", json=body).status_code == 409
    assert client.post("/api/v1/auth/login", json={"email": "sanne@example.com", "password": "fout1234"}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "sanne@example.com", "password": "geheim123"})
    assert r.status_code == 200
    tok = r.json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/v1/auth/me", headers=h).json()["name"] == "Sanne"
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 204
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_second_user_and_api_token(authed):
    r = authed.post("/api/v1/users", json={"name": "Partner", "email": "p@example.com", "password": "geheim456"})
    assert r.status_code == 201
    assert len(authed.get("/api/v1/users").json()) == 2

    r = authed.post("/api/v1/tokens", json={"name": "agent"})
    assert r.status_code == 201
    raw = r.json()["token"]
    assert raw.startswith("pk_")
    h = {"Authorization": f"Bearer {raw}"}
    assert authed.get("/api/v1/projects", headers=h).status_code == 200
    tokens = authed.get("/api/v1/tokens").json()
    assert len(tokens) == 1 and "token" not in tokens[0]
    assert authed.delete(f"/api/v1/tokens/{tokens[0]['id']}").status_code == 204
    assert authed.get("/api/v1/projects", headers=h).status_code == 401


def test_project_crud_and_priority(authed):
    kitchen = authed.post(
        "/api/v1/projects",
        json={"title": "Keuken", "category": "house", "urgency": "wish", "cost_min_cents": 1500000, "cost_max_cents": 2500000},
    ).json()
    boiler = authed.post(
        "/api/v1/projects",
        json={"title": "CV-ketel", "category": "house", "urgency": "must", "target_date": "2027-01-15"},
    ).json()
    assert boiler["created_by"] == "Sanne"
    lst = authed.get("/api/v1/projects").json()
    assert [p["title"] for p in lst] == ["CV-ketel", "Keuken"]
    assert lst[0]["priority_rank"] == 1

    r = authed.patch(f"/api/v1/projects/{kitchen['id']}", json={"status": "dropped", "target_date": None})
    assert r.status_code == 200 and r.json()["status"] == "dropped"
    assert [p["title"] for p in authed.get("/api/v1/projects?open_only=true").json()] == ["CV-ketel"]
    assert len(authed.get("/api/v1/projects?status=dropped").json()) == 1
    assert len(authed.get("/api/v1/projects?q=ketel").json()) == 1

    bad = authed.patch(f"/api/v1/projects/{kitchen['id']}", json={"cost_min_cents": 9999999999})
    assert bad.status_code == 422
    assert authed.post("/api/v1/projects", json={"title": "x", "urgency": "later"}).status_code == 422
    assert authed.delete(f"/api/v1/projects/{kitchen['id']}").status_code == 204
    assert authed.get(f"/api/v1/projects/{kitchen['id']}").status_code == 404


def test_quotes_chosen_and_attachment(authed):
    p = authed.post("/api/v1/projects", json={"title": "Airco", "cost_min_cents": 200000, "cost_max_cents": 400000}).json()
    base = f"/api/v1/projects/{p['id']}/quotes"
    q1 = authed.post(base, json={"supplier": "A", "amount_cents": 300000, "chosen": True}).json()
    q2 = authed.post(base, json={"supplier": "B", "amount_cents": 280000, "valid_until": "2000-01-01"}).json()
    assert q2["expired"] is True
    authed.patch(f"{base}/{q2['id']}", json={"chosen": True})
    full = authed.get(f"/api/v1/projects/{p['id']}").json()
    chosen = [q for q in full["quotes"] if q["chosen"]]
    assert [q["supplier"] for q in chosen] == ["B"]
    assert full["expected_cost"] == {"min_cents": 280000, "max_cents": 280000, "source": "chosen_quote"}

    r = authed.put(f"{base}/{q1['id']}/attachment", files={"file": ("offerte.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert r.status_code == 200
    url = r.json()["attachment_url"]
    d = authed.get(url)
    assert d.status_code == 200 and d.content == b"%PDF-1.4 test"
    bad = authed.put(f"{base}/{q1['id']}/attachment", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert bad.status_code == 415
    assert authed.delete(f"{base}/{q1['id']}").status_code == 204


def test_pros_cons(authed):
    p = authed.post("/api/v1/projects", json={"title": "Auto"}).json()
    base = f"/api/v1/projects/{p['id']}/pros-cons"
    authed.post(base, json={"kind": "pro", "text": "Zuinig", "weight": 3})
    c = authed.post(base, json={"kind": "con", "text": "Duur"}).json()
    full = authed.get(f"/api/v1/projects/{p['id']}").json()
    assert full["pro_con_balance"] == 1 and full["pro_count"] == 1 and full["con_count"] == 1
    authed.patch(f"{base}/{c['id']}", json={"weight": 1})
    assert authed.get(f"/api/v1/projects/{p['id']}").json()["pro_con_balance"] == 2
    assert authed.delete(f"{base}/{c['id']}").status_code == 204


def test_payback(authed):
    p = authed.post(
        "/api/v1/projects",
        json={
            "title": "Thuisbatterij",
            "category": "sustainable",
            "sustainability": {"investment_cents": 600000, "annual_savings_cents": 60000, "lifetime_years": 15},
        },
    ).json()
    assert p["payback"]["payback_years"] == 10.0
    assert p["payback"]["lifetime_net_savings_cents"] == 300000
    assert p["payback"]["pays_back_within_lifetime"] is True

    # Zonder handmatige investering: midden van de raming, min subsidie
    authed.patch(f"/api/v1/projects/{p['id']}", json={"cost_min_cents": 400000, "cost_max_cents": 600000})
    r = authed.put(
        f"/api/v1/projects/{p['id']}/sustainability",
        json={"subsidy_cents": 100000, "annual_savings_cents": 50000},
    )
    assert r.status_code == 200
    pb = authed.get(f"/api/v1/projects/{p['id']}").json()["payback"]
    assert pb["investment_source"] == "estimate"
    assert pb["net_investment_cents"] == 400000
    assert pb["payback_years"] == 8.0


def test_summary_and_export(authed):
    authed.post("/api/v1/projects", json={"title": "A", "urgency": "must", "target_date": "2027-03-01", "cost_min_cents": 100, "cost_max_cents": 200})
    authed.post("/api/v1/projects", json={"title": "B", "urgency": "wish", "target_date": "2027-06-01", "cost_min_cents": 1000, "cost_max_cents": 1000})
    authed.post("/api/v1/projects", json={"title": "C", "urgency": "wish"})
    authed.post("/api/v1/projects", json={"title": "D", "urgency": "must", "status": "done", "target_date": "2027-01-01", "cost_min_cents": 5})
    s = authed.get("/api/v1/summary").json()
    assert s["open_project_count"] == 3
    y2027 = next(b for b in s["by_year"] if b["year"] == 2027)
    assert y2027["must"] == {"min_cents": 100, "max_cents": 200, "count": 1}
    assert y2027["wish"]["min_cents"] == 1000
    assert y2027["total"]["max_cents"] == 1200
    none = next(b for b in s["by_year"] if b["year"] is None)
    assert none["unknown_cost_count"] == 1
    assert s["top_priorities"][0]["title"] == "A"
    assert s["by_status"]["done"] == 1

    e = authed.get("/api/v1/export").json()
    assert len(e["projects"]) == 4 and "password_hash" not in e["users"][0]


def test_openapi_and_frontend(client):
    spec = client.get("/api/openapi.json").json()
    assert "/api/v1/projects" in spec["paths"]
    assert spec["components"]["securitySchemes"]
    home = client.get("/")
    assert home.status_code == 200
    # De web-app opent op de projectenlijst; er is geen aparte overzichtspagina meer.
    assert 'href="#/" data-tab="list"' in home.text
    assert "#/overzicht" not in home.text
    assert "#/overzicht" not in client.get("/static/app.js").text
    assert client.get("/healthz").json() == {"ok": True}


def test_login_rate_limit(authed):
    for _ in range(10):
        authed.post("/api/v1/auth/login", json={"email": "sanne@example.com", "password": "verkeerd1"})
    r = authed.post("/api/v1/auth/login", json={"email": "sanne@example.com", "password": "geheim123"})
    assert r.status_code == 429


def test_migration_drops_value_score(tmp_path, monkeypatch):
    """Een bestaande database met de oude kolom value_score blijft werken."""
    import sqlite3

    from sqlalchemy import inspect

    from app import config, db

    db_path = tmp_path / "old.db"
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path / "uploads")
    db.init_db(f"sqlite:///{db_path}")
    db.engine.dispose()
    with sqlite3.connect(db_path) as conn:
        conn.execute("ALTER TABLE project ADD COLUMN value_score INTEGER NOT NULL DEFAULT 3")

    db.init_db(f"sqlite:///{db_path}")
    assert "value_score" not in {c["name"] for c in inspect(db.engine).get_columns("project")}
