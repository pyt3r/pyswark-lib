import importlib.metadata

__version__ = importlib.metadata.version("pyswark")


def dumpPackageData():
    """
    Dumps the PackageData yaml to a dictionary form

    Returns
    -------
    packageData object : dict
        object with the following structure:
          package_data:
              [path]: [filename1, filename2, ...]
          unpackage_data:
              [path]: [filename1, filename2, ...]
    """
    import pyswark.infra.init as init
    return init.dumpPackageData(__file__)
