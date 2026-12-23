# Nightreign Boss Rush (v0.3: teleporte, frascos e buffs)

Mod de `regulation.bin` para ELDEN RING NIGHTREIGN (regulation 1.03.5, versão 10350000) que corta
a exploração e leva você rápido aos bosses. Ele só altera params e não troca nenhum código.
Por isso funciona junto com o **Seamless Co-op**.

## O que ele muda

| Área | Original | No mod (padrão) |
|---|---|---|
| Círculo 1 (relógio do jogo) | 12:30 → 16:09 | 07:15 → 07:25 |
| Círculo 2 | 20:24 → 00:00 | 07:26 → 07:40 |
| Dano da tempestade/chuva | 2–3% + 15–45 de vida por segundo, aumentando | **zero** |
| Atributos | sobem do nível 1 ao 15 | todos os 10 personagens já começam com os atributos do nível 15 |
| Nível inicial | 1 | 15 |
| Runas iniciais | 0 | 500.000 |

O dia começa por volta das 07:00 e o relógio anda cerca de 1,2 minuto de jogo por segundo real.
Com os valores padrão, os dois círculos fecham em uns **30 segundos** depois que você aterrissa.
A lista exata de valores alterados está em `output/alteracoes.txt`.

## Etapa 2: boss na hora certa (scripts de evento + me3)

No primeiro teste os círculos fecharam, mas o boss não veio. O motivo está nos scripts de evento:
o `common.emevd` (evento 1107) só liga a flag da noite (7515) quando o **relógio da área chega a 23:59**.
O mod agora remapeia **todos** os horários do relógio da área nos scripts (`common`, `common_func`,
`m30_30`, `m49_29`, `m49_42`, 100 instruções ao todo) com a mesma escala dos círculos:

| Original | No mod (padrão) |
|---|---|
| 23:59 (noite / boss) | 07:39:56 |
| 23:00 (aviso do fim do dia) | 07:36:07 |
| 20:24 (círculo 2) | 07:26 |
| 16:09 (fim do círculo 1) | 07:25 |
| 12:30 (círculo 1) | 07:15 |

Os detalhes estão no fim de `output/alteracoes.txt`. Só os bytes desses horários mudam; o resto dos scripts é idêntico.

**Para carregar os scripts é preciso o me3 (ModEngine 3).** O jogo só aceita `regulation.bin` solto
na pasta; os scripts de evento ele só lê de um carregador de mods.

1. Instale o me3: <https://github.com/garyttierney/me3/releases> (`me3_installer.exe`).
2. Rode **`jogar.bat`**. Ele abre o jogo com o perfil `output/nightreign-bossrush.me3`, que carrega
   o Seamless Co-op (`nrsc.dll`, com `load_early = true`) e a pasta `output/mod/` (scripts + regulation.bin).
   - Não abra pelo `nrsc_launcher.exe` nesse caso: quem carrega o Seamless é o me3.
   - O caminho do `nrsc.dll` vem de `[jogo] pasta` no `config.ini`. Para o seu amigo, ele ajusta
     essa linha no `.me3` (ou no config e roda `build.bat`).
3. Os dois jogadores precisam da mesma pasta `output/mod/`.

Sem o me3 continua valendo só a etapa 1 (`instalar.bat` + `nrsc_launcher.exe`): círculos rápidos,
mas o boss só à meia-noite do relógio.

## Etapa 3: teleporte para o boss, frascos e buffs

Também precisa do me3. São eventos **novos** acrescentados ao `common.emevd`. Os eventos originais
do jogo ficam intactos (o build confere isso), e o evento 0 só ganha as linhas que ligam os novos.
Cada jogador roda os eventos no próprio personagem, então funciona em coop.

| Opção (`config.ini`) | O que faz |
|---|---|
| `[teleporte] ativar = sim` | Quando o círculo termina de fechar (flag da noite 7515), a tela escurece e você é levado ao ponto onde o boss da noite aparece (região "Night Boss Attach" da área sorteada). Vale para o dia 1 e o dia 2. |
| `[teleporte] atraso_segundos` | Espera antes do teleporte (0 = na hora). |
| `[frascos] extras = 3` | Cargas somadas ao frasco no início da expedição (3 do jogo + 3 = 6). Se não der 6, ajuste. |
| `[buffs] passivas / permanentes / speffects` | Efeitos mantidos no personagem a expedição toda (reaplicados se sumirem, por exemplo ao morrer). |

**Catálogo:** a pasta `catalogo/` traz os IDs com nome em português e inglês, tirados dos textos do jogo:
`itens.txt` (para `[itens_iniciais]`), `armas.txt` (para `[armas_extra]`), `passivas.txt` e
`buffs_permanentes.txt` (para `[buffs]`). Abra, procure com Ctrl+F e copie o número.

Exemplo de `[buffs]`:

```
[buffs]
passivas    = 11001              ; Frasco também cura aliados
permanentes = 8000000, 8100000   ; PV máximos aumentados, Poder de ataque físico melhorado
```

Ainda não testado em jogo:
- **Pular para o boss final (`[boss_final]`, padrão):** 20 s depois do início da expedição, o mod liga as flags
  de progresso dos dias 1 e 2 (7502, 7503, 7505, 7507, 7508) e as do dia 3 (7521, 9052) e faz um Warp Player (com loading)
  para o mapa do boss final (m12), na graça antes da porta (região 12002800).
  O teleporte do portal do jogo (90005910) não serve: ele só funciona quando o jogo já carregou o m12, o que
  acontece sozinho na noite do dia 2. Pulando os dias, o m12 nunca carrega e a tela fica preta.
  Plano B: se 10 s depois você não estiver no m12, liga a flag 7523 ("passou pela porta") e o evento 1200 do jogo leva você.
  `destino = boss` pula direto para o plano B (vai para a luta sem parar na graça).
- **Teleporte para o boss da noite (`[teleporte]`, desligado):** nenhuma das 7 versões funcionou. O teleporte dentro do mapa
  sempre largava o jogador num ponto fixo a oeste, e o Warp Player recarregava a expedição inteira.
- **Modo diagnóstico** (`[teleporte] diagnostico = sim`), mensagens:
  | Mensagem | Significa |
  |---|---|
  | "Um rico aroma flutua de algum lugar" | vai fazer o teleporte de mapa (loading) |
  | "Totalmente bloqueado" | nenhuma variante do quadrado do boss estava carregada; usou a primeira |
  | "Abre apenas para aqueles que possuem mérito" | depois do loading, você está a até 60 m do ponto do boss |
  | "...porta pesada se abrindo ressoa" | depois do loading, você NÃO está perto do ponto do boss |
- **Quantidade base de frascos:** o jogo não guarda esse número num param, então `extras` soma em cima do que ele der.
- **Passivas com condição** (ex.: "ao usar habilidade") só ativam quando a condição acontece, e as
  marcadas com [Nome] só funcionam naquele personagem.

## Instalar

1. Rode **`instalar.bat`**. Ele faz backup do original (`regulation.bin.original`) e copia o mod.
   - Se a pasta do jogo não for encontrada, ele pede o caminho.
   - Para o seu amigo: mande `output/regulation.bin` e `instalar.bat`. **Os dois precisam ter exatamente o mesmo arquivo.**
2. Abra o jogo pelo **`nrsc_launcher.exe`** (Seamless Co-op). Não jogue online oficial com mod.
3. Para remover: **`desinstalar.bat`**.

## Roteiro de teste (primeira vez)

Teste solo primeiro, com a variante A (`output/regulation.bin`, que é a mesma de `variantes/A_completo`).

1. **O jogo abre e chega na Mesa Redonda?** Se não abrir, teste `variantes/Z_controle_sem_mudancas`
   (arquivo reempacotado SEM nenhuma mudança).
   - Z abre e A não abre: o problema está numa das edições. Teste B, C e D para descobrir qual.
   - Z também não abre: o problema está no empacotamento. Me avise.
2. **Na expedição:** o círculo começa a fechar uns 10–15 s depois de aterrissar?
3. **O boss da noite aparece logo** (~30 s) ou só depois de ~13 min (meia-noite no relógio)?
   Essa é a principal incerteza (veja "Limitações").
4. **A tempestade não tira vida?**
5. **Personagem:** vida e dano altos logo de cara, nível 15 e 500 mil runas?
6. Depois, teste em coop pelo Seamless.

Para trocar de variante, copie o `regulation.bin` da pasta da variante para a pasta do jogo
(ou para `output/` e rode `instalar.bat`).

| Variante | Conteúdo |
|---|---|
| `A_completo` | tudo ligado (padrão) |
| `B_nivel_original` | atributos de nível 15, mas o nível mostrado continua 1 (para o caso de a A dar problema com nível/runas) |
| `C_so_dias_e_tempestade` | só os dias rápidos e a tempestade sem dano |
| `D_so_personagem` | dias normais, só o personagem forte |
| `Z_controle_sem_mudancas` | nenhuma mudança (teste de controle) |

## Personalizar

Edite **`config.ini`** e rode **`build.bat`**. Ele gera `output/regulation.bin` e confere tudo
automaticamente. Dá para mudar:

- os horários dos círculos (por exemplo, deixar uns 2 minutos para pegar itens: `circulo1_inicio = 09:30`, `circulo1_fim = 10:00`, e o círculo 2 depois disso);
- tempestade com ou sem dano;
- atributos de nível 15, nível inicial e runas;
- armas extras por personagem (por ID) e até 10 itens iniciais (por ID).

O build precisa de Python 3 com `pycryptodome` (`pip install pycryptodome`); neste PC já está instalado.

## Limitações conhecidas (etapa 1)

- **Teleporte:** feito na etapa 3 (para a arena do boss quando o círculo fecha).
- **Quando o boss aparece:** confirmado que é pelo relógio (23:59). Resolvido na etapa 2, que precisa do me3.
  Ainda não testado em jogo: se depois do boss do Dia 1 o Dia 2 não começar direito, desligue
  `remapear_relogio` e me avise.
- **Passivas de armas** não vão na arma em si (as armas com passivas são "custom weapons",
  `EquipParamCustomWeapon`), mas os mesmos efeitos podem ser aplicados direto no personagem por `[buffs] passivas`.
- **Atualização do jogo:** quando o Nightreign atualizar, apague `regulation.bin.original`, rode
  `atualizar_base.bat` com o novo `regulation.bin` original e depois `build.bat`.

## Estrutura

```
config.ini            suas opções
build.bat             gera o mod a partir do config.ini (com verificação)
instalar.bat          instala no jogo (com backup)
desinstalar.bat       restaura o original
atualizar_base.bat    prepara a base depois de uma atualização do jogo (params + scripts de evento)
jogar.bat             abre o jogo pelo me3 (Seamless + mod completo)
output/               regulation.bin pronto + alteracoes.txt
variantes/            variantes de teste (A, B, C, D, Z)
scripts/              build_mod.py, prepare_base.py, show.py (params)
                      bhd_extract.py (lê os .bhd/.bdt, só leitura), dcx.py (Oodle do jogo),
                      emevd.py (leitor de EMEVD), emevd_patch.py (remapeia o relógio),
                      emevd_write.py (regrava EMEVD; ida e volta idêntica nos 196 arquivos),
                      emevd_features.py (eventos novos), fmg.py + catalog.py (nomes -> catalogo/)
catalogo/             IDs com nomes em português para o config.ini
tools/ref/            chaves públicas e dicionário do UXM, definições EMEDF do DarkScript3
original/             cópia do regulation.bin original
tools/witchy/         WitchyBND 3.0.0.1
work/                 arquivos intermediários (work/clean = params originais em XML)
```

## Nota técnica

O WitchyBND 3.0.0.1 reempacota o `regulation.bin` do Nightreign com a chave AES do **Elden Ring**,
e o jogo não aceitaria esse arquivo. O `build_mod.py` corrige isso: recriptografa com a chave do
Nightreign, com IV zerado e preenchimento com zeros, igual ao original. Recriptografar o arquivo
original por esse caminho reproduz os mesmos bytes. Na variante Z, o conteúdo descompactado é
idêntico ao original.

Também existe um mod de Boss Rush pronto no Nexus (mod 449, com menu para escolher o boss e
personagem resetado para nível 2), caso você queira comparar.
