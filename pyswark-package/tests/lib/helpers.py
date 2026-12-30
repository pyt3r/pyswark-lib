import sys


def drop_modules(*names: str) -> None:
    for name in names:
        for key in list(sys.modules):
            if key == name or key.startswith(name + "."):
                del sys.modules[key]
