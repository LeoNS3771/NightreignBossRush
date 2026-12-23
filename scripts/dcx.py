"""DCX_KRAK (Oodle Kraken) usando o oo2core_9_win64.dll do próprio jogo."""
import ctypes, struct
from pathlib import Path

DLL = Path(__file__).resolve().parent.parent / "tools" / "oo2core_9_win64.dll"
_oo = None


def _lib():
    global _oo
    if _oo is None:
        _oo = ctypes.WinDLL(str(DLL))
        _oo.OodleLZ_Decompress.restype = ctypes.c_ssize_t
        _oo.OodleLZ_Decompress.argtypes = [ctypes.c_void_p, ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_ssize_t,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_ssize_t,
                                           ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ssize_t, ctypes.c_int]
        _oo.OodleLZ_Compress.restype = ctypes.c_ssize_t
        _oo.OodleLZ_Compress.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_int,
                                         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ssize_t]
    return _oo


def decompress(data):
    if data[:4] != b"DCX\x00" or data[0x28:0x2C] != b"KRAK":
        raise ValueError("não é DCX_KRAK")
    usize, csize = struct.unpack(">II", data[0x1C:0x24])
    body = data[0x4C:0x4C + csize]
    out = ctypes.create_string_buffer(usize)
    n = _lib().OodleLZ_Decompress(body, len(body), out, usize, 1, 0, 0, None, 0, None, None, None, 0, 3)
    if n != usize:
        raise RuntimeError(f"Oodle decompress falhou ({n} != {usize})")
    return out.raw


def compress(raw, template_header):
    """Comprime com Kraken (compressor 8), nível do cabeçalho original, e monta o DCX."""
    level = template_header[0x30]
    buf = ctypes.create_string_buffer(len(raw) + 65536 + len(raw) // 2)
    n = _lib().OodleLZ_Compress(8, raw, len(raw), buf, level, None, None, None, None, 0)
    if n <= 0:
        raise RuntimeError("Oodle compress falhou")
    hdr = bytearray(template_header[:0x4C])
    struct.pack_into(">II", hdr, 0x1C, len(raw), n)
    out = bytes(hdr) + buf.raw[:n]
    if decompress(out) != raw:
        raise RuntimeError("autoteste DCX falhou")
    return out
