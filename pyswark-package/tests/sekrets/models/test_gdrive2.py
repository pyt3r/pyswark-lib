import json

import pytest
from pyswark.sekrets.models import gdrive2 as gdrive2_model


@pytest.fixture
def client_json():
    return {
        "type": "service_account",
        "project_id": "my-project",
        "private_key_id": "key-id",
        "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
        "client_email": "service-account@my-project.iam.gserviceaccount.com",
        "client_id": "1234567890",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
        "client_x509_cert_url": "https://www.googleapis.com/robot/v1/metadata/x509/service-account",
        "universe_domain": "googleapis.com",
    }


def test_clientjson_from_any_with_dict(client_json):
    parsed = gdrive2_model.ClientJson.fromAny(client_json)

    assert isinstance(parsed, gdrive2_model.ClientJson)
    assert parsed.project_id == client_json["project_id"]


def test_clientjson_from_any_with_json_string(client_json):
    parsed = gdrive2_model.ClientJson.fromAny(json.dumps(client_json))

    assert parsed.model_dump() == client_json


def test_clientjson_from_any_with_instance_returns_same_object(client_json):
    original = gdrive2_model.ClientJson(**client_json)

    assert gdrive2_model.ClientJson.fromAny(original) is original


def test_clientjson_from_any_invalid_type_raises():
    with pytest.raises(TypeError, match="client_json must be"):
        gdrive2_model.ClientJson.fromAny(123)


def test_clientjson_extract_returns_json_string(client_json):
    parsed = gdrive2_model.ClientJson(**client_json)

    extracted = parsed.extract()

    assert json.loads(extracted) == parsed.model_dump()


@pytest.mark.parametrize("as_json", [False, True], ids=["dict", "json-string"])
def test_sekret_accepts_client_json(client_json, as_json):
    payload = json.dumps(client_json) if as_json else client_json

    sekret = gdrive2_model.Sekret(
        path="some/folder",
        use_service_account=True,
        client_json=payload,
    )

    assert isinstance(sekret.client_json, gdrive2_model.ClientJson)
    assert sekret.client_json.project_id == client_json["project_id"]


def test_sekret_extract_serializes_client_json_as_json_string(client_json):
    sekret = gdrive2_model.Sekret(
        path="some/folder",
        use_service_account=True,
        client_json=client_json,
    )

    extracted = sekret.extract()

    assert extracted["path"] == "some/folder"
    assert extracted["use_service_account"] is True
    assert json.loads(extracted["client_json"]) == sekret.client_json.model_dump()
