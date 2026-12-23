"""
Leitor SOMENTE-LEITURA de textos do jogo: BND4 (msgbnd) contendo FMG (formato Elden Ring/Nightreign, 64-bit).
Usado para gerar o catálogo de nomes de itens/efeitos em português.
"""
import struct


def read_bnd4(raw):
    """Retorna {nome_arquivo: bytes} de um BND4 não comprimido."""
    if raw[:4] != b"BND4":
        raise ValueError("não é BND4")
    count = struct.unpack_from("<i", raw, 0x0C)[0]
    hdr_size = struct.unpack_from("<q", raw, 0x20)[0]
    unicode = raw[0x30]
    files = {}
    for i in range(count):
        o = 0x40 + i * hdr_size
        size = struct.unpack_from("<q", raw, o + 8)[0]
        if hdr_size >= 0x24:
            data_off, fid, name_off = struct.unpack_from("<iii", raw, o + 0x18)
        else:
            data_off, fid, name_off = struct.unpack_from("<iii", raw, o + 0x10)
        if unicode:
            e = name_off
            while raw[e:e + 2] != b"\0\0":
                e += 2
            name = raw[name_off:e].decode("utf-16-le")
        else:
            name = raw[name_off:raw.index(b"\0", name_off)].decode("shift_jis", "replace")
        files[name.replace("\\", "/").split("/")[-1]] = raw[data_off:data_off + size]
    return files


def read_fmg(raw):
    """Retorna {id: texto} de um FMG versão 2 (64-bit)."""
    if raw[2] != 2:
        raise ValueError(f"FMG versão {raw[2]} não suportada")
    groups, strings = struct.unpack_from("<ii", raw, 0x0C)
    str_off = struct.unpack_from("<q", raw, 0x18)[0]
    out = {}
    for g in range(groups):
        idx, first, last = struct.unpack_from("<iii", raw, 0x28 + g * 16)
        for k, tid in enumerate(range(first, last + 1)):
            so = struct.unpack_from("<q", raw, str_off + (idx + k) * 8)[0]
            if so <= 0:
                continue
            e = so
            while raw[e:e + 2] != b"\0\0":
                e += 2
            out[tid] = raw[so:e].decode("utf-16-le")
    return out
