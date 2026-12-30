import logging

import pytest
from pyswark.util.log import get_verbosity, logger, set_verbosity, verbosity


@pytest.fixture
def restore_verbosity():
    previous = get_verbosity()
    yield
    set_verbosity(previous)


def test_set_verbosity_accepts_a_name_or_a_level(restore_verbosity):
    set_verbosity("warning")
    assert get_verbosity() == logging.WARNING
    assert logger.level == logging.WARNING

    set_verbosity(logging.ERROR)

    assert get_verbosity() == logging.ERROR


def test_set_verbosity_rejects_an_unknown_name(restore_verbosity):
    with pytest.raises(ValueError, match="Invalid verbosity level"):
        set_verbosity("loud")


def test_verbosity_context_restores_the_previous_level(restore_verbosity):
    set_verbosity("INFO")

    with verbosity("ERROR"):
        assert get_verbosity() == logging.ERROR

    assert get_verbosity() == logging.INFO


def test_nested_verbosity_restores_the_outer_level(restore_verbosity):
    set_verbosity("DEBUG")

    with verbosity("WARNING"):
        with verbosity("ERROR"):
            assert get_verbosity() == logging.ERROR
        assert get_verbosity() == logging.WARNING

    assert get_verbosity() == logging.DEBUG
