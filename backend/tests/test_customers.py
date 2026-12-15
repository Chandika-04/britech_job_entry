from app.services.shopkeeper.fake import FakeShopKeeper


def _codes(response):
    return [row["customer_number"] for row in response.json()["customers"]]


def test_list_searches_and_hides_inactive(client):
    fake = FakeShopKeeper.shared()
    everyone = client.get("/api/customers", params={"show_inactive": "true"})
    assert everyone.status_code == 200
    codes = _codes(everyone)
    assert "BAYADV" in codes
    assert "BAYADV-S" not in codes  # ship-to rows are not customers of their own
    assert codes == sorted(codes, key=str.casefold)

    fake.get_customer("BAYADV").active = False
    assert "BAYADV" not in _codes(client.get("/api/customers"))
    assert "BAYADV" in _codes(client.get("/api/customers", params={"show_inactive": "true"}))

    found = client.get("/api/customers", params={"q": "advanced", "show_inactive": "true"})
    assert _codes(found) == ["BAYADV"] and found.json()["total"] == 1


def test_customer_page_shows_shopkeeper_fields_and_ship_tos(client):
    page = client.get("/api/customers/bayadv")  # code lookup ignores case, like ShopKeeper
    assert page.status_code == 200
    body = page.json()
    assert body["customer_number"] == "BAYADV"
    assert body["company"] == "Bay Advanced"
    assert body["payment_terms"] == "Net 30"
    assert body["active"] is True and body["credit_hold"] is False and body["cert_default"] is True
    assert [row["customer_number"] for row in body["ship_tos"]] == ["BAYADV-S"]
    assert client.get("/api/customers/NOPE").status_code == 404


def test_save_name_address_and_cert_but_never_code(client):
    fake = FakeShopKeeper.shared()
    page = client.get("/api/customers/BAYADV").json()
    saved = client.put(
        "/api/customers/BAYADV",
        json={
            "customer_number": "CHANGED",  # ignored: the code can't be changed
            "company": "  Bay Advanced Inc  ",
            "street": "1 New Way",
            "suite": "   ",
            "city": "Newark",
            "state": "CA",
            "postal_code": "94560",
            "country": "",
            "cert_default": False,
            "rowversion": page["rowversion"],
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["customer_number"] == "BAYADV"
    assert body["company"] == "Bay Advanced Inc"
    assert body["suite"] is None and body["country"] is None  # blank is stored as empty, not ""
    assert body["street"] == "1 New Way"
    # Britech keeps the street address in ShopKeeper's Suite column and the unit in its Street column.
    record = fake.get_customer("BAYADV")
    assert record.suite == "1 New Way" and record.street is None
    assert body["cert_default"] is False
    assert fake.get_customer("CHANGED") is None
    assert ("Customer", "BAYADV", "AUTO", "Edit via Automation") in fake.lock_info

    stale = client.put("/api/customers/BAYADV", json={"company": "Again", "rowversion": page["rowversion"]})
    assert stale.status_code == 409
    assert "changed in ShopKeeper" in stale.json()["detail"]

    blank = client.put("/api/customers/BAYADV", json={"company": " ", "rowversion": body["rowversion"]})
    assert blank.status_code == 422


def _new_customer(**changes):
    payload = {
        "customer_number": "NEWCO",
        "company": "New Company",
        "street": "5 Main St",
        "suite": "",
        "city": "Hayward",
        "state": "CA",
        "postal_code": "94545",
        "country": "USA",
        "payment_terms": "Net 30",
        "cert_default": True,
    }
    payload.update(changes)
    return payload


def test_create_customer_with_defaults(client):
    fake = FakeShopKeeper.shared()
    created = client.post("/api/customers", json=_new_customer(suite="Unit 2"))
    assert created.status_code == 201
    body = created.json()
    assert body["customer_number"] == "NEWCO"
    assert body["street"] == "5 Main St" and body["suite"] == "Unit 2"
    assert body["active"] is True and body["credit_hold"] is False
    assert body["payment_terms"] == "Net 30" and body["cert_default"] is True
    record = fake.get_customer("NEWCO")
    assert record.record_type == "Both" and record.tax_code == "non"
    assert record.suite == "5 Main St" and record.street == "Unit 2"
    assert ("Customer", "NEWCO", "AUTO", "Add via Automation") in fake.lock_info
    assert "NEWCO" in _codes(client.get("/api/customers", params={"q": "newco"}))

    again = client.post("/api/customers", json=_new_customer(customer_number="newco"))
    assert again.status_code == 409
    missing = client.post("/api/customers", json=_new_customer(customer_number="OTHER", city="  "))
    assert missing.status_code == 422 and missing.json()["detail"] == "Enter the city."
    assert fake.get_customer("OTHER") is None


def test_payment_terms_list(client):
    terms = client.get("/api/customers/payment-terms")
    assert terms.status_code == 200
    assert "Net 30" in terms.json()["terms"]


def test_contacts_add_edit_primary_delete(client):
    url = "/api/customers/BAYADV/contacts"
    first = client.post(url, json={"name": "Pat Buyer", "email": "pat@example.com", "is_primary": True})
    assert first.status_code == 201
    second = client.post(url, json={"name": "Sam Receiving", "phone": " 555-0100 ", "title": ""})
    contacts = second.json()
    assert [row["name"] for row in contacts] == ["Pat Buyer", "Sam Receiving"]  # primary first
    sam = contacts[1]
    assert sam["phone"] == "555-0100" and sam["title"] is None

    # Making Sam primary takes it off Pat.
    updated = client.put(f"{url}/{sam['id']}", json={"name": "Sam Receiving", "is_primary": True}).json()
    assert [(row["name"], row["is_primary"]) for row in updated] == [("Sam Receiving", True), ("Pat Buyer", False)]

    page = client.get("/api/customers/BAYADV").json()
    assert [row["name"] for row in page["contacts"]] == ["Sam Receiving", "Pat Buyer"]

    assert client.post(url, json={"name": " "}).status_code == 422
    assert client.put(f"/api/customers/OTHER/contacts/{sam['id']}", json={"name": "X"}).status_code == 404
    left = client.delete(f"{url}/{sam['id']}").json()
    assert [row["name"] for row in left] == ["Pat Buyer"]
    assert client.post("/api/customers/NOPE/contacts", json={"name": "X"}).status_code == 404
