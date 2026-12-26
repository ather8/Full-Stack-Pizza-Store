from schema import Roles

NEW_USER = {"name": "Sam", "email": "sam@test.com", "password": "pw12345", "role": "Cashier"}


def test_first_user_is_bootstrapped_as_admin_without_a_token(client):
    # Even though the request asks for Cashier, the first user must be Admin.
    resp = client.post("/users/", json=NEW_USER)
    assert resp.status_code == 200
    assert resp.json()["role"] == "Admin"


def test_creating_users_after_bootstrap_requires_authentication(client, make_user):
    make_user(Roles.ADMIN)
    resp = client.post("/users/", json=NEW_USER)
    assert resp.status_code == 401


def test_non_admin_cannot_create_users(client, auth_headers):
    headers = auth_headers(Roles.MANAGER)
    resp = client.post("/users/", json=NEW_USER, headers=headers)
    assert resp.status_code == 403


def test_admin_can_create_user_with_requested_role(client, auth_headers):
    headers = auth_headers(Roles.ADMIN)
    resp = client.post("/users/", json=NEW_USER, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["role"] == "Cashier"
    assert "hashed_password" not in resp.json()


def test_login_returns_bearer_token(client, make_user):
    make_user(Roles.CASHIER, email="c@test.com", password="pw12345")
    resp = client.post("/login", data={"username": "c@test.com", "password": "pw12345"})
    assert resp.status_code == 200
    assert resp.json()["token_type"] == "bearer"
    assert resp.json()["access_token"]


def test_login_with_wrong_password_fails(client, make_user):
    make_user(Roles.CASHIER, email="c@test.com", password="pw12345")
    resp = client.post("/login", data={"username": "c@test.com", "password": "wrong"})
    assert resp.status_code == 401


def test_login_with_unknown_email_fails(client):
    resp = client.post("/login", data={"username": "ghost@test.com", "password": "x"})
    assert resp.status_code == 401


def test_me_returns_the_logged_in_user(client, auth_headers):
    headers = auth_headers(Roles.MANAGER)
    resp = client.get("/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == "manager@test.com"
    assert resp.json()["role"] == "Manager"


def test_me_without_token_is_unauthorized(client):
    assert client.get("/me").status_code == 401


def test_me_with_invalid_token_is_unauthorized(client):
    resp = client.get("/me", headers={"Authorization": "Bearer garbage"})
    assert resp.status_code == 401


def test_only_admin_can_list_users(client, auth_headers):
    headers = auth_headers(Roles.CASHIER)
    assert client.get("/users/", headers=headers).status_code == 403


def test_admin_can_list_users(client, auth_headers):
    headers = auth_headers(Roles.ADMIN)
    resp = client.get("/users/", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_get_missing_user_returns_404(client, auth_headers):
    headers = auth_headers(Roles.ADMIN)
    assert client.get("/users/9999", headers=headers).status_code == 404
