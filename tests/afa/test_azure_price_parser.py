from afa.providers.azure_live import calculate_runway, select_linux_payg_price


def _item(**overrides):
    item = {
        "serviceName": "Virtual Machines",
        "armSkuName": "Standard_E48d_v5",
        "armRegionName": "eastus",
        "type": "Consumption",
        "unitOfMeasure": "1 Hour",
        "currencyCode": "USD",
        "isPrimaryMeterRegion": True,
        "retailPrice": 3.2,
        "meterName": "E48d v5",
        "productName": "Virtual Machines Edsv5 Series",
        "meterId": "linux-payg",
    }
    item.update(overrides)
    return item


def test_price_parser_rejects_windows_spot_reservation_and_devtest():
    payload = {"Items": [
        _item(),
        _item(productName="Virtual Machines Edsv5 Series Windows", meterId="windows"),
        _item(meterName="E48d v5 Spot", meterId="spot", retailPrice=0.8),
        _item(type="Reservation", reservationTerm="1 Year", meterId="reservation"),
        _item(type="DevTestConsumption", meterId="devtest"),
        _item(isPrimaryMeterRegion=False, meterId="secondary"),
    ]}
    result = select_linux_payg_price(payload, "Standard_E48d_v5", "eastus", "2026-08-29T00:00:00Z")
    assert result["status"] == "VERIFIED"
    assert result["retail_usd_per_hour"] == 3.2
    assert result["meter_id"] == "linux-payg"
    assert calculate_runway(3.2)["hours_for_200_usd"] == 62.5


def test_conflicting_primary_linux_prices_are_not_guessed():
    result = select_linux_payg_price(
        {"Items": [_item(), _item(retailPrice=3.4, meterId="other")]},
        "Standard_E48d_v5",
        "eastus",
    )
    assert result["status"] == "AMBIGUOUS"
    assert result["retail_usd_per_hour"] == "UNKNOWN"

