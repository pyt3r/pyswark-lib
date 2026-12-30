from pyswark.examples import ser_des


def test_ser_des_native_example_runs():
    ser_des.nativePydantic()


def test_ser_des_trick_1_example_runs():
    ser_des.pydanticWithATrick1()


def test_ser_des_trick_2_example_runs():
    ser_des.pydanticWithATrick2()
