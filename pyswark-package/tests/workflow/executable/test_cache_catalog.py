import pytest
from pyswark.workflow.executable.cache_catalog import (
    CacheCatalogInterface,
    cache_entry_model_label,
    cache_entry_name,
    digest_prefix,
    names_matching_group,
    resolve_model_uri,
    signature_matches_model,
    signature_model_uri,
    signature_model_version,
)

from workflow.executable.helpers import AddModel, CacheableAddModel


def test_digest_prefix_is_stable_and_truncated():
    digest = digest_prefix("abc")

    assert digest == digest_prefix("abc")
    assert len(digest) == 16
    assert digest != digest_prefix("abd")


def test_names_matching_group_filters_prefix():
    names = ["etl", "etl-1", "other", "etl2"]

    assert names_matching_group(names, None) == names
    assert names_matching_group(names, "etl") == ["etl", "etl-1"]


def test_cache_entry_name_empty_signature():
    assert cache_entry_name(()) == "-0-"
    assert signature_model_uri((("pkg.mod.AddModel", 1), "hash")) is None


def test_cache_entry_name_uses_zero_for_missing_version():
    signature = ("AddModel", None, "abcdefghijklmnopxxxx")

    assert cache_entry_name(signature) == "AddModel-0-abcdefghijklmnop"


def test_cache_entry_name_reads_nested_signature_head():
    signature = (("pkg.mod.AddModel", 2), "abcdefghijklmnopxxxx")

    assert cache_entry_name(signature) == "AddModel-2-abcdefghijklmnop"


def test_cache_entry_model_label_parses_hub_name():
    assert cache_entry_model_label("AddModel-0-abcdefghijklmnop") == "AddModel"
    assert cache_entry_model_label("AddModel") is None


def test_signature_model_uri_and_version():
    signature = ("pkg.mod.AddModel", 3, "hash")

    assert signature_model_uri(signature) == "pkg.mod.AddModel"
    assert signature_model_version(signature) == 3
    assert signature_model_uri(()) is None
    assert signature_model_version(("AddModel",)) is None


def test_signature_matches_model_by_uri_or_class_label():
    signature = (AddModel.getUri(), None, "hash")

    assert signature_matches_model(signature, AddModel)
    assert signature_matches_model(signature, "AddModel")
    assert not signature_matches_model(signature, CacheableAddModel)
    assert not signature_matches_model((), AddModel)


def test_resolve_model_uri_accepts_class_or_string():
    assert resolve_model_uri(AddModel) == AddModel.getUri()
    assert resolve_model_uri("pkg.mod.AddModel") == "pkg.mod.AddModel"


def test_resolve_model_uri_rejects_other_types():
    with pytest.raises(TypeError, match="StepModel subclass"):
        resolve_model_uri(123)


def test_cache_catalog_interface_methods_are_abstract():
    catalog = CacheCatalogInterface()

    with pytest.raises(NotImplementedError):
        catalog.__contains__("sig")
    with pytest.raises(NotImplementedError):
        catalog.extract("sig", None)
    with pytest.raises(NotImplementedError):
        catalog.postWithThreadPoolExecutor({}, None)
    with pytest.raises(NotImplementedError):
        catalog.purgeIndividual("name")
    with pytest.raises(NotImplementedError):
        catalog.purgeGroup()
    with pytest.raises(NotImplementedError):
        catalog.purgeForModel(AddModel)
    with pytest.raises(NotImplementedError):
        catalog.purgeSignature("sig")
