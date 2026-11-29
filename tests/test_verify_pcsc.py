import ctypes
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('verify_pcsc', Path(__file__).resolve().parents[1] / 'scripts/verify_pcsc.py')
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


class Function:
    def __init__(self, call):
        self.call = call

    def __call__(self, *args):
        return self.call(*args)


class PCSC:
    def __init__(self, names=b'CASTLES EZUSB Smart Card Reader 00 00\0\0', fail_read=False):
        self.released = False
        self.names = names
        self.fail_read = fail_read
        self.SCardEstablishContext = Function(self.establish)
        self.SCardListReaders = Function(self.readers)
        self.SCardReleaseContext = Function(self.release)

    def establish(self, scope, a, b, out):
        ctypes.cast(out, ctypes.POINTER(pc.CONTEXT))[0] = 42
        return 0

    def readers(self, ctx, group, out, length):
        size = ctypes.cast(length, ctypes.POINTER(pc.DWORD))
        if out is None:
            size[0] = len(self.names)
        else:
            if self.fail_read:
                return -1
            ctypes.memmove(out, self.names, len(self.names))
            size[0] = len(self.names)
        return 0

    def release(self, ctx):
        self.released = True
        return 0


class EnumerationTests(unittest.TestCase):
    def test_enumerates_expected_reader_and_releases(self):
        lib = PCSC()
        pc.enumerate_ezusb(lib)
        self.assertTrue(lib.released)
        self.assertEqual(lib.SCardListReaders.restype, ctypes.c_int32)
        self.assertEqual(ctypes.sizeof(pc.CONTEXT), 4)

    def test_second_call_failure_releases_context(self):
        lib = PCSC(fail_read=True)
        with self.assertRaises(ValueError):
            pc.enumerate_ezusb(lib)
        self.assertTrue(lib.released)

    def test_other_readers_do_not_report_success(self):
        lib = PCSC(names=b'Other Reader\0\0')
        with self.assertRaises(ValueError):
            pc.enumerate_ezusb(lib)
        self.assertTrue(lib.released)

    def test_truncated_list_rejected(self):
        lib = PCSC(names=b'CASTLES EZUSB Smart Card Reader\0x')
        with self.assertRaises(ValueError):
            pc.enumerate_ezusb(lib)
        self.assertTrue(lib.released)
