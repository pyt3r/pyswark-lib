import pytest
from pyswark.sekrets.models import enum as enum_models
from pyswark.sekrets.models import gdrive2 as gdrive2_model
from pyswark.sekrets.models import generic as generic_model


@pytest.mark.parametrize(
    "member, uri, klass",
    [
        (
            enum_models.Models.GENERIC,
            "python://pyswark.sekrets.models.generic.Sekret",
            generic_model.Sekret,
        ),
        (
            enum_models.Models.GDRIVE2,
            "python://pyswark.sekrets.models.gdrive2.Sekret",
            gdrive2_model.Sekret,
        ),
    ],
    ids=["generic", "gdrive2"],
)
def test_models_enum_points_at_sekret_classes(member, uri, klass):
    loaded = member.klass

    assert member.value == uri
    assert (loaded.__module__, loaded.__name__) == (klass.__module__, klass.__name__)
