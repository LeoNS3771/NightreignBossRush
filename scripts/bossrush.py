"""
v2.0 - Modo BOSS RUSH (no lugar do "Profundezas da Noite" / Deep of Night) e "derrota volta à graça".

Como o jogo funciona (conferido nos arquivos de evento originais):
  - Deep of Night = Play Mode 2 (3[40] IF Play Mode). A expedição é Game Mode 2 nos dois modos.
    Prova: na arena do Heolstor (m18) o evento 18002610/18002620 (final com créditos) só roda fora do
    Play Mode 2, e o 18002590 (tela de resultado) só roda no Play Mode 2.
  - VITÓRIA: o boss morre -> 90075901 liga 7513 e, 5 s depois, 7512. O evento do mapa 19002590 (m19)
    espera 7512, mostra o texto 4000, espera 15 s e liga 7000 -> o jogo encerra a expedição (resultado).
  - DERROTA: os eventos 1180 (coop) e 1181 (solo) do common.emevd detectam o grupo todo caído,
    mostram o texto 4010, ligam 7516 e, 5 s depois, 7001 -> resultado + menu.
  - O m12 (graça do dia 3) manda o grupo para a arena pelo "boss alvo": 0-6 -> m19 (a variação do
    mapa escolhe o boss), 7 -> m18 (Heolstor), 8/9 -> m16 (DLC). Nenhuma instrução troca o boss alvo
    ou a variação do m19 dentro da partida: o boss sorteado vale a partida inteira.

O que este módulo faz (cada parte com chave no config.ini, seção [bossrush]):
  1. Boss Rush (Play Mode 2):
     - sequência de vitórias, recorde e total de vitórias GUARDADOS NO SAVE (flags 301-399, 401-499,
       701-799, bloco 0-999 que o jogo usa para progresso permanente: 110-181 são os desbloqueios);
     - ao chegar na graça do dia 3: mostra "BOSS RUSH", a sequência atual, o recorde e o total;
     - vitória: sequência +1, recorde, contagem por boss; mensagens "Vitória! Sequência: N" / "NOVO RECORDE!";
     - encadeamento: depois do boss do m19, em vez do resultado, cura tudo e leva o grupo para o
       Heolstor (m18) - o "próximo boss" automático dentro da mesma partida; depois dele, resultado;
     - derrota: "Sequência encerrada", sequência volta a 0, e o jogo segue para o resultado e o menu.
     - sorteio uniforme dos Senhores da Noite (NightBossMenuParam, pesos por profundidade).
  2. Modo normal (fora do Play Mode 2): o grupo todo caiu -> em vez do resultado, todos revivem e voltam
     para a graça do dia 3 com o boss reiniciado (o mapa da arena recarrega do zero).
"""
import struct
from emevd_write import I

PLAYER = 10000
ALL_PLAYERS = 20000

# --- flags do jogo ---
F_EXPEDITION = 7500          # expedição em andamento (desligada no hub)
F_BOSS_PHASE = 7510          # grupo foi para a arena do boss final (12002001)
F_BOSS_ENGAGED = 7511        # luta começou (90075900)
F_VICTORY = 7512             # boss final derrotado (90075901, 5 s depois da morte)
F_BOSS_KILLED = 7513         # boss morreu (90075901)
F_DEFEAT = 7516              # grupo todo caiu (1180/1181)
F_DEFEAT_2 = 7519            # ligada junto com 7516
F_DOOR_OPEN = 7522           # porta do m12 (12002010)
F_DOOR = 7523                # porta atravessada (12002010)
F_DEFEAT_LOCK = 9017         # 1180/1181: invencibilidade dos outros durante a derrota
F_DAY3 = 9052

# --- flags de sessão do mod (7590-7599 livres; 7590/7591 já usadas pelos frascos/teleporte) ---
F_WIN_COUNTED = 7592         # vitória desta arena já contada
F_CHAIN_DONE = 7593          # já encadeou para o Heolstor nesta partida
F_CHAIN = 7594               # (rede) encadeamento em andamento: o m19 não liga 7000
F_WIPE = 7595                # (rede) modo normal: grupo caiu -> voltar à graça
F_LOSS_COUNTED = 7596        # derrota já contada
F_TMP = 7597                 # auxiliar (mensagens / novo recorde)
F_HINT_SHOWN = 7598          # dica do modo normal já mostrada nesta partida
F_NEW_RECORD = 7599          # a vitória desta arena bateu o recorde
SESSION_FLAGS = (7592, 7599)
ATTEMPT = (7539, 20)         # 7540..7559 (sessão): derrotas nesta partida no modo normal -> "Tentativa N"
SESSION_RANGES = [SESSION_FLAGS, (ATTEMPT[0] + 1, ATTEMPT[0] + ATTEMPT[1])]

# --- dados permanentes (save) em "termômetro": valor N = flags base+1 .. base+N ligadas ---
# (base, máximo). Bloco 0-999: o mesmo dos desbloqueios permanentes do jogo (110-181), que vai para o save.
# Faixas escolhidas onde o número não aparece em NENHUM evento, param ou diálogo do jogo (nem como
# outra coisa que não flag): ver scan em work/used_flags_low.json.
STREAK = (630, 70)           # 631..700 sequência atual
BEST = (810, 70)             # 811..880 recorde (mesmo máximo da sequência)
WINS = (702, 98)             # 703..800 vitórias no Boss Rush
LOSSES = (902, 48)           # 903..950 derrotas no Boss Rush
BOSS_WINS = [(184, 9), (416, 9), (484, 9), (256, 9), (283, 9),      # vitórias por Senhor da Noite
             (880, 9), (889, 9), (964, 9), (973, 9), (982, 9)]      # (índice = enum Target Boss 0-9)
COUNTERS = [STREAK, BEST, WINS, LOSSES] + BOSS_WINS
PERSIST_RANGES = [(b + 1, b + c) for b, c in COUNTERS]

# --- eventos novos (common.emevd; 1965-1989 livres) ---
EV_ARRIVE = 1970
EV_WIN = 1971
EV_LOSS = 1972
EV_CHAIN = 1973
EV_POST_CHAIN = 1974
EV_WIPE = 1975
EV_RESET_STATS = 1976

# --- mapas / regiões ---
GRACE_M12 = 12002800         # graça antes da porta (mesmo destino do pulo para o dia 3)
HEOLSTOR_ENTRY = 18002200    # entrada do m18 (destino do 12002099 do jogo)
MP_SINGLE = 4

# --- textos novos (EventTextForMap_dlc01, mostrados com 2007[4] Display Blinking Message) ---
MSG_TITLE = 7920000
MSG_NEXT_HEOLSTOR = 7920001
MSG_NEW_RECORD = 7920002
MSG_WIPE = 7920003
MSG_STREAK_OVER = 7920004      # (não usado desde que a derrota mostra "Sequência encerrada: N")
MSG_NORMAL_HINT = 7920005
MSG_STATS_RESET = 7920006
MSG_STREAK = 7920100         # + n  "Sequência atual: n"
MSG_BEST = 7920200           # + n  "Recorde: n"
MSG_WINS = 7920300           # + n  "Vitórias no Boss Rush: n"
MSG_VICTORY = 7920400        # + n  "Vitória! Sequência: n"
MSG_FINAL = 7920500          # + n  "Sequência encerrada: n"
MSG_DRAWN = 7920600          # + b  "Senhor da Noite sorteado: <nome>" (b = enum Target Boss 0-9)
MSG_BOSS_WINS = 7920700      # + n  "Vitórias contra ele: n"
MSG_LOSSES = 7920800         # + n  "Derrotas: n"
MSG_ATTEMPT = 7920900        # + n  "Tentativa n+1" (n = derrotas nesta partida, modo normal)
MILESTONES = (5, 10, 20, 30, 50, 70)   # sequências com mensagem especial
BOSS_NAME_IDS = [131060 + b for b in range(10)]   # CL_MenuText(_dlc01): nomes dos Senhores da Noite

TEXTS = {
    "porbr": {
        MSG_TITLE: "BOSS RUSH: vença para aumentar a sequência",
        MSG_NEXT_HEOLSTOR: "Próximo boss: Heolstor, o Lorde da Noite",
        MSG_NEW_RECORD: "NOVO RECORDE!",
        MSG_WIPE: "Derrota! De volta à graça, o boss foi reiniciado",
        MSG_STREAK_OVER: "Sequência encerrada",
        MSG_NORMAL_HINT: "Se o grupo todo cair, todos voltam para esta graça",
        MSG_STATS_RESET: "Histórico do Boss Rush zerado",
        "streak": "Sequência atual: {n}",
        "best": "Recorde: {n}",
        "wins": "Vitórias no Boss Rush: {n}",
        "victory": "Vitória! Sequência: {n}",
        "final": "Sequência encerrada: {n}",
        "drawn": "Senhor da Noite sorteado: {name}",
        "bosswins": "Vitórias contra ele: {n}",
        "losses": "Derrotas no Boss Rush: {n}",
        "attempt": "Tentativa {n}",
        "milestone": "MARCO! {n} vitórias seguidas!",
    },
    "engus": {
        MSG_TITLE: "BOSS RUSH: win to extend your streak",
        MSG_NEXT_HEOLSTOR: "Next boss: Heolstor the Nightlord",
        MSG_NEW_RECORD: "NEW RECORD!",
        MSG_WIPE: "Defeat! Back to the grace, the boss was reset",
        MSG_STREAK_OVER: "Streak over",
        MSG_NORMAL_HINT: "If the whole party falls, everyone returns to this grace",
        MSG_STATS_RESET: "Boss Rush history cleared",
        "streak": "Current streak: {n}",
        "best": "Best streak: {n}",
        "wins": "Boss Rush wins: {n}",
        "victory": "Victory! Streak: {n}",
        "final": "Streak over: {n}",
        "drawn": "Nightlord drawn: {name}",
        "bosswins": "Wins against it: {n}",
        "losses": "Boss Rush defeats: {n}",
        "attempt": "Attempt {n}",
        "milestone": "MILESTONE! {n} wins in a row!",
    },
}
# chave do texto -> (id base, máximo do contador mostrado)
NUMBERED = {"streak": (MSG_STREAK, STREAK[1]), "best": (MSG_BEST, BEST[1]), "wins": (MSG_WINS, WINS[1]),
            "victory": (MSG_VICTORY, STREAK[1]), "final": (MSG_FINAL, STREAK[1]),
            "bosswins": (MSG_BOSS_WINS, BOSS_WINS[0][1]), "losses": (MSG_LOSSES, LOSSES[1])}


def message_table(lang, boss_names=None):
    """{id: texto} de todas as mensagens novas de um idioma. boss_names: {b: nome} (textos do jogo)."""
    t = TEXTS[lang]
    out = {k: v for k, v in t.items() if isinstance(k, int)}
    for key, (base, cap) in NUMBERED.items():
        for n in range(cap + 1):
            out[base + n] = t[key].format(n=f"{n}+" if n == cap else n)
    for n in MILESTONES:                               # a mensagem de vitória vira "MARCO!" nesses valores
        out[MSG_VICTORY + n] = t["milestone"].format(n=n)
    cap = ATTEMPT[1]
    for n in range(cap + 1):                           # n derrotas -> tentativa n+1
        out[MSG_ATTEMPT + n] = t["attempt"].format(n=f"{n + 1}+" if n == cap else n + 1)
    for b in range(10):
        name = (boss_names or {}).get(b) or f"#{b}"
        out[MSG_DRAWN + b] = t["drawn"].format(name=name)
    return out


def drawn_boss_message(gap):
    """Mostra o nome do boss alvo da partida (1003[252] GOTO IF Targeting Boss, como o m12 do jogo) e
    quantas vezes ele já foi vencido. Usa os rótulos 10-20."""
    L0, L_DONE = 10, 20
    ins = [I(1003, 252, L0 + b, b) for b in range(10)] + [I(1000, 103, L_DONE)]
    for b in range(10):
        ins += [I(1014, L0 + b), msg(MSG_DRAWN + b), wait(gap)]
        ins += thermo_show(BOSS_WINS[b], MSG_BOSS_WINS) + [wait(gap), I(1000, 103, L_DONE)]
    return ins + [I(1014, L_DONE)]


# ---------------- instruções auxiliares ----------------
def sf(flag, state):
    return I(2003, 66, 0, flag, state)


def nf(flag, state):
    return I(2003, 69, 0, flag, state)


def skip_if_flag(n, state, flag):
    return I(1003, 1, n, state, 0, flag)


def end_if_flag(state, flag, restart=0):
    return I(1003, 2, restart, state, 0, flag)


def wait(s):
    return I(1001, 0, float(s))


def msg(mid):
    return I(2007, 4, mid)


def batch(lo, hi, state):
    return I(2003, 22, lo, hi, state)


def end(restart=0):
    return I(1000, 4, restart)


def play_mode_gate(boss_rush, group=1):
    """Termina o evento se o modo não for o desejado. boss_rush=True: só no Play Mode 2 (Deep of Night).
    Mesmo padrão do 90065920 do jogo: IF Play Mode num grupo + teste sem esperar (Uncompiled)."""
    return [I(3, 40, group, 2),
            I(1000, 2, 0, 0 if boss_rush else 1, group)]   # END se grupo FALHOU (BR) / PASSOU (normal)


def hub_reset():
    """No hub (sem expedição) limpa as flags de sessão do mod e termina (o jogo também zera as 75xx
    ao começar a expedição; isto é só garantia, como já fazem os frascos/teleporte do mod)."""
    return ([skip_if_flag(len(SESSION_RANGES) + 1, 1, F_EXPEDITION)]
            + [batch(lo, hi, 0) for lo, hi in SESSION_RANGES]
            + [end()])


# ---------------- termômetro (valores permanentes) ----------------
def thermo_increment(counter):
    """valor += 1 (até o máximo). De cima para baixo: liga base+k se base+k-1 estava ligada; por fim liga base+1.
    Cada passo só lê flags abaixo das que já mudaram, então o resultado é exatamente valor+1."""
    base, cap = counter
    ins = []
    for k in range(cap, 1, -1):
        ins += [skip_if_flag(1, 0, base + k - 1), sf(base + k, 1)]
    ins.append(sf(base + 1, 1))
    return ins


def thermo_raise_to(dst_counter, src_counter, new_record_flag=None):
    """dst = max(dst, src). Liga dst+k para todo k com src+k ligada. Se alguma estava desligada (recorde
    batido), liga new_record_flag."""
    dst, cap = dst_counter
    src, scap = src_counter
    assert cap >= scap
    ins = []
    for k in range(1, scap + 1):
        if new_record_flag is None:
            ins += [skip_if_flag(1, 0, src + k), sf(dst + k, 1)]
        else:
            ins += [skip_if_flag(3, 0, src + k), skip_if_flag(2, 1, dst + k),
                    sf(dst + k, 1), sf(new_record_flag, 1)]
    return ins


def thermo_show(counter, msg_base):
    """Mostra a mensagem msg_base+N (N = valor atual). Usa F_TMP como "já mostrou"."""
    base, cap = counter
    ins = [sf(F_TMP, 0)]
    for k in range(cap, 0, -1):
        ins += [skip_if_flag(3, 0, base + k), skip_if_flag(2, 1, F_TMP), msg(msg_base + k), sf(F_TMP, 1)]
    ins += [skip_if_flag(1, 1, F_TMP), msg(msg_base + 0)]
    return ins


# ---------------- eventos ----------------
def arrive_event(show_stats, normal_hint):
    """Na graça do dia 3 (m12): Boss Rush mostra título e histórico; modo normal mostra a dica uma vez."""
    ins = hub_reset() + [
        I(3, 8, 0, 1, 12, 0, 0, 0),                    # jogador no m12
        I(3, 0, 0, 1, 0, F_DAY3),                      # e o dia 3 começou (o 12002000 liga ao chegar)
        wait(7.0),                                      # depois da animação/fade de chegada do jogo
        I(3, 40, 1, 2),
        I(1000, 101, 1, 0, 1),                         # não é Boss Rush -> rótulo 1 (modo normal)
    ]
    if show_stats:
        gap = 3.5
        ins += [msg(MSG_TITLE), wait(gap)]
        ins += drawn_boss_message(gap)
        ins += thermo_show(STREAK, MSG_STREAK) + [wait(gap)]
        ins += thermo_show(BEST, MSG_BEST) + [wait(gap)]
        ins += thermo_show(WINS, MSG_WINS) + [wait(gap)]
        ins += thermo_show(LOSSES, MSG_LOSSES)
    ins += [end(), I(1014, 1)]
    if normal_hint:
        # 1ª chegada: dica; depois de cada derrota (volta à graça): "Tentativa N"
        ins += [skip_if_flag(3, 1, F_HINT_SHOWN), sf(F_HINT_SHOWN, 1), msg(MSG_NORMAL_HINT), end()]
        ins += [end_if_flag(0, ATTEMPT[0] + 1)] + thermo_show(ATTEMPT, MSG_ATTEMPT)
    ins.append(end())
    return ins


def _boss_kill_counter():
    """Conta a vitória para o boss certo. m18 = Heolstor (7, também quando veio pelo encadeamento);
    senão o boss alvo da partida."""
    L_HEOL, L_DONE = 7, 20
    ins = [I(1003, 7, 1, 0, 18, 0, 0, 0),              # NÃO está no m18 -> pula 1
           I(1000, 103, L_HEOL)]
    for b in range(10):
        ins.append(I(1003, 252, b, b))                  # GOTO rótulo b se o boss alvo = b
    ins.append(I(1000, 103, L_DONE))
    for b in range(10):
        ins += [I(1014, b)] + thermo_increment(BOSS_WINS[b]) + [I(1000, 103, L_DONE)]
    ins.append(I(1014, L_DONE))
    return ins


def win_event():
    # espera "venceu" E "ainda não contou"; no fim reinicia (END tipo 1) e volta a esperar:
    # depois do encadeamento o F_WIN_COUNTED é desligado e a vitória no Heolstor conta de novo
    ins = hub_reset() + play_mode_gate(True) + [
        I(3, 0, 1, 0, 0, F_WIN_COUNTED),
        I(3, 0, 1, 1, 0, F_VICTORY),
        I(0, 0, 0, 1, 1),
        sf(F_WIN_COUNTED, 1),
        sf(F_NEW_RECORD, 0),
    ]
    ins += thermo_increment(STREAK)
    ins += thermo_raise_to(BEST, STREAK, new_record_flag=F_NEW_RECORD)
    ins += thermo_increment(WINS)
    ins += _boss_kill_counter()
    ins += [I(2000, 5, 0), wait(6.0)]                  # Save Request (como o 1180 do jogo), espera o texto do jogo
    ins += thermo_show(STREAK, MSG_VICTORY)
    ins += [wait(4.5), skip_if_flag(1, 0, F_NEW_RECORD), msg(MSG_NEW_RECORD), end(1)]
    return ins


def loss_event():
    ins = hub_reset() + play_mode_gate(True) + [
        I(3, 0, 1, 0, 0, F_LOSS_COUNTED),
        I(3, 0, 1, 1, 0, F_DEFEAT),
        I(0, 0, 0, 1, 1),
        sf(F_LOSS_COUNTED, 1),
    ]
    ins += thermo_show(STREAK, MSG_FINAL)              # "Sequência encerrada: N" (o jogo liga 7001 em 5 s)
    ins += thermo_increment(LOSSES)
    ins += [batch(STREAK[0] + 1, STREAK[0] + STREAK[1], 0),   # sequência volta a 0 (o recorde já foi salvo na vitória)
            I(2000, 5, 0),                              # Save Request antes do resultado
            end(1)]
    return ins


def chain_event():
    """Depois do boss do m19: em vez do resultado, cura e leva todos ao Heolstor (m18).
    Igual ao 12002099 do jogo (Warp Player With Player No para 18002200) em coop; 2003[14] em solo."""
    L_SOLO = 1
    ins = hub_reset() + play_mode_gate(True) + [
        end_if_flag(1, F_CHAIN_DONE),
        I(3, 8, 1, 1, 19, 0, 0, 0),                    # na arena m19
        I(3, 0, 1, 1, 0, F_VICTORY),                   # e venceu
        I(0, 0, 0, 1, 1),
        nf(F_CHAIN, 1),                                 # o 19002590 (modificado) não liga 7000
        sf(F_CHAIN, 1),
        sf(F_CHAIN_DONE, 1),
        wait(12.5),                                     # depois das mensagens de vitória (6 s) e de recorde (10,5 s)
        msg(MSG_NEXT_HEOLSTOR),
        wait(3.0),
        I(2004, 77, 1.0, 1.0, 1, 0.0),                 # Fade to Black
        wait(1.5),
        nf(F_BOSS_ENGAGED, 0), nf(F_VICTORY, 0), nf(F_BOSS_KILLED, 0),
        sf(F_BOSS_ENGAGED, 0), sf(F_VICTORY, 0), sf(F_BOSS_KILLED, 0),
        sf(F_WIN_COUNTED, 0),
        I(2004, 12, ALL_PLAYERS, 0), I(2004, 12, PLAYER, 0),   # tira a imortalidade do fim da luta (90075901)
        I(2004, 21, PLAYER, 509), I(2004, 21, PLAYER, 102121),
        I(2004, 47), I(2004, 87),                       # cura total + frascos (como o 12002000 do m12)
        I(1003, 105, L_SOLO, MP_SINGLE),
        I(2003, 93, 18, 0, 0, 0, HEOLSTOR_ENTRY),      # coop: todos juntos (como o 12002099)
        wait(5.0), end(),
        I(1014, L_SOLO),
        I(2003, 14, 18, 0, 0, 0, HEOLSTOR_ENTRY, 0),   # solo (como o pulo para o dia 3, testado)
        wait(5.0), end(),
    ]
    return ins


def post_chain_event():
    """Depois do loading no m18: garante que ninguém ficou imortal e reabastece."""
    return hub_reset() + play_mode_gate(True) + [
        end_if_flag(0, F_CHAIN_DONE),
        I(3, 8, 0, 1, 18, 0, 0, 0),
        wait(2.0),
        I(2004, 12, ALL_PLAYERS, 0), I(2004, 12, PLAYER, 0), I(2004, 15, PLAYER, 0),
        I(2004, 21, PLAYER, 509), I(2004, 21, PLAYER, 102121),
        I(2004, 47), I(2004, 87),
        end(),
    ]


def wipe_event():
    """Modo normal: o 1180/1181 (modificados) ligam F_WIPE em vez da derrota. Revive (SpEffect 540150, o
    mesmo que o jogo aplica para reviver um jogador caído), cura e volta todos para a graça do dia 3.
    As flags da luta são desligadas: ao recarregar o m12 o jogo refaz a chegada (12002000: cura + frascos)
    e a porta/arena funcionam de novo; a arena recarrega do zero (boss com vida cheia)."""
    L_SOLO = 1
    clear = [F_BOSS_PHASE, F_BOSS_ENGAGED, F_VICTORY, F_BOSS_KILLED, F_DEFEAT, F_DEFEAT_2,
             F_DOOR_OPEN, F_DOOR, F_DEFEAT_LOCK, F_WIPE]
    ins = hub_reset() + play_mode_gate(False) + [
        I(3, 0, 0, 1, 0, F_WIPE),
        I(2004, 8, PLAYER, 540150),                     # revive (o 1180/1181 usam no jogador caído, SpEffect 540157)
        wait(1.0),
        msg(MSG_WIPE),
        I(2004, 77, 1.0, 1.0, 1, 0.0),
        wait(1.5),
    ]
    ins += [nf(f, 0) for f in clear] + [sf(f, 0) for f in clear]
    ins += thermo_increment(ATTEMPT)
    ins += [I(2004, 15, e, 0) for e in (PLAYER, 10002, 10003, 10004)]   # 1180 deixa os outros invencíveis
    ins += [I(2004, 21, e, 102140) for e in (PLAYER, ALL_PLAYERS, 10002, 10003, 10004)]   # efeito da derrota (1180/1181)
    ins += [I(2004, 12, PLAYER, 0), I(2004, 47), I(2004, 87),
            I(1003, 105, L_SOLO, MP_SINGLE),
            I(2003, 93, 12, 0, 0, 0, GRACE_M12),
            wait(5.0), end(1),                          # reinicia: pronto para a próxima derrota
            I(1014, L_SOLO),
            I(2003, 14, 12, 0, 0, 0, GRACE_M12, 0),
            wait(5.0), end(1)]
    return ins


def reset_stats_event():
    """[bossrush] zerar_historico = sim: zera tudo no hub (uma vez por carregamento)."""
    lo_hi = PERSIST_RANGES
    return ([end_if_flag(1, F_EXPEDITION)] + [batch(lo, hi, 0) for lo, hi in lo_hi]
            + [I(2000, 5, 0), wait(3.0), msg(MSG_STATS_RESET), end()])


# ---------------- modificações nos eventos originais ----------------
def defeat_patch(group=7):
    """Inserido logo antes do texto de derrota no 1180/1181: no modo normal liga F_WIPE e termina
    (sem 7516/7001 = sem resultado). No Boss Rush segue a derrota original."""
    return [I(3, 40, group, 2),
            I(1000, 1, 2, 1, group),                  # Play Mode 2 -> pula 2 (derrota original)
            nf(F_WIPE, 1),
            end()]


DEFEAT_SITES = {1180: 85, 1181: 59}   # índice da instrução "END IF Event Flag 7513" antes do texto 4010


def patch_defeat(model):
    """Insere defeat_patch() depois do END IF 7513 do 1180/1181. Confere o lugar antes de mexer."""
    import emevd
    out = []
    for eid, idx in DEFEAT_SITES.items():
        ev = model.event(eid)
        bank, iid, args, _ = ev.instrs[idx]
        nxt = ev.instrs[idx + 1]
        flag = struct.unpack_from("<i", args, 4)[0]   # END IF Event Flag: 3 bytes + alinhamento, flag no byte 4
        if (bank, iid) != (1003, 2) or flag != F_BOSS_KILLED or (nxt[0], nxt[1]) not in ((2007, 21), (2003, 66)):
            raise RuntimeError(f"evento {eid}: ponto de inserção não confere ({bank}[{iid}] flag {flag})")
        ev.instrs[idx + 1:idx + 1] = defeat_patch()
        out.append(eid)
    return out


def patch_m19_victory(model):
    """19002590: [IF 7512] [texto 4000] [espera 15 s] [liga 7000]. Insere "END IF F_CHAIN" antes do 7000."""
    ev = model.event(19002590)
    last = ev.instrs[-1]
    if (last[0], last[1]) != (2003, 66) or struct.unpack_from("<i", last[2], 4)[0] != 7000:
        raise RuntimeError("19002590: última instrução não é 'liga 7000'")
    ev.instrs.insert(len(ev.instrs) - 1, end_if_flag(1, F_CHAIN))


def new_events(opts):
    """[(id, instruções)] conforme as opções."""
    ev = []
    if opts["modo"]:
        ev += [(EV_ARRIVE, arrive_event(True, opts["derrota_graca"])), (EV_WIN, win_event()), (EV_LOSS, loss_event())]
        if opts["heolstor"]:
            ev += [(EV_CHAIN, chain_event()), (EV_POST_CHAIN, post_chain_event())]
    elif opts["derrota_graca"]:
        ev.append((EV_ARRIVE, arrive_event(False, True)))
    if opts["derrota_graca"]:
        ev.append((EV_WIPE, wipe_event()))
    if opts["zerar"]:
        ev.append((EV_RESET_STATS, reset_stats_event()))
    return ev


def uniform_lottery(menu, log):
    """NightBossMenuParam: os 10 Senhores da Noite (linhas 0-9) com o mesmo peso em todas as profundidades.
    As versões 'Sempre-Escuro' (10-18) ficam como no jogo (só a partir da profundidade 2)."""
    n = 0
    for rid in range(10):
        if rid in menu.rows:
            for d in range(1, 6):
                menu.set(rid, f"depth{d}ChanceWeight", 1000)
            n += 1
    log(f"boss rush: sorteio uniforme entre {n} Senhores da Noite")
