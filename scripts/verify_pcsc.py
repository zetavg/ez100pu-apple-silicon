#!/usr/bin/env python3
"""Enumerate the EZUSB reader only; do not read cards, PINs or certificates."""
import ctypes
import sys

DWORD = ctypes.c_uint32
LONG = ctypes.c_int32
CONTEXT = ctypes.c_int32  # Apple's PCSC framework uses a 32-bit SCARDCONTEXT.
MAX_READER_BYTES = 64 * 1024


def enumerate_ezusb(pcsc):
    establish = pcsc.SCardEstablishContext
    establish.argtypes = [DWORD, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(CONTEXT)]
    establish.restype = LONG
    readers = pcsc.SCardListReaders
    readers.argtypes = [CONTEXT, ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(DWORD)]
    readers.restype = LONG
    release = pcsc.SCardReleaseContext
    release.argtypes = [CONTEXT]
    release.restype = LONG
    context = CONTEXT()
    if establish(0, None, None, ctypes.byref(context)) != 0:
        raise ValueError('Cannot establish a PCSC context')
    try:
        length = DWORD()
        if readers(context, None, None, ctypes.byref(length)) != 0:
            raise ValueError('Cannot query the reader list size')
        if not 2 <= length.value <= MAX_READER_BYTES:
            raise ValueError('No reader list within the supported size limit')
        capacity = length.value
        buffer = ctypes.create_string_buffer(capacity)
        if readers(context, None, buffer, ctypes.byref(length)) != 0:
            raise ValueError('Reader enumeration failed; reconnect the reader and retry')
        if not 2 <= length.value <= capacity:
            raise ValueError('Reader list changed size; retry')
        raw = buffer.raw[:length.value]
        if not raw.endswith(b'\0\0'):
            raise ValueError('Invalid reader list')
        names = [entry.decode('utf-8', errors='replace') for entry in raw.split(b'\0') if entry]
        if not any(name.startswith('CASTLES EZUSB Smart Card Reader') for name in names):
            raise ValueError('EZUSB reader was not enumerated')
    finally:
        release(context)


def main():
    if sys.platform != 'darwin':
        raise ValueError('macOS only')
    pcsc = ctypes.CDLL('/System/Library/Frameworks/PCSC.framework/PCSC')
    enumerate_ezusb(pcsc)
    print('EZUSB reader enumerated successfully. No card data was read.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as error:
        print('Error: ' + str(error), file=sys.stderr)
        sys.exit(1)
