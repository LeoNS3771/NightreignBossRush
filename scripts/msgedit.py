"""
Escrita de textos do jogo: FMG versão 2 (Elden Ring/Nightreign, 64-bit) e reempacotamento de BND4
(msgbnd). A ida-e-volta sem mudanças é testada byte a byte (selftest) antes de qualquer uso.
"""
import struct

ALIGN = 16


# ---------- FMG ----------

def read_fmg_full(raw):
    """{id: texto ou None} de um FMG v2, mantendo os ids sem texto (ponteiro 0)."""
    if raw[2] != 2:
        raise ValueError(f"FMG versão {raw[2]} não suportada")
    groups = struct.unpack_from("<i", raw, 0x0C)[0]
    str_off = struct.unpack_from("<q", raw, 0x18)[0]
    out = {}
    for g in range(groups):
        idx, first, last = struct.unpack_from("<iii", raw, 0x28 + g * 16)
        for k, tid in enumerate(range(first, last + 1)):
            so = struct.unpack_from("<q", raw, str_off + (idx + k) * 8)[0]
            if so <= 0:
                out[tid] = None
                continue
            e = so
            while raw[e:e + 2] != b"\0\0":
                e += 2
            out[tid] = raw[so:e].decode("utf-16-le")
    return out


def write_fmg(entries, template):
    """Monta um FMG v2 com {id: texto ou None}, ids consecutivos agrupados como no original."""
    ids = sorted(entries)
    groups = []                      # (índice do 1º texto, primeiro id, último id)
    for tid in ids:
        if groups and tid == groups[-1][2] + 1:
            groups[-1][2] = tid
        else:
            groups.append([0, tid, tid])
    n = 0
    for g in groups:
        g[0] = n
        n += g[2] - g[1] + 1
    str_tab = 0x28 + len(groups) * 16
    data_off = str_tab + n * 8
    ptrs, blob = [], bytearray()
    for tid in ids:
        t = entries[tid]
        if t is None:
            ptrs.append(0)
        else:
            ptrs.append(data_off + len(blob))
            blob += t.encode("utf-16-le") + b"\0\0"
    out = bytearray(template[:0x28])
    struct.pack_into("<ii", out, 0x0C, len(groups), n)
    struct.pack_into("<q", out, 0x18, str_tab)
    for idx, first, last in groups:
        out += struct.pack("<iiii", idx, first, last, 0)
    for p in ptrs:
        out += struct.pack("<q", p)
    out += blob
    while len(out) % 4:
        out += b"\0"
    struct.pack_into("<I", out, 0x04, len(out))
    return bytes(out)


# ---------- BND4 ----------

def bnd4_entries(raw):
    """[(nome, offset da entrada)] na ordem do arquivo."""
    if raw[:4] != b"BND4":
        raise ValueError("não é BND4")
    count = struct.unpack_from("<i", raw, 0x0C)[0]
    hs = struct.unpack_from("<q", raw, 0x20)[0]
    if hs != 0x24 or not raw[0x30]:
        raise ValueError("formato de BND4 não suportado")
    out = []
    for i in range(count):
        o = 0x40 + i * hs
        name_off = struct.unpack_from("<i", raw, o + 0x20)[0]
        e = name_off
        while raw[e:e + 2] != b"\0\0":
            e += 2
        out.append((raw[name_off:e].decode("utf-16-le").replace("\\", "/").split("/")[-1], o))
    return out


def repack_bnd4(raw, replace):
    """Reempacota o BND4 trocando arquivos ({nome: bytes}); cabeçalhos, nomes e ordem ficam iguais."""
    ents = bnd4_entries(raw)
    first = min(struct.unpack_from("<i", raw, o + 0x18)[0] for _, o in ents)
    out = bytearray(raw[:first])
    missing = set(replace) - {n for n, _ in ents}
    if missing:
        raise KeyError(f"arquivos não existem no BND4: {sorted(missing)}")
    order = sorted(ents, key=lambda e: struct.unpack_from("<i", raw, e[1] + 0x18)[0])
    for k, (name, o) in enumerate(order):
        size = struct.unpack_from("<q", raw, o + 8)[0]
        off = struct.unpack_from("<i", raw, o + 0x18)[0]
        data = replace.get(name, raw[off:off + size])
        if k:
            while len(out) % ALIGN:
                out += b"\0"
        struct.pack_into("<qqi", out, o + 8, len(data), len(data), len(out))
        out += data
    return bytes(out)


def bnd4_files(raw):
    files = {}
    for name, o in bnd4_entries(raw):
        size = struct.unpack_from("<q", raw, o + 8)[0]
        off = struct.unpack_from("<i", raw, o + 0x18)[0]
        files[name] = raw[off:off + size]
    return files


def selftest(msgbnd_raw):
    """Ida-e-volta sem mudanças: BND4 e todos os FMG idênticos byte a byte."""
    if repack_bnd4(msgbnd_raw, {}) != msgbnd_raw:
        raise RuntimeError("selftest: BND4 reempacotado difere do original")
    bad = []
    for name, data in bnd4_files(msgbnd_raw).items():
        if name.endswith(".fmg") and write_fmg(read_fmg_full(data), data) != data:
            bad.append(name)
    if bad:
        raise RuntimeError(f"selftest: FMG regravados diferem: {bad[:5]}")
    return True
