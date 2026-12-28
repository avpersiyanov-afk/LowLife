# -*- coding: utf-8 -*-
import os
import sys

import pytest

_LIB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib")
if _LIB_DIR not in sys.path:
    sys.path.insert(0, _LIB_DIR)


@pytest.fixture
def native_integer():
    """Like System.Int64 under IronPython, convertible to int but rejected by JSON."""
    class NativeInteger(object):
        def __init__(self, value):
            self.value = value

        def __int__(self):
            return self.value

    return NativeInteger
