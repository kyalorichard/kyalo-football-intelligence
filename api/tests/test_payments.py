from app.main import CheckoutRequest, _json_setting


def test_plan_prices_are_read_as_server_configuration():
    prices = _json_setting('{"starter": 400, "professional": 900}')
    assert prices["starter"] == 400
    assert prices["professional"] == 900


def test_invalid_plan_json_falls_back_to_empty_configuration():
    assert _json_setting("not-json") == {}


def test_checkout_request_does_not_accept_customer_supplied_amount():
    request = CheckoutRequest(plan="starter")
    assert request.plan == "starter"
    assert not hasattr(request, "amount")
