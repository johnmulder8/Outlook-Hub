import unittest
from updates import newer,version_tuple
class UpdateTests(unittest.TestCase):
    def test_order(self):
        self.assertTrue(newer('1.0.10','1.0.2'))
        self.assertFalse(newer('1.0','1.0.0'))
        self.assertFalse(newer('1.0.0','1.0.1'))
    def test_invalid(self):
        for value in ('latest','1.2.3-beta',None):
            with self.assertRaises(ValueError):version_tuple(value)
