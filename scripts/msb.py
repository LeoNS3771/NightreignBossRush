"""
Leitor SOMENTE-LEITURA das regiões (POINT_PARAM_ST) dos MSB do mapa aberto (m60) do Nightreign.
Usado para escolher pontos de passagem do teleporte em saltos.
"""
import re, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dcx

ROOT = Path(__file__).resolve().parent.parent
MSB_DIR = ROOT / "work" / "gamefiles" / "map" / "mapstudio"
NAME_RE = re.compile(r"m60_(\d\d)_(\d\d)_(\d\d)\.msb\.dcx$")


def _wstr(raw, o):
    e = o
    while raw[e:e + 2] != b"\0\0":
        e += 2
    if (e - o) % 2:
        e += 1
    return raw[o:e].decode("utf-16-le", errors="replace")


def _lists(raw):
    pos, out = 0x10, {}
    while True:
        cnt = struct.unpack_from("<i", raw, pos + 4)[0]
        name = _wstr(raw, struct.unpack_from("<q", raw, pos + 8)[0])
        offs = struct.unpack_from(f"<{cnt}q", raw, pos + 16)
        out[name] = list(offs[:-1])
        pos = offs[-1]
        if pos == 0:
            return out


def regions(raw):
    """{entity_id: (x, y, z, nome)} das regiões com ID de entidade."""
    out = {}
    for o in _lists(raw).get("POINT_PARAM_ST", []):
        eoff = struct.unpack_from("<q", raw, o + 0x50)[0]
        if eoff <= 0:
            continue
        eid = struct.unpack_from("<i", raw, o + eoff + 4)[0]
        if eid > 1000000:
            x, y, z = struct.unpack_from("<fff", raw, o + 0x14)
            out[eid] = (x, y, z, _wstr(raw, o + struct.unpack_from("<q", raw, o)[0]))
    return out


def lod0_tiles():
    """{(bloco, região): {índice: {eid: (x,y,z,nome)}}} dos quadrados de detalhe máximo (_X0)."""
    tiles = {}
    for f in sorted(MSB_DIR.glob("m60_*.msb.dcx")):
        m = NAME_RE.search(f.name)
        if not m:
            continue
        bx, bz, idx = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if idx % 10 != 0:
            continue
        tiles.setdefault((bx, bz), {})[idx] = regions(dcx.decompress(f.read_bytes()))
    return tiles
