from schema import Roles


def _stock(client, headers, product_id):
    return client.get(f"/products/{product_id}", headers=headers).json()["quantity"]


def test_cashier_sale_deducts_stock_and_snapshots_price(client, auth_headers, make_product):
    product = make_product(price=10.0, quantity=20)
    headers = auth_headers(Roles.CASHIER)

    resp = client.post(
        "/transactions/", json={"product_id": product.id, "quantity": 3}, headers=headers
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 30.0
    assert body["price_at_sale"] == 10.0
    assert body["product_name"] == product.name
    assert _stock(client, headers, product.id) == 17


def test_sale_with_insufficient_stock_is_rejected_and_stock_unchanged(
    client, auth_headers, make_product
):
    product = make_product(quantity=2)
    headers = auth_headers(Roles.CASHIER)

    resp = client.post(
        "/transactions/", json={"product_id": product.id, "quantity": 5}, headers=headers
    )

    assert resp.status_code == 400
    assert _stock(client, headers, product.id) == 2


def test_sale_of_unknown_product_returns_404(client, auth_headers):
    resp = client.post(
        "/transactions/",
        json={"product_id": 9999, "quantity": 1},
        headers=auth_headers(Roles.CASHIER),
    )
    assert resp.status_code == 404


def test_sale_quantity_must_be_positive(client, auth_headers, make_product):
    product = make_product()
    headers = auth_headers(Roles.CASHIER)
    for qty in (0, -1):
        resp = client.post(
            "/transactions/", json={"product_id": product.id, "quantity": qty}, headers=headers
        )
        assert resp.status_code == 422


def test_only_cashiers_can_make_sales(client, auth_headers, make_product):
    product = make_product()
    resp = client.post(
        "/transactions/",
        json={"product_id": product.id, "quantity": 1},
        headers=auth_headers(Roles.ADMIN),
    )
    assert resp.status_code == 403


def test_bulk_checkout_commits_every_line(client, auth_headers, make_product):
    pizza = make_product(name="Margherita", price=10.0, quantity=10)
    salad = make_product(name="Caesar Salad", size="Small", price=6.0, quantity=10)
    headers = auth_headers(Roles.CASHIER)

    resp = client.post(
        "/transactions/bulk",
        json={
            "items": [
                {"product_id": pizza.id, "quantity": 2},
                {"product_id": salad.id, "quantity": 3},
            ]
        },
        headers=headers,
    )

    assert resp.status_code == 200
    assert [t["total"] for t in resp.json()] == [20.0, 18.0]
    assert _stock(client, headers, pizza.id) == 8
    assert _stock(client, headers, salad.id) == 7


def test_bulk_checkout_is_all_or_nothing(client, auth_headers, make_product):
    plenty = make_product(name="Margherita", quantity=10)
    scarce = make_product(name="Caesar Salad", size="Small", quantity=1)
    headers = auth_headers(Roles.CASHIER)

    resp = client.post(
        "/transactions/bulk",
        json={
            "items": [
                {"product_id": plenty.id, "quantity": 2},
                {"product_id": scarce.id, "quantity": 5},  # not enough stock
            ]
        },
        headers=headers,
    )

    assert resp.status_code == 400
    assert "Insufficient quantity" in resp.json()["detail"]
    # The valid line must NOT have been committed either.
    assert _stock(client, headers, plenty.id) == 10
    assert _stock(client, headers, scarce.id) == 1


def test_bulk_checkout_counts_duplicate_lines_together(client, auth_headers, make_product):
    # Two lines of 3 each pass a stock check of 5 individually, but not together.
    product = make_product(quantity=5)
    headers = auth_headers(Roles.CASHIER)

    resp = client.post(
        "/transactions/bulk",
        json={
            "items": [
                {"product_id": product.id, "quantity": 3},
                {"product_id": product.id, "quantity": 3},
            ]
        },
        headers=headers,
    )

    assert resp.status_code == 400
    assert _stock(client, headers, product.id) == 5


def test_bulk_checkout_reports_unknown_product(client, auth_headers):
    resp = client.post(
        "/transactions/bulk",
        json={"items": [{"product_id": 9999, "quantity": 1}]},
        headers=auth_headers(Roles.CASHIER),
    )
    assert resp.status_code == 400
    assert "not found" in resp.json()["detail"]


def test_bulk_checkout_rejects_empty_cart(client, auth_headers):
    resp = client.post(
        "/transactions/bulk", json={"items": []}, headers=auth_headers(Roles.CASHIER)
    )
    assert resp.status_code == 422


def test_manager_can_list_transactions_but_cashier_cannot(client, auth_headers, make_product):
    product = make_product()
    cashier = auth_headers(Roles.CASHIER)
    client.post("/transactions/", json={"product_id": product.id, "quantity": 1}, headers=cashier)

    assert client.get("/transactions/", headers=cashier).status_code == 403

    resp = client.get("/transactions/", headers=auth_headers(Roles.MANAGER))
    assert resp.status_code == 200
    assert len(resp.json()) == 1
