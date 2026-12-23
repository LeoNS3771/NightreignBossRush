"""
Leitura + REESCRITA completa de EMEVD (64-bit, Elden Ring / Nightreign).
Permite adicionar eventos e instruções novas. A ida-e-volta (ler -> gravar sem mudanças)
é testada byte a byte em todos os arquivos originais (ver selftest()).
"""
import struct
from emevd import INSTR, TYPES

ARGS_ALIGN = 16


class Ev:
    __slots__ = ("id", "rest", "pad", "instrs", "params")

    def __init__(self, eid, rest=0, pad=0):
        self.id, self.rest, self.pad = eid, rest, pad
        self.instrs = []   # [bank, id, args(bytes), layer(int)]
        self.params = []   # bytes de 0x20


class Model:
    def __init__(self, raw):
        d = bytes(raw)
        if d[:4] != b"EVD\x00":
            raise ValueError("não é EMEVD")
        q = lambda o: struct.unpack_from("<q", d, o)[0]
        self.head = d[:0x0C]
        ev_count, ev_off = q(0x10), q(0x18)
        ins_off = q(0x28)
        self.unk_count, unk_off = q(0x30), q(0x38)
        layer_count, layer_off = q(0x40), q(0x48)
        par_count, par_off = q(0x50), q(0x58)
        link_count, link_off = q(0x60), q(0x68)
        args_len, args_off = q(0x70), q(0x78)
        str_len, str_off = q(0x80), q(0x88)
        self.tail_pad = d[0x90:ev_off]
        if self.unk_count:
            raise ValueError("seção desconhecida não vazia")
        self.layers = d[layer_off:args_off]
        self.layer_count = layer_count
        self.link_count = link_count
        self.links = d[link_off:str_off]
        self.strings = d[str_off:str_off + str_len]
        self.after = d[str_off + str_len:]
        self.events = []
        for e in range(ev_count):
            o = ev_off + e * 0x30
            eid, icount, ioff, pcount, poff = struct.unpack_from("<qqqqq", d, o)
            rest, pad = struct.unpack_from("<II", d, o + 0x28)
            ev = Ev(eid, rest, pad)
            for i in range(icount):
                bank, iid, alen, aoff, loff = struct.unpack_from("<iiqqq", d, ins_off + ioff + i * 0x20)
                a = d[args_off + aoff:args_off + aoff + alen]
                ev.instrs.append([bank, iid, a, loff])
            for p in range(pcount):
                ev.params.append(d[par_off + poff + p * 0x20:par_off + poff + (p + 1) * 0x20])
            self.events.append(ev)

    def event(self, eid):
        for e in self.events:
            if e.id == eid:
                return e
        return None

    def build(self):
        n_ev = len(self.events)
        n_ins = sum(len(e.instrs) for e in self.events)
        n_par = sum(len(e.params) for e in self.events)
        ev_off = 0x90 + len(self.tail_pad)
        ins_off = ev_off + n_ev * 0x30
        layer_off = ins_off + n_ins * 0x20
        args_off = layer_off + len(self.layers)
        ev_tab, ins_tab, args, par_tab = bytearray(), bytearray(), bytearray(), bytearray()
        icur = pcur = 0
        for e in self.events:
            ioff = icur * 0x20 if e.instrs else 0
            poff = pcur * 0x20 if e.params else -1
            ev_tab += struct.pack("<qqqqqII", e.id, len(e.instrs), ioff, len(e.params), poff, e.rest, e.pad)
            for bank, iid, a, loff in e.instrs:
                aoff = len(args) if a else -1
                ins_tab += struct.pack("<iiqqq", bank, iid, len(a), aoff, loff)
                args += a
            for p in e.params:
                par_tab += p
            icur += len(e.instrs)
            pcur += len(e.params)
        while len(args) % ARGS_ALIGN:
            args += b"\0"
        par_off = args_off + len(args)
        link_off = par_off + len(par_tab)
        str_off = link_off + len(self.links)
        out = bytearray(self.head)
        out += b"\0" * 4
        out += struct.pack("<qqqq", n_ev, ev_off, n_ins, ins_off)
        out += struct.pack("<qq", 0, layer_off)
        out += struct.pack("<qq", self.layer_count, layer_off)
        out += struct.pack("<qq", n_par, par_off)
        out += struct.pack("<qq", self.link_count, link_off)
        out += struct.pack("<qq", len(args), args_off)
        out += struct.pack("<qq", len(self.strings), str_off)
        out += self.tail_pad
        out += ev_tab + ins_tab + self.layers + args + par_tab + self.links + self.strings + self.after
        struct.pack_into("<I", out, 0x0C, len(out))
        return bytes(out)


def pack_args(bank, iid, values):
    """Codifica argumentos na ordem do EMEDF (alinhamento natural, total múltiplo de 4)."""
    ins = INSTR[(bank, iid)]
    specs = ins.get("args", [])
    if len(values) != len(specs):
        raise ValueError(f"{ins['name']}: esperava {len(specs)} argumentos, recebeu {len(values)}")
    out = bytearray()
    for spec, v in zip(specs, values):
        fmt, size = TYPES.get(spec["type"], ("i", 4))
        while len(out) % size:
            out += b"\0"
        out += struct.pack("<" + fmt, v)
    while len(out) % 4:
        out += b"\0"
    return bytes(out)


def I(bank, iid, *values):
    """Cria uma instrução [bank, id, args, layer=-1]."""
    return [bank, iid, pack_args(bank, iid, list(values)), -1]


def selftest(event_dir):
    import dcx
    from pathlib import Path
    ok = bad = 0
    for f in sorted(Path(event_dir).glob("*.emevd.dcx")):
        d = f.read_bytes()
        if d[0x28:0x2C] != b"KRAK":
            continue
        raw = dcx.decompress(d)
        if Model(raw).build() == raw:
            ok += 1
        else:
            bad += 1
            print("DIFERENTE:", f.name)
    return ok, bad
