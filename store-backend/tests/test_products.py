from schema import Roles

PRODUCT = {
    "name": "Pepperoni",
    "description": "Classic",
    "category": "Classic",
    "price": 12.5,
    "quantity": 30,
    "size": "Large",
}


def test_admin_can_create_product(client, auth_headers):
    resp = client.post("/products/", json=PRODUCT, headers=auth_headers(Roles.ADMIN))
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Pepperoni"
    assert body["created_by"] is not None


def test_cashier_cannot_create_product(client, auth_headers):
    resp = client.post("/products/", json=PRODUCT, headers=auth_headers(Roles.CASHIER))
    assert resp.status_code == 403


def test_create_product_rejects_invalid_payload(client, auth_headers):
    bad = {**PRODUCT, "price": "not-a-number"}
    resp = client.post("/products/", json=bad, headers=auth_headers(Roles.ADMIN))
    assert resp.status_code == 422


def test_products_require_authentication(client):
    assert client.get("/products/").status_code == 401


def test_every_role_can_list_products(client, auth_headers, make_product):
    make_product()
    for role in (Roles.ADMIN, Roles.MANAGER, Roles.CASHIER):
        resp = client.get("/products/", headers=auth_headers(role))
        assert resp.status_code == 200
        assert len(resp.json()) == 1


def test_get_missing_product_returns_404(client, auth_headers):
    resp = client.get("/products/9999", headers=auth_headers(Roles.CASHIER))
    assert resp.status_code == 404


def test_manager_can_update_product(client, auth_headers, make_product):
    product = make_product(price=10.0)
    update = {**PRODUCT, "name": product.name, "size": product.size, "price": 11.0}
    resp = client.put(f"/products/{product.id}", json=update, headers=auth_headers(Roles.MANAGER))
    assert resp.status_code == 200
    assert resp.json()["price"] == 11.0


def test_cashier_cannot_update_product(client, auth_headers, make_product):
    product = make_product()
    resp = client.put(f"/products/{product.id}", json=PRODUCT, headers=auth_headers(Roles.CASHIER))
    assert resp.status_code == 403


def test_only_admin_can_delete_product(client, auth_headers, make_product):
    product = make_product()
    manager = auth_headers(Roles.MANAGER)
    assert client.delete(f"/products/{product.id}", headers=manager).status_code == 403

    admin = auth_headers(Roles.ADMIN)
    assert client.delete(f"/products/{product.id}", headers=admin).status_code == 200
    assert client.get(f"/products/{product.id}", headers=admin).status_code == 404
