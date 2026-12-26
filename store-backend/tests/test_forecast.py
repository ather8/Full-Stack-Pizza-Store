import pickle

from ml import predict
from schema import Roles


def _known_product_name():
    with open("ml/models/product_mapping.pkl", "rb") as f:
        return next(iter(pickle.load(f).values()))


def test_unknown_product_gets_no_forecast():
    assert predict.forecast("Product That Was Never Trained", [5] * 14) is None


def test_known_product_gets_seven_day_forecast():
    result = predict.forecast(_known_product_name(), [5] * 14)

    assert result is not None
    assert len(result) == 7
    for day in result:
        assert set(day) == {"date", "predicted_quantity"}
        assert isinstance(day["predicted_quantity"], int)


def test_dates_are_consecutive_days():
    from datetime import date, timedelta

    result = predict.forecast(_known_product_name(), [5] * 14)
    expected = [str(date.today() + timedelta(days=i)) for i in range(1, 8)]
    assert [d["date"] for d in result] == expected


def test_get_season_maps_months():
    assert predict.get_season(1) == 0   # winter
    assert predict.get_season(4) == 1   # spring
    assert predict.get_season(7) == 2   # summer
    assert predict.get_season(10) == 3  # autumn


def test_forecast_endpoint_refuses_products_with_no_sales_history(
    client, auth_headers, make_product
):
    product = make_product()
    resp = client.get(f"/forecast/{product.id}", headers=auth_headers(Roles.MANAGER))
    assert resp.status_code == 400
    assert "Insufficient transaction history" in resp.json()["detail"]


def test_forecast_endpoint_is_closed_to_cashiers(client, auth_headers, make_product):
    product = make_product()
    resp = client.get(f"/forecast/{product.id}", headers=auth_headers(Roles.CASHIER))
    assert resp.status_code == 403
