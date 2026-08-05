def test_protected_pages_and_api_require_authentication(raw_client):
    api = raw_client.get("/api/customers")
    page = raw_client.get("/", follow_redirects=False)

    assert api.status_code == 401
    assert api.json() == {"detail": "Authentication required"}
    assert page.status_code == 303
    assert page.headers["location"] == "/login"
    assert raw_client.get("/health").status_code == 200
    assert raw_client.get("/login").status_code == 200


def test_login_cookie_identity_invalid_credentials_and_logout(raw_client):
    invalid = raw_client.post(
        "/api/auth/login", json={"email": "admin@orbit.local", "password": "wrong"}
    )
    assert invalid.status_code == 401

    login = raw_client.post(
        "/api/auth/login",
        json={"email": "admin@orbit.local", "password": "orbit-demo"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "admin"
    assert "orbit_session=" in login.headers["set-cookie"]
    assert "HttpOnly" in login.headers["set-cookie"]
    assert raw_client.get("/api/auth/me").json()["email"] == "admin@orbit.local"

    logout = raw_client.post("/api/auth/logout")
    assert logout.status_code == 200
    assert logout.json() == {"ok": True}
    assert raw_client.get("/api/auth/me").status_code == 401


def test_relationship_workspace_lists_seed_data(client):
    response = client.get("/api/relationships")

    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"contacts", "interactions", "notes", "followups"}
    assert data["contacts"][0]["customer_name"] == "Acme Brasil"
    assert data["interactions"][0]["contact_name"] in {"Marina Costa", "Rafael Lima"}
    assert data["notes"][0]["customer_name"] == "Acme Brasil"
    assert {item["status"] for item in data["followups"]} == {"open"}


def test_create_contact_interaction_note_and_followup(client):
    contact_response = client.post(
        "/api/relationships/contacts",
        json={
            "customer_id": 2,
            "name": "Beatriz Souza",
            "email": "bia@aurora.test",
            "phone": "+55 11 90000-0000",
            "title": "CTO",
        },
    )
    assert contact_response.status_code == 201
    contact = contact_response.json()

    interaction = client.post(
        "/api/relationships/interactions",
        json={
            "customer_id": 2,
            "contact_id": contact["id"],
            "channel": "meeting",
            "summary": "Alinhamento t\u00e9cnico do piloto",
        },
    )
    note = client.post(
        "/api/relationships/notes",
        json={"customer_id": 2, "body": "Prefere implanta\u00e7\u00e3o incremental."},
    )
    followup = client.post(
        "/api/relationships/followups",
        json={
            "customer_id": 2,
            "title": "Enviar arquitetura",
            "due_date": "2026-08-20",
            "status": "open",
        },
    )

    assert interaction.status_code == 201
    assert note.status_code == 201
    assert followup.status_code == 201
    workspace = client.get("/api/relationships").json()
    assert any(item["name"] == "Beatriz Souza" for item in workspace["contacts"])
    assert any(item["summary"] == "Alinhamento t\u00e9cnico do piloto" for item in workspace["interactions"])
    assert any(item["body"] == "Prefere implanta\u00e7\u00e3o incremental." for item in workspace["notes"])
    assert any(item["title"] == "Enviar arquitetura" for item in workspace["followups"])


def test_relationship_rejects_invalid_foreign_keys_and_channel(client):
    missing_customer = client.post(
        "/api/relationships/contacts", json={"customer_id": 999, "name": "Sem conta"}
    )
    bad_channel = client.post(
        "/api/relationships/interactions",
        json={"customer_id": 1, "channel": "fax", "summary": "Canal inv\u00e1lido"},
    )

    assert missing_customer.status_code == 409
    assert bad_channel.status_code == 422
