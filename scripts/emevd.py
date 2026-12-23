"""
Leitor de EMEVD (formato 64-bit do Elden Ring / Nightreign) + decodificação via EMEDF do DarkScript3.
Patches são feitos IN-PLACE nos bytes de argumentos (mesmo tamanho), o que preserva o resto do arquivo.
"""
import json, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMEDF = json.load(open(ROOT / "tools" / "ref" / "nr-common.emedf.json", encoding="utf-8-sig"))
INSTR = {}
for c in EMEDF["main_classes"]:
    for ins in c["instrs"]:
        INSTR[(c["index"], ins["index"])] = ins
TYPES = {0: ("B", 1), 1: ("H", 2), 2: ("I", 4), 3: ("b", 1), 4: ("h", 2), 5: ("i", 4), 6: ("f", 4), 8: ("I", 4)}


class Instr:
    __slots__ = ("bank", "id", "args_off", "args_len", "layer", "abs_args")

    def name(self):
        i = INSTR.get((self.bank, self.id))
        return i["name"] if i else f"Unknown {self.bank}[{self.id}]"

    def decode(self, data):
        """Retorna lista de (nome, valor, offset_absoluto, fmt)."""
        ins = INSTR.get((self.bank, self.id))
        raw_off = self.abs_args
        out = []
        if not ins:
            return out
        pos = 0
        for a in ins.get("args", []):
            fmt, size = TYPES.get(a["type"], ("i", 4))
            pos = (pos + size - 1) // size * size
            if pos + size > self.args_len:
                break
            v = struct.unpack_from("<" + fmt, data, raw_off + pos)[0]
            out.append((a["name"], v, raw_off + pos, fmt))
            pos += size
        return out


class Event:
    __slots__ = ("id", "instrs", "params", "rest")


class Emevd:
    def __init__(self, raw):
        self.data = bytearray(raw)
        d = self.data
        if d[:4] != b"EVD\x00":
            raise ValueError("não é EMEVD")
        q = lambda o: struct.unpack_from("<q", d, o)[0]
        self.version = struct.unpack_from("<i", d, 8)[0]
        ev_count, ev_off = q(0x10), q(0x18)
        self.ins_off = q(0x28)
        self.layers_off = q(0x48)
        self.params_off = q(0x58)
        self.args_off = q(0x78)
        self.strings_off = q(0x88)
        self.events = []
        for e in range(ev_count):
            o = ev_off + e * 0x30
            eid, icount, ioff, pcount, poff = struct.unpack_from("<qqqqq", d, o)
            rest = struct.unpack_from("<I", d, o + 0x28)[0]
            ev = Event()
            ev.id, ev.rest, ev.instrs, ev.params = eid, rest, [], []
            for i in range(icount):
                io = self.ins_off + ioff + i * 0x20
                bank, iid, alen, aoff, loff = struct.unpack_from("<iiqqq", d, io)
                ins = Instr()
                ins.bank, ins.id, ins.args_len, ins.args_off, ins.layer = bank, iid, alen, aoff, loff
                ins.abs_args = self.args_off + aoff
                ev.instrs.append(ins)
            for p in range(pcount):
                po = self.params_off + poff + p * 0x20
                ii, tgt, src, cnt = struct.unpack_from("<qqqi", d, po)
                ev.params.append((ii, tgt, src, cnt))
            self.events.append(ev)

    def event(self, eid):
        for e in self.events:
            if e.id == eid:
                return e
        return None

    def set_arg(self, ins, argname, value):
        for name, v, off, fmt in ins.decode(self.data):
            if name == argname:
                struct.pack_into("<" + fmt, self.data, off, value)
                return v
        raise KeyError(argname)

    def dump_event(self, ev):
        lines = [f"Event {ev.id} (rest={ev.rest}) params={ev.params}"]
        for n, ins in enumerate(ev.instrs):
            args = ", ".join(f"{a}={v}" for a, v, _, _ in ins.decode(self.data))
            lines.append(f"  [{n:3}] {ins.bank}[{ins.id:02}] {ins.name()}({args})")
        return "\n".join(lines)
