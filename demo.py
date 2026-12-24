"""Lê um arquivo .dem do CS2 e o transforma em rounds."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from demoparser2 import DemoParser

from highlights import Kill, Round


@dataclass
class Partida:
    mapa: str
    jogadores: dict[str, str]  # steamid -> nick
    rounds: list[Round]


def _evento(parser: DemoParser, nome: str) -> pd.DataFrame:
    """Evento sem warmup. O parser devolve lista vazia se ele não ocorreu."""
    df = parser.parse_event(nome, other=["total_rounds_played", "is_warmup_period"])
    if not isinstance(df, pd.DataFrame) or df.empty:
        return pd.DataFrame()
    return df[~df["is_warmup_period"].astype(bool)].sort_values("tick")


def _id(valor) -> str:
    return "" if pd.isna(valor) else str(valor)


def carregar(caminho: Path) -> Partida:
    parser = DemoParser(str(caminho))
    info = parser.parse_player_info()
    jogadores = {str(s): n for s, n in zip(info["steamid"], info["name"])}

    fins = _evento(parser, "round_end")
    comecos = _evento(parser, "round_start")
    freezes = _evento(parser, "round_freeze_end")
    if fins.empty or comecos.empty or freezes.empty:
        raise ValueError("a demo não tem nenhum round completo")
    # Se a partida foi reiniciada, o mesmo número aparece de novo: vale o último.
    fins = fins.drop_duplicates("total_rounds_played", keep="last")

    def ultimo_antes(ticks: list[int], tick: int) -> int:
        return ticks[max(bisect_right(ticks, tick) - 1, 0)]

    ticks_comeco = comecos["tick"].tolist()
    ticks_freeze = freezes["tick"].tolist()
    inicios = {int(f.tick): ultimo_antes(ticks_freeze, f.tick) for f in fins.itertuples()}

    estado = parser.parse_ticks(["team_num", "is_alive"], ticks=sorted(set(inicios.values())))
    estado = estado[estado["team_num"].isin([2, 3]) & estado["is_alive"].astype(bool)]
    times: dict[int, dict[str, int]] = {}
    for linha in estado.itertuples():
        times.setdefault(linha.tick, {})[str(linha.steamid)] = int(linha.team_num)

    rounds, limites = [], []
    for f in fins.itertuples():
        inicio = inicios[int(f.tick)]
        limites.append(ultimo_antes(ticks_comeco, f.tick))
        rounds.append(
            Round(
                numero=int(f.total_rounds_played),
                inicio=inicio,
                fim=int(f.tick),
                vencedor={"T": 2, "CT": 3}.get(f.winner),
                times=times.get(inicio, {}),
            )
        )

    def round_do_tick(tick: int) -> Round | None:
        i = bisect_right(limites, tick) - 1
        return rounds[i] if i >= 0 else None

    for m in _evento(parser, "player_death").itertuples():
        if r := round_do_tick(m.tick):
            r.kills.append(
                Kill(
                    tick=int(m.tick),
                    atacante=_id(m.attacker_steamid),
                    vitima=_id(m.user_steamid),
                    arma=m.weapon,
                    headshot=bool(m.headshot),
                    noscope=bool(m.noscope),
                    wallbang=m.penetrated > 0,
                    smoke=bool(m.thrusmoke),
                    cego=bool(m.attackerblind),
                    no_ar=bool(m.attackerinair),
                )
            )
    for d in _evento(parser, "bomb_defused").itertuples():
        if r := round_do_tick(d.tick):
            r.defusou = _id(d.user_steamid)

    return Partida(parser.parse_header()["map_name"], jogadores, rounds)
