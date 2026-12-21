import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db")})
    return app.test_client()


def add(client, **overrides):
    data = {"name": "Dell Latitude 5440", "asset_type": "Laptop", "serial_number": "SN-1",
            "status": "Available", "assigned_to": "", "location": "Office",
            "purchase_date": "2025-01-10", "warranty_end": "2028-01-10", "cost": "1200", "notes": ""}
    data.update(overrides)
    return client.post("/assets/new", data=data)


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_create_and_list(client):
    assert add(client).status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "AST-00001" in page and "Dell Latitude 5440" in page


def test_validation_errors(client):
    res = add(client, name="", status="Assigned", assigned_to="", cost="abc")
    body = res.get_data(as_text=True)
    assert res.status_code == 400
    assert "Name is required" in body
    assert "Enter who the asset is assigned to" in body
    assert "Cost must be a number" in body


def test_duplicate_serial_rejected(client):
    add(client)
    res = add(client, name="Another")
    assert res.status_code == 400
    assert "already exists" in res.get_data(as_text=True)


def test_blank_serials_allowed(client):
    assert add(client, serial_number="").status_code == 302
    assert add(client, serial_number="").status_code == 302


def test_edit(client):
    add(client)
    res = client.post("/assets/1/edit", data={"name": "Dell Latitude 5440", "asset_type": "Laptop",
                                              "status": "Assigned", "assigned_to": "Ravi"})
    assert res.status_code == 302
    assert "Ravi" in client.get("/assets/1").get_data(as_text=True)


def test_search_and_filter(client):
    add(client)
    add(client, name="HP Monitor", asset_type="Monitor", serial_number="SN-2", status="In Repair")
    api = client.get("/api/assets?type=Monitor").get_json()
    assert [a["name"] for a in api] == ["HP Monitor"]
    api = client.get("/api/assets?q=dell").get_json()
    assert [a["name"] for a in api] == ["Dell Latitude 5440"]


def test_export_csv(client):
    add(client)
    res = client.get("/export.csv")
    assert res.mimetype == "text/csv"
    assert "AST-00001" in res.get_data(as_text=True)


def test_delete_and_404(client):
    add(client)
    assert client.post("/assets/1/delete").status_code == 302
    assert client.get("/assets/1").status_code == 404
