from pyswark.core.models import info


def test_info_keeps_the_given_name():
    obj = info.Info(name="stock_prices")

    assert obj.name == "stock_prices"


def test_info_json_round_trip_restores_the_name():
    original = info.Info(name="market_data")

    restored = info.Info.fromJson(original.toJson())

    assert restored.name == original.name
    assert isinstance(restored, info.Info)


def test_info_from_dict_keeps_the_name():
    obj = info.Info(**{"name": "config_settings"})

    assert obj.name == "config_settings"


def test_info_sqlmodel_round_trip_preserves_the_name():
    original = info.Info(name="db_record")

    sql_model = original.asSQLModel()
    restored = sql_model.asModel()

    assert isinstance(sql_model, info.InfoSQLModel)
    assert sql_model.name == "db_record"
    assert isinstance(restored, info.Info)
    assert restored.name == original.name


def test_info_clone_replaces_the_name():
    original = info.Info(name="db_record")

    cloned = original.clone(name="copy")

    assert cloned.name == "copy"
    assert original.name == "db_record"
