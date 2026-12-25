"""
Eventos novos adicionados ao common.emevd (Etapa 3):
  - frascos extras no início da expedição
  - teleporte para a arena do boss quando a tempestade termina de fechar
  - buffs (SpEffects) mantidos no jogador durante a expedição

Todos rodam localmente em cada jogador (Set Network Sync State = desligado), como os eventos
de frasco do próprio jogo (1303/1304), então funcionam em coop: cada um aplica no próprio personagem.
"""
import struct
from emevd_write import I

PLAYER = 10000

# Flags do jogo (common.emevd)
FLAG_DAY1_STARTED = 7500   # evento 1100: expedição começou (dia 1)
FLAG_DAY2_STARTED = 7505   # evento 1100: dia 2 começou
FLAG_NIGHT = 7515          # evento 1107: o círculo terminou de fechar, a noite (boss) começou

# Mensagens de diagnóstico (textos que já existem no jogo, EventTextForMap)
MSG_WARP_FAILED = 70040    # "De algum lugar, o som de uma porta pesada se abrindo ressoa"

EV_FLASK = 1950
EV_AREA_BASE = 2000   # um evento por área de boss (o 1951 da versão anterior não é mais usado)
EV_BUFF_BASE = 1960
MAX_BUFFS = 30


def init_event(event_id, slot=0):
    """2000[00] Initialize Event(slot, id, 0) — mesmo formato dos INITs originais sem parâmetros."""
    return [2000, 0, struct.pack("<iIi", slot, event_id, 0), -1]


def flask_event(extra):
    """+extra cargas uma vez por expedição. A trava existe porque o Warp Player recarrega o mapa
    e reinicia os scripts (sem ela os frascos seriam dados de novo)."""
    ins = [
        I(2000, 2, 0),
        I(1003, 1, 1, 1, 0, FLAG_DAY1_STARTED),          # no hub: limpa a trava
        _set_flag(FLAG_FLASK_DONE, 0),
        I(3, 0, 0, 1, 0, FLAG_DAY1_STARTED),             # espera a expedição começar
        I(1003, 2, 0, 1, 0, FLAG_FLASK_DONE),            # já dado nesta expedição: termina
        I(1, 0, 0, 1.0),
    ]
    ins += [I(2004, 86) for _ in range(extra)]           # Add Estus Charge
    ins.append(I(2004, 87))                              # Refill Estus
    ins.append(_set_flag(FLAG_FLASK_DONE, 1))
    return ins


# Mensagens reaproveitadas do jogo (EventTextForMap) para o modo diagnóstico:
MSG_HOP = 70010          # "Ouça, o murmúrio das ondas..."          -> saltou para um ponto intermediário
MSG_TARGET_LOADED = 70020  # "Um rico aroma flutua de algum lugar"  -> vai fazer o teleporte de mapa (loading)
MSG_NO_HOP = 71100       # "Totalmente bloqueado"                    -> nenhuma variante do quadrado do boss carregada; usa a 1ª
MSG_RETRY = 70050        # "Um rico aroma flutua de algum lugar próximo" -> tentativa A falhou, tentando B (espera o chão)
MSG_ARRIVED = 4080       # "Abre apenas para aqueles que possuem mérito" -> chegou a até 60 m do ponto do boss


FLAG_FLASK_DONE = 7590    # frascos extras já dados nesta expedição (livre: nenhum script do jogo usa 7590-7599)
FLAG_WARP_DONE = 7591     # teleporte desta noite já feito (o Warp Player recarrega o mapa e reinicia os scripts)
FLAG_DAY1_ACTIVE = FLAG_DAY1_STARTED


def _set_flag(flag, state):
    return I(2003, 66, 0, flag, state)


def area_warp_event(d1, d2, region, col, plan, delay, iterations, diag=False):
    """v7: teleporte para UMA área de boss com Warp Player (troca de mapa, com tela de loading).
    O teleporte dentro do mapa (2004[40]) nunca alcançou arenas não carregadas: sempre largava o
    jogador num ponto fixo a oeste. O Warp Player é o que o jogo usa para ir a outro mapa: ele
    carrega o destino antes de colocar o jogador lá.
    Depois do loading o jogo reinicia os scripts; FLAG_WARP_DONE evita repetir o teleporte."""
    POST, NORMAL, OTHER, VAR = 1, 2, 3, 10   # rótulos válidos: 0-20; VAR+k = variante k (no máx. 4)
    ins = [
        I(2000, 2, 0),                                   # local em cada jogador
        I(1003, 1, 1, 1, 0, FLAG_DAY1_ACTIVE),           # no hub (fora da expedição): limpa a trava
        _set_flag(FLAG_WARP_DONE, 0),
        I(1003, 101, NORMAL, 0, 0, FLAG_WARP_DONE),      # trava desligada: fluxo normal
        # trava ligada = acabamos de chegar pelo Warp Player. É a minha área?
        I(3, 0, 1, 0, 0, FLAG_DAY2_STARTED), I(3, 0, 1, 1, 0, d1),
        I(3, 0, 2, 1, 0, FLAG_DAY2_STARTED), I(3, 0, 2, 1, 0, d2),
        I(0, 0, -7, 1, 1), I(0, 0, -7, 1, 2),
        I(1000, 101, POST, 1, -7),
        I(1000, 103, OTHER),
        I(1014, NORMAL),
        I(3, 0, 1, 0, 0, FLAG_DAY2_STARTED),             # grupo 1: dia 1 E esta é a área do dia 1
        I(3, 0, 1, 1, 0, d1),
        I(3, 0, 2, 1, 0, FLAG_DAY2_STARTED),             # grupo 2: dia 2 E esta é a área do dia 2
        I(3, 0, 2, 1, 0, d2),
        I(0, 0, -7, 1, 1),                               # grupo -7 = 1 OU 2
        I(0, 0, -7, 1, 2),
        I(3, 0, 0, 1, 0, FLAG_NIGHT),                    # espera a noite (círculo fechado)
        I(0, 0, 0, 1, -7),
    ]
    if delay > 0:
        ins.append(I(1, 0, 0, float(delay)))
    ins += [
        I(2004, 15, PLAYER, 1),                          # invencível durante a viagem
        _set_flag(FLAG_WARP_DONE, 1),
    ]
    if diag:
        ins += [I(2007, 4, MSG_TARGET_LOADED), I(1001, 0, 2.0)]
    if plan:
        maps = sorted(plan["target_maps"], key=lambda m: (m[2] != 0, m[2]))   # variante 00 primeiro
        for k, (bx, bz, idx) in enumerate(maps):        # qual variante do quadrado está ativa?
            ins.append(I(3, 30, -(1 + k), 60, bx, bz, idx))
            ins.append(I(1000, 101, VAR + k, 1, -(1 + k)))
        if diag:
            ins += [I(2007, 4, MSG_NO_HOP), I(1001, 0, 2.0)]   # nenhuma carregada: usa a 1ª da lista
        ins.append(I(1000, 103, VAR))
        for k, (bx, bz, idx) in enumerate(maps):
            ins += [
                I(1014, VAR + k),
                I(2003, 14, 60, bx, bz, idx, region, 0),  # Warp Player: loading + carrega o destino
                I(1001, 0, 5.0),
                I(1000, 103, POST),
            ]
    else:
        # área fora do mapa aberto (arquivo de mapa não extraído): teleporte dentro do mapa
        ins += [
            I(2004, 10, PLAYER, 0),
            I(2004, 40, PLAYER, 1, region, -1, col, 0),
            I(1001, 0, 3.0),
            I(2004, 10, PLAYER, 1),
        ]
    ins += [
        I(1014, POST),                                   # chegada (também depois do loading)
        I(1001, 0, 2.0),
        I(3, 3, 3, 1, PLAYER, region, 60.0, 1),          # jogador a até 60 m do ponto?
    ]
    if diag:
        ins += [I(1000, 1, 2, 1, 3), I(2007, 4, MSG_WARP_FAILED), I(1000, 3, 1), I(2007, 4, MSG_ARRIVED)]
    ins += [
        I(1, 0, 0, 3.0),
        I(2004, 15, PLAYER, 0),                          # fim da invencibilidade
        I(1014, OTHER),
        I(3, 0, 0, 0, 0, FLAG_NIGHT),                    # espera a noite acabar
        _set_flag(FLAG_WARP_DONE, 0),
        I(1000, 4, 1),                                   # reinicia (para a noite do dia 2)
    ]
    return ins


EV_FINAL = 1952
FINAL_GRACE_REGION = 12002800   # m12: graça antes da porta do boss final (destino do evento 90005910 do jogo)
DAY_DONE_FLAGS = [7502, 7503, 7505, 7507, 7508]  # boss dia 1, dia 1 concluído, dia 2, boss dia 2, dia 2 concluído
FLAG_DAY3_WARPED = 7521          # ligada pelo 90005910 depois do teleporte
FLAG_DAY3 = 9052                 # "dia 3": usada pelo relógio (1108) e pelos eventos do m12


FLAG_DOOR = 7523          # porta do boss final atravessada: o evento 1200 do jogo faz o Warp Player para o m12


MP_SINGLE, MP_CLIENT = 4, 1        # enum Multiplayer State do EMEDF
FINAL_BOSS_WARP = 12002310         # m12: "pontos de warp manual" 00..02 na arena do boss (evento 1200)
L_SOLO, L_CLIENT, L_WARP = 1, 2, 3


def final_event(delay, to_boss=False):
    """Pula para o dia 3.
    1. marca os dias 1 e 2 como concluídos e liga as flags do dia 3 (7521/9052, como o 90005910);
    2. teleporte com loading para o m12, na graça antes da porta (12002800).
       O teleporte dentro do mapa do 90005910 só funciona quando o jogo já carregou o m12, o que ele
       faz sozinho na noite do dia 2; pulando os dias o m12 nunca carrega (testado: tela preta).
    SOLO: Warp Player (2003[14]) - testado e funcionando.
    COOP: igual ao evento 1200 do jogo (que termina em singleplayer e usa 2003[93] em coop):
      só o HOST conta o tempo e liga as flags (sincronizadas pela rede); os clientes esperam a 9052
      chegar e então TODOS usam Warp Player With Player No, que respeita a sessão e põe cada
      jogador no seu ponto (12002800 + nº do jogador: 12002801/12002802 existem no m12).
      Com o 2003[14] cada PC carregava o m12 sozinho, na sua hora, e a sessão do Seamless se partia.
    Plano B: se não chegou ao m12, liga 7523 ("passou pela porta"); em coop o 1200 do jogo leva à arena.
    Depois do loading os scripts reiniciam; a flag 9052 faz este evento terminar logo no início."""
    dest = FINAL_BOSS_WARP if to_boss else FINAL_GRACE_REGION
    set_days = [I(2003, 69, 0, f, 1) for f in DAY_DONE_FLAGS]   # o jogo passa a considerar os dias 1 e 2 feitos
    set_day3 = [I(2003, 69, 0, FLAG_DAY3_WARPED, 1), I(2003, 69, 0, FLAG_DAY3, 1)]
    ins = [
        # sem 2000[2] (Set Network Sync State): os eventos do jogo que ligam flags de rede e teleportam
        # o grupo (1200, porta 12002010) não usam; com ele desligado a 9052 não chegou ao outro jogador
        I(1003, 1, 2, 0, 0, FLAG_DAY3),                  # já no dia 3 (depois do loading):
        I(2004, 15, PLAYER, 0),                          #   tira a invencibilidade da viagem
        I(1000, 4, 0),                                   #   e termina
        I(3, 0, 0, 1, 0, FLAG_DAY1_STARTED),             # expedição começou
        I(1003, 105, L_SOLO, MP_SINGLE),
        I(1003, 105, L_CLIENT, MP_CLIENT),
        # --- COOP, host: decide a hora para todo mundo ---
        I(1, 0, 0, float(delay)),                        # espera o pouso
        I(1003, 2, 0, 1, 0, FLAG_DAY3),
        I(2004, 15, PLAYER, 1),
        *set_days, *set_day3,                            # 9052 pela rede = sinal para os clientes
        I(1000, 103, L_WARP),
        # --- COOP, cliente: sinal do host OU o próprio relógio (+5 s) ---
        # o 2003[93] espera TODOS chamarem (o host ficou no loading infinito quando o cliente não chamou)
        I(1014, L_CLIENT),
        I(3, 0, -1, 1, 0, FLAG_DAY3),
        I(1, 0, -1, float(delay) + 5.0),
        I(0, 0, 0, 1, -1),
        I(2004, 15, PLAYER, 1),
        I(1001, 0, 1.0),                                 # deixa as outras flags do host chegarem
        *set_days, *set_day3,                            # garante o mesmo estado se a rede falhou
        # --- COOP, todos juntos ---
        I(1014, L_WARP),
        I(2003, 68, 0, -1.0, 1),                         # Change Weather (como o 90005910)
        I(2003, 93, 12, 0, 0, 0, dest),                  # Warp Player With Player No (como o 1200)
        I(1001, 0, 10.0),
        I(1003, 7, 2, 1, 12, 0, 0, 0),                   # já está no m12: não precisa do plano B
        I(2003, 69, 0, FLAG_DOOR, 1),                    # plano B -> evento 1200 do jogo (só age em coop)
        I(1001, 0, 10.0),
        I(2004, 15, PLAYER, 0),
        I(1000, 4, 0),
        # --- SOLO (testado) ---
        I(1014, L_SOLO),
        I(1, 0, 0, float(delay)),
        I(1003, 2, 0, 1, 0, FLAG_DAY3),
        I(2004, 15, PLAYER, 1),                          # invencível durante a transição
        *set_days,
        I(2003, 68, 0, -1.0, 1),
        I(2003, 69, 0, FLAG_DAY3_WARPED, 1),
        I(2003, 66, 0, FLAG_DAY3, 1),
        I(2003, 14, 12, 0, 0, 0, dest, 0),               # Warp Player: m12 (o 1200 do jogo não age em solo)
        I(1001, 0, 10.0),
        I(2004, 15, PLAYER, 0),
    ]
    return ins


def buff_event(speffect):
    return [
        I(2000, 2, 0),
        I(3, 0, 0, 1, 0, FLAG_DAY1_STARTED),             # só na expedição
        I(4, 5, 0, PLAYER, speffect, 0, 0, 1.0),         # IF jogador NÃO tem o efeito
        I(2004, 8, PLAYER, speffect),                    # Set SpEffect
        I(1, 0, 0, 1.0),
        I(1000, 4, 1),                                   # reinicia: reaplica se sumir (ex.: ao morrer)
    ]


EV_TOKEN = 1991          # troca ficha de arma -> arma (um evento, um INIT por ficha)
ITEM_GOODS = 3


def token_event(drop_entity):
    """Parâmetros: X0 = ficha (EquipParamGoods), X4 = flag da arma (eventFlagId da linha do grupo da
    ItemTableParam). Só troca no m12 (onde fica o personagem que solta o tesouro): fora dele a ficha
    fica guardada. Roda localmente, como o 90035088 do jogo (2000[2] 0 + Force Character Treasure)."""
    ins = [
        I(2000, 2, 0),
        I(3, 4, 1, ITEM_GOODS, 0, 1),      # grupo 1: jogador TEM a ficha (id via X0)
        I(3, 8, 1, 1, 12, 0, 0, 0),        # grupo 1: E está no m12
        I(0, 0, 0, 1, 1),                  # espera o grupo 1
        I(2003, 24, ITEM_GOODS, 0, 1),     # Remove Item From Player: 1 ficha (id via X0)
        # (v1.12 levava o personagem até o jogador com 2004[42], mas ele é o mesmo que tem a conversa
        #  da loja (TalkId 800001200 no MSB): o "Comprar" passou a seguir o jogador. Não mover.)
        # Coop: o tesouro só sai na máquina que controla o personagem (no coop, o host). Igual ao 90035088
        # e ao 90035202 do jogo: quem vai soltar toma o controle (Set Network Update Authority 8192),
        # solta e devolve (autoridade 0). Assim cada jogador solta a própria recompensa.
        I(2004, 28, drop_entity, 8192),
        I(1001, 0, 0.5),                   # dá tempo do controle chegar pela rede
        _set_flag(0, 1),                   # liga a flag da arma (X4): só a linha dela vale no grupo
        I(2004, 37, drop_entity),          # Force Character Treasure: a arma cai ao lado do personagem
        I(1001, 0, 1.0),
        _set_flag(0, 0),                   # desliga: o lote volta a não dar nada
        I(2004, 28, drop_entity, 0),       # devolve o controle (como o 90035088)
        I(1000, 4, 1),                     # reinicia: troca a próxima ficha
    ]
    # (instrução, byte de destino, byte de origem nos argumentos do INIT, tamanho, nº do parâmetro)
    params = [struct.pack("<qqqii", 1, 4, 0, 4, 1),
              struct.pack("<qqqii", 4, 4, 0, 4, 1),
              struct.pack("<qqqii", 7, 4, 4, 4, 2),
              struct.pack("<qqqii", 10, 4, 4, 4, 2)]
    return ins, params


def token_init(slot, token, flag):
    """2000[00] Initialize Event(slot, EV_TOKEN, ficha, flag)."""
    return [2000, 0, struct.pack("<iIii", slot, EV_TOKEN, token, flag), -1]


def add_features(model, flask_extra, warp, buffs, log, final=None, tokens=None):
    """Adiciona os eventos ao modelo do common.emevd. warp = (áreas, atraso, iterações) ou None."""
    from emevd_write import Ev
    used = {e.id for e in model.events}
    ev0 = model.event(0)
    new = []
    if flask_extra > 0:
        new.append((EV_FLASK, flask_event(flask_extra)))
        log(f"frascos: +{flask_extra} cargas no início da expedição (evento {EV_FLASK})")
    if warp:
        areas, delay, iterations, diag = warp
        for k, (d1, d2, region, col, plan) in enumerate(areas):
            eid = EV_AREA_BASE + k
            new.append((eid, area_warp_event(d1, d2, region, col, plan, delay, iterations, diag)))
            how = (f"Warp Player para o quadrado {plan['target_tile']} (variantes {[m[2] for m in plan['target_maps']]})"
                   if plan else "direto (fora do mapa aberto)")
            log(f"teleporte: área flags {d1}/{d2} -> região {region}, {how} (evento {eid})")
    if final is not None:
        new.append((EV_FINAL, final_event(*final)))
        log(f"boss final: pula para o dia 3 {final[0]:g}s depois do início da expedição, destino {'porta do boss' if final[1] else 'graça antes da porta'} (evento {EV_FINAL})")
    if len(buffs) > MAX_BUFFS:
        raise ValueError(f"no máximo {MAX_BUFFS} efeitos em [buffs]")
    for k, (sp, label) in enumerate(buffs):
        new.append((EV_BUFF_BASE + k, buff_event(sp)))
        log(f"buff: SpEffect {sp} ({label}) (evento {EV_BUFF_BASE + k})")
    n_inits = 0
    for eid, instrs in new:
        if eid in used:
            raise RuntimeError(f"evento {eid} já existe no common.emevd")
        ev = Ev(eid)
        ev.instrs = instrs
        model.events.append(ev)
        ev0.instrs.append(init_event(eid))
        n_inits += 1
    if tokens:
        if EV_TOKEN in used:
            raise RuntimeError(f"evento {EV_TOKEN} já existe no common.emevd")
        ev = Ev(EV_TOKEN)
        import shop
        ev.instrs, ev.params = token_event(shop.DROP_ENTITY)
        model.events.append(ev)
        for slot, (token, flag, *_rest) in enumerate(tokens):
            ev0.instrs.append(token_init(slot, token, flag))
        n_inits += len(tokens)
        log(f"loja: {len(tokens)} fichas viram arma no chão no m12 (evento {EV_TOKEN}, um INIT por ficha, "
            f"tesouro da entidade {shop.DROP_ENTITY})")
        new.append((EV_TOKEN, None))
    return len(new), n_inits
