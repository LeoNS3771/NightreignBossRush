"""
Simulador dos eventos do Boss Rush (v2.0): interpreta o subconjunto de instruções EMEVD que os eventos
novos usam, sobre um conjunto de flags, e confere o resultado em todos os estados de 0 a 99.
Uso: python sim_bossrush.py   (sai com erro se algo não conferir)
"""
import struct, sys, random
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import emevd, bossrush as br
ROOT_WORK = Path(__file__).resolve().parent.parent / "work"


def args_of(ins):
    bank, iid, a, _ = ins
    spec = emevd.INSTR[(bank, iid)]["args"]
    out, o = [], 0
    for s in spec:
        fmt, size = emevd.TYPES.get(s["type"], ("i", 4))
        while o % size:
            o += 1
        out.append(struct.unpack_from("<" + fmt, a, o)[0])
        o += size
    return out


class Blocked(Exception):
    pass


class World:
    def __init__(self, play_mode=2, area=12, target=0, mp=4):
        self.flags = set()
        self.play_mode, self.area, self.target, self.mp = play_mode, area, target, mp
        self.msgs, self.warps, self.other = [], [], []

    # valores em termômetro / event value
    def thermo(self, counter):
        base, cap = counter
        n = 0
        while n < cap and base + n + 1 in self.flags:
            n += 1
        assert all(f not in self.flags for f in range(base + n + 1, base + cap + 1)), "termômetro quebrado"
        return n

    def set_thermo(self, counter, n):
        base, cap = counter
        for k in range(1, cap + 1):
            (self.flags.add if k <= n else self.flags.discard)(base + k)

    def value(self, base, bits):
        return sum(1 << i for i in range(bits) if base + i in self.flags)

    def set_value(self, base, bits, v):
        for i in range(bits):
            (self.flags.add if (v >> i) & 1 else self.flags.discard)(base + i)


def cond(w, ins):
    b, i = ins[0], ins[1]
    a = args_of(ins)
    if (b, i) == (3, 0):
        return a[0], ((a[3] in w.flags) == bool(a[1]))
    if (b, i) == (3, 40):
        return a[0], w.play_mode == a[1]
    if (b, i) == (3, 8):
        return a[0], (w.area == a[2]) == bool(a[1])
    raise NotImplementedError(ins[:2])


def run(w, instrs, max_steps=200000):
    groups = {}
    labels = {}
    for k, ins in enumerate(instrs):
        if ins[0] == 1014:
            labels[ins[1]] = k
    pc = steps = 0
    while pc < len(instrs):
        steps += 1
        if steps > max_steps:
            raise RuntimeError("laço infinito")
        ins = instrs[pc]
        b, i = ins[0], ins[1]
        a = args_of(ins) if b != 1014 else []
        nxt = pc + 1
        if b in (3, 4) or (b, i) == (0, 0):
            if (b, i) == (0, 0):
                g, want, src = a
                val = all(groups.get(src, [True])) == bool(want)
            else:
                g, val = cond(w, ins)
            if g == 0:
                if not val:
                    raise Blocked(pc)
            else:
                groups.setdefault(g, []).append(val)
        elif (b, i) == (1000, 1):
            if all(groups.get(a[2], [True])) == bool(a[1]):
                nxt = pc + 1 + a[0]
        elif (b, i) == (1000, 2):
            if all(groups.get(a[2], [True])) == bool(a[1]):
                return "end"
        elif (b, i) == (1000, 101):
            if all(groups.get(a[2], [True])) == bool(a[1]):
                nxt = labels[a[0]]
        elif (b, i) == (1000, 3):
            nxt = pc + 1 + a[0]
        elif (b, i) == (1000, 4):
            return "end"
        elif (b, i) == (1000, 103):
            nxt = labels[a[0]]
        elif (b, i) == (1003, 1):
            if (a[3] in w.flags) == bool(a[1]):
                nxt = pc + 1 + a[0]
        elif (b, i) == (1003, 2):
            if (a[3] in w.flags) == bool(a[1]):
                return "end"
        elif (b, i) == (1003, 7):
            if (w.area == a[2]) == bool(a[1]):
                nxt = pc + 1 + a[0]
        elif (b, i) == (1003, 105):
            if w.mp == a[1]:
                nxt = labels[a[0]]
        elif (b, i) == (1003, 252):
            if w.target == a[1]:
                nxt = labels[a[0]]
        elif (b, i) in ((2003, 66), (2003, 69)):
            (w.flags.add if a[2] else w.flags.discard)(a[1])
        elif (b, i) == (2003, 22):
            for f in range(a[0], a[1] + 1):
                (w.flags.add if a[2] else w.flags.discard)(f)
        elif (b, i) == (2003, 127):
            v = w.value(a[0], a[1])
            w.set_value(a[0], a[1], min(v + 1, a[2]))
        elif (b, i) == (2007, 4):
            w.msgs.append(a[0])
        elif (b, i) in ((2003, 14), (2003, 93)):
            w.warps.append((b, i, a[0], a[4]))
        elif b == 1014 or (b, i) == (1001, 0):
            pass
        else:
            w.other.append((b, i))
        pc = nxt
    return "fim"


def check(c, txt):
    if not c:
        raise AssertionError(txt)


def output_events(mod_dir):
    """Eventos do Boss Rush lidos do common.emevd GERADO (o que vai para o jogo), mais conferências do arquivo."""
    import dcx, emevd_write, msgedit
    mod_dir = Path(mod_dir)
    raw = dcx.decompress((mod_dir / "event" / "common.emevd.dcx").read_bytes())
    emevd.Emevd(raw)                                     # o leitor somente-leitura aceita o arquivo
    model = emevd_write.Model(raw)
    ids = [br.EV_ARRIVE, br.EV_WIN, br.EV_LOSS, br.EV_CHAIN, br.EV_POST_CHAIN, br.EV_WIPE]
    ev = {e: model.event(e).instrs for e in ids if model.event(e) is not None}
    inits = [args_of(i)[1] for i in model.event(0).instrs if (i[0], i[1]) == (2000, 0)]
    check(all(e in inits for e in ev), "evento sem INIT no evento 0")
    for eid, site in br.DEFEAT_SITES.items():
        got = [list(x) for x in model.event(eid).instrs[site + 1:site + 1 + len(br.defeat_patch())]]
        check(got == [list(x) for x in br.defeat_patch()], f"trecho do {eid} não confere")
    # saltos e rótulos dentro dos limites
    for eid, instrs in ev.items():
        labels = {i[1] for i in instrs if i[0] == 1014}
        for k, ins in enumerate(instrs):
            b, i = ins[0], ins[1]
            if (b, i) in ((1003, 1), (1000, 1), (1000, 3), (1003, 7)):
                check(k + 1 + args_of(ins)[0] <= len(instrs), f"{eid}: SKIP para fora na linha {k}")
            if (b, i) in ((1000, 103), (1000, 101), (1003, 105), (1003, 252), (1003, 101)):
                check(args_of(ins)[0] in labels, f"{eid}: rótulo inexistente na linha {k}")
    # todas as mensagens existem nos textos gerados
    for lang in ("porbr", "engus"):
        f = msgedit.bnd4_files(dcx.decompress((mod_dir / "msg" / lang / "menu_dlc01.msgbnd.dcx").read_bytes()))
        table = msgedit.read_fmg_full(f["EventTextForMap_dlc01.fmg"])
        used = {args_of(i)[0] for instrs in ev.values() for i in instrs if (i[0], i[1]) == (2007, 4)}
        check(all(table.get(m) for m in used), f"{lang}: mensagem sem texto")
    m19 = emevd_write.Model(dcx.decompress((mod_dir / "event" / "m19_00_00_00.emevd.dcx").read_bytes()))
    tail = m19.event(19002590).instrs[-2:]
    check(args_of(tail[0])[3] == br.F_CHAIN and args_of(tail[1])[1] == 7000, "m19 19002590 não confere")
    print(f"arquivos gerados conferidos: {len(ev)} eventos, INITs, trechos 1180/1181, textos pt/en, m19")
    return ev


def main():
    if len(sys.argv) > 1:
        ev = output_events(sys.argv[1])
    else:
        ev = dict(br.new_events({"modo": 1, "heolstor": 1, "derrota_graca": 1, "zerar": 1}))
    texts = br.message_table("porbr")
    n_cases = 0
    SC, WC, LC, BC = br.STREAK[1], br.WINS[1], br.LOSSES[1], br.BOSS_WINS[0][1]
    # as faixas permanentes não se sobrepõem e não tocam flags usadas pelo jogo
    allf = [f for lo, hi in br.PERSIST_RANGES for f in range(lo, hi + 1)]
    check(len(allf) == len(set(allf)), "faixas permanentes se sobrepõem")
    used_file = ROOT_WORK / "used_flags_low.json"
    if used_file.exists():
        import json
        clash = set(allf) & set(json.load(open(used_file)))
        check(not clash, f"flags permanentes usadas pelo jogo: {sorted(clash)[:10]}")
    check(all(0 < f < 1000 for f in allf), "fora do bloco 0-999")
    # 1) vitória: todos os pares (sequência, recorde) válidos
    for s in range(0, SC + 1):
        for b in sorted({s, min(s + 1, SC), min(s + 5, SC), SC}):
            t = s % 7
            w = World(play_mode=2, area=19, target=t)
            w.flags |= {br.F_EXPEDITION, br.F_VICTORY}
            w.set_thermo(br.STREAK, s); w.set_thermo(br.BEST, b); w.set_thermo(br.WINS, s)
            w.set_thermo(br.BOSS_WINS[t], min(s, BC))
            run(w, ev[br.EV_WIN])
            ns = min(s + 1, SC)
            check(w.thermo(br.STREAK) == ns, f"sequência {s}->{w.thermo(br.STREAK)}")
            check(w.thermo(br.BEST) == max(b, ns), f"recorde {b},{ns}->{w.thermo(br.BEST)}")
            check(w.thermo(br.WINS) == min(s + 1, WC), "vitórias")
            check(w.msgs[0] == br.MSG_VICTORY + ns, f"mensagem {w.msgs}")
            check((br.MSG_NEW_RECORD in w.msgs) == (ns > b), f"novo recorde s={s} b={b} {w.msgs}")
            check(w.thermo(br.BOSS_WINS[t]) == min(s + 1, BC), "contagem por boss")
            check(all(w.thermo(br.BOSS_WINS[o]) == 0 for o in range(10) if o != t), "contou boss errado")
            check(all(m in texts for m in w.msgs), "mensagem sem texto")
            # segunda execução na mesma arena: não conta de novo
            before = set(w.flags)
            try:
                run(w, ev[br.EV_WIN]); check(False, "não esperou")
            except Blocked:
                pass
            check(w.flags == before, "contou duas vezes")
            n_cases += 1
    # Heolstor (m18) conta para o boss 7, qualquer que seja o alvo
    w = World(play_mode=2, area=18, target=2); w.flags |= {br.F_EXPEDITION, br.F_VICTORY}
    run(w, ev[br.EV_WIN]); check(w.thermo(br.BOSS_WINS[7]) == 1 and w.thermo(br.BOSS_WINS[2]) == 0, "m18 -> boss 7")
    # modo normal: nada é contado
    w = World(play_mode=0, area=19); w.flags |= {br.F_EXPEDITION, br.F_VICTORY}
    run(w, ev[br.EV_WIN]); check(w.thermo(br.STREAK) == 0 and not w.msgs, "modo normal contou")
    # 2) derrota: mostra a sequência final, zera, conta a derrota
    for s, l in ((0, 0), (1, 3), (7, 47), (SC, LC)):
        w = World(play_mode=2, area=19); w.flags |= {br.F_EXPEDITION, br.F_DEFEAT}
        w.set_thermo(br.STREAK, s); w.set_thermo(br.BEST, 50); w.set_thermo(br.LOSSES, l)
        run(w, ev[br.EV_LOSS])
        check(w.thermo(br.STREAK) == 0 and w.thermo(br.BEST) == 50 and w.thermo(br.LOSSES) == min(l + 1, LC), "derrota")
        check(w.msgs == [br.MSG_FINAL + s], f"mensagem da derrota {w.msgs}")
        n_cases += 1
    # 3) chegada: mostra exatamente os valores
    for s, b, v, l, k, t in [(0, 0, 0, 0, 0, 0), (3, 7, 12, 4, 2, 3), (SC, SC, WC, LC, BC, 9), (1, 1, 1, 1, 1, 7)]:
        w = World(play_mode=2, area=12, target=t); w.flags |= {br.F_EXPEDITION, br.F_DAY3}
        w.set_thermo(br.STREAK, s); w.set_thermo(br.BEST, b); w.set_thermo(br.WINS, v)
        w.set_thermo(br.LOSSES, l); w.set_thermo(br.BOSS_WINS[t], k)
        run(w, ev[br.EV_ARRIVE])
        want = [br.MSG_TITLE, br.MSG_DRAWN + t, br.MSG_BOSS_WINS + k, br.MSG_STREAK + s, br.MSG_BEST + b,
                br.MSG_WINS + v, br.MSG_LOSSES + l]
        check(w.msgs == want, f"chegada {w.msgs}")
        check(all(m in texts for m in w.msgs), "mensagem sem texto")
        n_cases += 1
    for t in range(10):
        w = World(play_mode=2, area=12, target=t); w.flags |= {br.F_EXPEDITION, br.F_DAY3}
        run(w, ev[br.EV_ARRIVE]); check(w.msgs[1] == br.MSG_DRAWN + t, f"boss sorteado {t}: {w.msgs}")
    w = World(play_mode=1, area=12); w.flags |= {br.F_EXPEDITION, br.F_DAY3}
    run(w, ev[br.EV_ARRIVE]); check(w.msgs == [br.MSG_NORMAL_HINT], f"dica normal {w.msgs}")
    run(w, ev[br.EV_ARRIVE]); check(w.msgs == [br.MSG_NORMAL_HINT], "dica repetiu")
    # 3b) modo normal: cada derrota conta uma tentativa, mostrada ao voltar
    w = World(play_mode=0, area=19); w.flags |= {br.F_EXPEDITION, br.F_DAY3, br.F_HINT_SHOWN}
    for n in range(1, br.ATTEMPT[1] + 3):
        w.area = 19; w.flags.add(br.F_WIPE); w.msgs = []
        run(w, ev[br.EV_WIPE]); w.area = 12; w.msgs = []
        run(w, ev[br.EV_ARRIVE])
        k = min(n, br.ATTEMPT[1])
        check(w.msgs == [br.MSG_ATTEMPT + k], f"tentativa {n}: {w.msgs}")
        check(texts[br.MSG_ATTEMPT + k].endswith(str(k + 1) + ("+" if k == br.ATTEMPT[1] else "")), "texto tentativa")
        n_cases += 1
    w = World(); w.flags |= set(range(br.ATTEMPT[0] + 1, br.ATTEMPT[0] + 6))
    run(w, ev[br.EV_ARRIVE]); check(not (w.flags & set(range(7540, 7560))), "hub não zerou tentativas")
    check(all(texts[br.MSG_VICTORY + m].startswith("MARCO") for m in br.MILESTONES), "marcos")
    # hub: limpa as flags de sessão
    w = World(); w.flags |= set(range(7592, 7600))
    run(w, ev[br.EV_ARRIVE]); check(not (w.flags & set(range(7592, 7600))), "hub não limpou")
    # 4) encadeamento para o Heolstor
    for mp, op in ((4, 14), (0, 93), (1, 93), (2, 93)):
        w = World(play_mode=2, area=19, mp=mp); w.flags |= {br.F_EXPEDITION, br.F_VICTORY, br.F_BOSS_KILLED, br.F_WIN_COUNTED}
        run(w, ev[br.EV_CHAIN])
        check(w.warps == [(2003, op, 18, br.HEOLSTOR_ENTRY)], f"warp {w.warps}")
        check(br.F_CHAIN in w.flags and br.F_CHAIN_DONE in w.flags, "flags do encadeamento")
        check(not ({br.F_VICTORY, br.F_BOSS_KILLED, br.F_WIN_COUNTED} & w.flags), "flags da luta não limpas")
        w.area = 18; w.warps = []; run(w, ev[br.EV_CHAIN]); check(not w.warps, "encadeou duas vezes")
    w = World(play_mode=2, area=18); w.flags |= {br.F_EXPEDITION, br.F_VICTORY}
    try:
        run(w, ev[br.EV_CHAIN]); check(False, "encadeou a partir do m18")
    except Blocked:
        pass
    w = World(play_mode=0, area=19); w.flags |= {br.F_EXPEDITION, br.F_VICTORY}
    check(run(w, ev[br.EV_CHAIN]) == "end" and not w.warps, "encadeou no modo normal")
    # 5) derrota no modo normal -> graça
    for mp, op in ((4, 14), (0, 93)):
        w = World(play_mode=0, area=19, mp=mp)
        w.flags |= {br.F_EXPEDITION, br.F_WIPE, br.F_BOSS_PHASE, br.F_DOOR, br.F_DEFEAT_LOCK, br.F_DAY3}
        run(w, ev[br.EV_WIPE])
        check(w.warps == [(2003, op, 12, br.GRACE_M12)], f"warp graça {w.warps}")
        check(not ({br.F_WIPE, br.F_BOSS_PHASE, br.F_DOOR, br.F_DEFEAT_LOCK} & w.flags), "flags não limpas")
        check(br.F_DAY3 in w.flags, "dia 3 perdido")
    w = World(play_mode=2, area=19); w.flags |= {br.F_EXPEDITION, br.F_WIPE}
    check(run(w, ev[br.EV_WIPE]) == "end" and not w.warps, "volta à graça no Boss Rush")
    # 6) trecho inserido no 1180/1181
    for pm, wipe in ((0, True), (1, True), (2, False)):
        w = World(play_mode=pm)
        r = run(w, br.defeat_patch() + [[2003, 66, struct.pack("<iii", 0, 7516, 1), -1]])
        check((br.F_WIPE in w.flags) == wipe and ((7516 in w.flags) == (not wipe)), f"patch derrota pm={pm}")
    # 7) zerar histórico (só no hub)
    if br.EV_RESET_STATS not in ev:
        ev[br.EV_RESET_STATS] = br.reset_stats_event()
    w = World(); w.set_thermo(br.STREAK, 5); w.set_thermo(br.LOSSES, 9); w.set_thermo(br.BOSS_WINS[4], 3)
    run(w, ev[br.EV_RESET_STATS])
    check(w.thermo(br.STREAK) == 0 and w.thermo(br.LOSSES) == 0 and w.thermo(br.BOSS_WINS[4]) == 0, "zerar")
    check(not (w.flags & set(allf)), "zerar deixou flags")
    w = World(); w.flags.add(br.F_EXPEDITION); w.set_thermo(br.STREAK, 5)
    run(w, ev[br.EV_RESET_STATS]); check(w.thermo(br.STREAK) == 5, "zerou durante a expedição")
    # 8) uma sequência longa aleatória de vitórias/derrotas contra um modelo simples
    rnd = random.Random(7)
    w = World(play_mode=2, area=19)
    s = b = v = 0
    for _ in range(400):
        w.flags -= set(range(7592, 7600)); w.flags.add(br.F_EXPEDITION); w.msgs = []
        if rnd.random() < 0.7:
            w.flags.add(br.F_VICTORY); w.flags.discard(br.F_DEFEAT); run(w, ev[br.EV_WIN])
            s = min(s + 1, SC); b = max(b, s); v = min(v + 1, WC)
        else:
            w.flags.add(br.F_DEFEAT); w.flags.discard(br.F_VICTORY); run(w, ev[br.EV_LOSS]); s = 0
        check((w.thermo(br.STREAK), w.thermo(br.BEST), w.thermo(br.WINS)) == (s, b, v), "modelo aleatório")
        n_cases += 1
    unknown = sorted(set(w.other))
    print(f"simulação OK: {n_cases} casos; instruções sem efeito simulado: {unknown}")


if __name__ == "__main__":
    main()
