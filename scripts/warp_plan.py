"""
Planejamento do teleporte em saltos (v4: guiado por "IF Map Loaded").

O jogo só mantém carregados os quadrados do mapa (256 m) perto do jogador; teleportar direto para
a arena do boss falha se ela estiver longe. Não há instrução para carregar uma área sob demanda
(só o teleporte de mapa, que recarrega tudo), então o evento usa "IF Map Loaded":
  1. se o quadrado do boss está carregado -> teleporte final;
  2. senão, salta para o ponto de passagem CARREGADO mais perto do boss (lista ordenada por distância);
     chegar lá faz o jogo carregar os quadrados seguintes;
  3. repete até ITERATIONS vezes.
(A v3 descobria o quadrado do jogador com "Player In Map" e, no jogo, saltou para o lado errado.
A causa exata não foi confirmada; a v4 não depende de saber onde o jogador está.)
"""
import math

ITERATIONS = 3   # cada rodada usa 2 grupos de condição OU próprios (-1..-6)
TILE = 256.0


def _world(tile, x, z):
    return tile[0] * TILE + x, tile[1] * TILE + z


def waypoints(tiles):
    """[(bx, bz, idx, eid, wx, wz)] um ponto por mapa (quadrado+variante), de preferência 'attach' perto do centro."""
    out = []
    for t, variants in sorted(tiles.items()):
        for idx in sorted(variants):
            regs = variants[idx]
            cand = [(math.hypot(x, z), e) for e, (x, y, z, n) in regs.items()]
            att = [(d, e) for d, e in cand if "アタッチ" in regs[e][3]]
            if att or cand:
                e = min(att or cand)[1]
                x, y, z, n = regs[e]
                out.append((t[0], t[1], idx, e) + _world(t, x, z))
    return out


def plan(tiles, region):
    """None se a região não está no mapa aberto; senão os mapas onde ela existe e a ordem dos saltos."""
    homes = []
    for t, variants in sorted(tiles.items()):
        for idx, regs in sorted(variants.items()):
            if region in regs:
                homes.append((t[0], t[1], idx, regs[region]))
    if not homes:
        return None
    bx, bz, _, (x, y, z, n) = homes[0]
    tx, tz = _world((bx, bz), x, z)
    target_maps = [(h[0], h[1], h[2]) for h in homes]
    hops = []
    for w in waypoints(tiles):
        if (w[0], w[1], w[2]) in target_maps:
            continue
        d = math.hypot(w[4] - tx, w[5] - tz)
        hops.append((d, (w[0], w[1], w[2]), w[3]))
    hops.sort()
    return {"target_tile": (bx, bz), "target_maps": target_maps,
            "hops": [(m, e) for d, m, e in hops]}
