"""
Remapeia os horários do "relógio da área" (Play Area Time) nos scripts de evento para
acompanhar os círculos comprimidos do mod. Sem isso o boss só aparece às 23:59 no relógio.

Escala por partes (em segundos de jogo):
  00:00..07:00 -> igual
  07:00 -> 07:00, 12:30 -> circulo1_inicio, 16:09 -> circulo1_fim,
  20:24 -> circulo2_inicio, 24:00 -> circulo2_fim
Finais de janela que vão até o fim do dia (>= 23:59:59, ou 00:00:00 como fim) não mudam,
para que o gatilho continue valendo mesmo se o relógio seguir andando depois do círculo.
"""
import struct
from pathlib import Path
import dcx, emevd

H = 3600
PLAY_AREA_RANGE = {(1, 7)}
PLAY_AREA_POINT_HM = {(1, 6)}
PLAY_AREA_POINT_HMS = {(3, 48), (1003, 227), (1003, 228), (1003, 229)}


def hms(s):
    s = int(s)
    return f"{s // H:02}:{s % H // 60:02}:{s % 60:02}"


class TimeMap:
    def __init__(self, vanilla, modded):
        """vanilla/modded: listas de 4 horários em segundos (c1s, c1e, c2s, c2e). c2e vanilla = 24h."""
        self.anchors = [(7 * H, 7 * H)] + list(zip(vanilla, modded))
        for (a0, b0), (a1, b1) in zip(self.anchors, self.anchors[1:]):
            if not (a1 > a0 and b1 >= b0):
                raise ValueError("âncoras de horário fora de ordem")

    def f(self, t):
        if t <= self.anchors[0][0]:
            return t
        for (a0, b0), (a1, b1) in zip(self.anchors, self.anchors[1:]):
            if t <= a1:
                return b0 + (t - a0) * (b1 - b0) / (a1 - a0)
        return self.anchors[-1][1]

    def start(self, t):
        return int(round(self.f(t)))

    def end(self, t):
        if t >= 24 * H - 1 or t == 0:
            return t
        if t % 60 == 59:
            return int(round(self.f(t + 1))) - 1
        return int(round(self.f(t)))


def _get(ins, data, names):
    d = {n: (v, off, fmt) for n, v, off, fmt in ins.decode(data)}
    return [d[n] for n in names]


def _put(data, slot, value):
    v, off, fmt = slot
    struct.pack_into("<" + fmt, data, off, value)


def patch_emevd(raw, tmap, log):
    e = emevd.Emevd(raw)
    d = e.data
    n = 0
    for ev in e.events:
        for idx, ins in enumerate(ev.instrs):
            key = (ins.bank, ins.id)
            # argumentos substituídos por parâmetros do evento não são constantes: não mexer
            param_ranges = [(p[1], p[1] + p[3]) for p in ev.params if p[0] == idx]

            def time_is_param(names):
                offs = {n: off - ins.abs_args for n, v, off, fmt in ins.decode(d)}
                return any(a <= offs[n] < b for n in names for a, b in param_ranges)
            if key in PLAY_AREA_RANGE:
                sh, sm, ss, eh, em, es = _get(ins, d, ["Starting Hours", "Starting Minutes", "Starting Seconds",
                                                       "Ending Hours", "Ending Minutes", "Ending Seconds"])
                if time_is_param(["Starting Hours", "Starting Minutes", "Starting Seconds",
                                  "Ending Hours", "Ending Minutes", "Ending Seconds"]):
                    log(f"  AVISO evento {ev.id}[{idx}] horário vem de parâmetro; ignorado")
                    continue
                s0 = sh[0] * H + sm[0] * 60 + ss[0]
                e0 = eh[0] * H + em[0] * 60 + es[0]
                s1, e1 = tmap.start(s0), tmap.end(e0)
                if (s1, e1) != (s0, e0):
                    for slot, val in zip((sh, sm, ss), (s1 // H, s1 % H // 60, s1 % 60)):
                        _put(d, slot, val)
                    for slot, val in zip((eh, em, es), (e1 // H, e1 % H // 60, e1 % 60)):
                        _put(d, slot, val)
                    log(f"  evento {ev.id}[{idx}] faixa {hms(s0)}-{hms(e0)} -> {hms(s1)}-{hms(e1)}")
                    n += 1
            elif key in PLAY_AREA_POINT_HM or key in PLAY_AREA_POINT_HMS:
                tnames = ["Hours", "Minutes"] + ([] if key in PLAY_AREA_POINT_HM else ["Seconds"])
                if time_is_param(tnames):
                    log(f"  AVISO evento {ev.id}[{idx}] horário vem de parâmetro; ignorado")
                    continue
                if key in PLAY_AREA_POINT_HM:
                    h, m = _get(ins, d, ["Hours", "Minutes"])
                    t0 = h[0] * H + m[0] * 60
                    t1 = tmap.start(t0) // 60 * 60
                    slots = [(h, t1 // H), (m, t1 % H // 60)]
                else:
                    h, m, s = _get(ins, d, ["Hours", "Minutes", "Seconds"])
                    t0 = h[0] * H + m[0] * 60 + s[0]
                    t1 = tmap.start(t0)
                    slots = [(h, t1 // H), (m, t1 % H // 60), (s, t1 % 60)]
                if t1 != t0:
                    for slot, val in slots:
                        _put(d, slot, val)
                    log(f"  evento {ev.id}[{idx}] {ins.name()} {hms(t0)} -> {hms(t1)}")
                    n += 1
    return bytes(d), n


def patch_all(src_dir, out_dir, tmap, log):
    src_dir, out_dir = Path(src_dir), Path(out_dir)
    written = []
    for f in sorted(src_dir.glob("*.emevd.dcx")):
        data = f.read_bytes()
        if data[0x28:0x2C] != b"KRAK":
            continue
        raw = dcx.decompress(data)
        new, n = patch_emevd(raw, tmap, lambda *a: None)
        if n == 0:
            continue
        log(f"{f.name}: {n} horários remapeados")
        patch_emevd(raw, tmap, log)  # só para o log detalhado
        # conferência: o patch só muda bytes de argumentos de instruções de horário
        diff = sum(1 for a, b in zip(raw, new) if a != b)
        if len(new) != len(raw):
            raise RuntimeError(f"{f.name}: tamanho mudou")
        emevd.Emevd(new)  # ainda é um EMEVD válido
        out = out_dir / f.name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(dcx.compress(new, data))
        written.append((f.name, n, diff))
    return written
