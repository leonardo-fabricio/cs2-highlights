"""Regras de detecção e pontuação de highlights. Não depende do parser de demo."""
from __future__ import annotations

from dataclasses import dataclass, field

TICKRATE = 64

# ---- Ajuste aqui o que você considera um bom lance ----
PONTOS_KILLS = {1: 5, 2: 20, 3: 50, 4: 85, 5: 130}
PONTOS_CLUTCH = {1: 15, 2: 40, 3: 70, 4: 100, 5: 140}
PONTOS_HEADSHOT = 2
PONTOS_NOSCOPE = 20
PONTOS_WALLBANG = 12
PONTOS_SMOKE = 10
PONTOS_CEGO = 12
PONTOS_NO_AR = 12
PONTOS_FACA = 40
PONTOS_ZEUS = 20
PONTOS_KILL_RAPIDA = 6  # por kill feita até JANELA_RAPIDA depois da anterior
JANELA_RAPIDA = 3.0

# Corte dos clipes, em segundos
ANTES = 5.0
DEPOIS = 3.0


@dataclass
class Kill:
    tick: int
    atacante: str  # steamid, "" se não houver
    vitima: str
    arma: str = ""
    headshot: bool = False
    noscope: bool = False
    wallbang: bool = False
    smoke: bool = False
    cego: bool = False
    no_ar: bool = False


@dataclass
class Round:
    numero: int
    inicio: int  # fim do freeze time
    fim: int  # round_end
    vencedor: int | None  # 2 = T, 3 = CT
    times: dict[str, int]  # steamid -> time neste round
    kills: list[Kill] = field(default_factory=list)  # todas as mortes
    defusou: str = ""  # steamid de quem defusou


@dataclass
class Highlight:
    round: int
    pontos: int
    motivos: list[str]
    kills: list[Kill]
    trechos: list[tuple[int, int]]  # ticks (início, fim) a gravar


def achar_clutch(r: Round, jogador: str) -> tuple[int, int] | None:
    """(tick em que ficou sozinho, inimigos vivos) se ele venceu um 1vN jogando."""
    time = r.times.get(jogador)
    if time is None or r.vencedor != time:
        return None
    vivos = dict(r.times)
    for k in sorted(r.kills, key=lambda k: k.tick):
        if k.tick > r.fim:
            break
        vivos.pop(k.vitima, None)
        if jogador not in vivos:
            return None
        inimigos = sum(t != time for t in vivos.values())
        if inimigos and sum(t == time for t in vivos.values()) == 1:
            matou = any(
                x.atacante == jogador and k.tick < x.tick <= r.fim for x in r.kills
            )
            # Só esperar a bomba explodir escondido não é highlight.
            return (k.tick, inimigos) if matou or r.defusou == jogador else None
    return None


def montar_trechos(ticks: list[int], inicio_min: int) -> list[tuple[int, int]]:
    """Uma janela por kill, juntando as que se sobrepõem."""
    trechos: list[tuple[int, int]] = []
    for t in sorted(ticks):
        a = max(inicio_min, t - int(ANTES * TICKRATE))
        b = t + int(DEPOIS * TICKRATE)
        if trechos and a <= trechos[-1][1]:
            trechos[-1] = (trechos[-1][0], b)
        else:
            trechos.append((a, b))
    return trechos


def avaliar_round(r: Round, jogador: str) -> Highlight | None:
    time = r.times.get(jogador)
    kills = sorted(
        (
            k
            for k in r.kills
            if k.atacante == jogador
            and k.vitima in r.times
            and r.times[k.vitima] != time  # exclui teamkill e suicídio
        ),
        key=lambda k: k.tick,
    )
    clutch = achar_clutch(r, jogador)
    if time is None or (not kills and not clutch):
        return None

    pontos = 0
    motivos = []
    if kills:
        n = min(len(kills), 5)
        pontos += PONTOS_KILLS[n]
        motivos.append("ACE" if n == 5 else f"{n}K")
    if clutch:
        n = min(clutch[1], 5)
        pontos += PONTOS_CLUTCH[n]
        motivos.append(f"clutch 1v{n}")

    faca = lambda k: "knife" in k.arma or k.arma == "bayonet"
    for nome, valor, teste in (
        ("headshot", PONTOS_HEADSHOT, lambda k: k.headshot),
        ("noscope", PONTOS_NOSCOPE, lambda k: k.noscope),
        ("wallbang", PONTOS_WALLBANG, lambda k: k.wallbang),
        ("através da smoke", PONTOS_SMOKE, lambda k: k.smoke),
        ("cego", PONTOS_CEGO, lambda k: k.cego),
        ("no ar", PONTOS_NO_AR, lambda k: k.no_ar),
        ("faca", PONTOS_FACA, faca),
        ("zeus", PONTOS_ZEUS, lambda k: k.arma == "taser"),
    ):
        qtd = sum(map(teste, kills))
        if qtd:
            pontos += valor * qtd
            motivos.append(f"{qtd}x {nome}" if qtd > 1 else nome)

    rapidas = sum(
        b.tick - a.tick <= JANELA_RAPIDA * TICKRATE for a, b in zip(kills, kills[1:])
    )
    if rapidas:
        pontos += PONTOS_KILL_RAPIDA * rapidas
        motivos.append("kills rápidas")

    momentos = [k.tick for k in kills]
    if clutch:
        momentos.append(r.fim)  # mostra a conclusão do clutch
    return Highlight(r.numero, pontos, motivos, kills, montar_trechos(momentos, r.inicio))


def detectar(rounds: list[Round], jogador: str, minimo: int = 25) -> list[Highlight]:
    achados = (avaliar_round(r, jogador) for r in rounds)
    return sorted(
        (h for h in achados if h and h.pontos >= minimo),
        key=lambda h: (-h.pontos, h.round),
    )
