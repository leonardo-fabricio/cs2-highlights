"""Lista os melhores lances de um jogador em uma demo de CS2."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from demo import carregar
from highlights import TICKRATE, detectar

REPLAYS = Path(
    r"C:\Program Files (x86)\Steam\steamapps\common"
    r"\Counter-Strike Global Offensive\game\csgo\replays"
)
SAIDA = Path(__file__).parent / "saida"


def achar_jogador(busca: str, jogadores: dict[str, str]) -> str:
    if busca in jogadores:
        return busca
    alvo = busca.casefold()
    exatos = [s for s, n in jogadores.items() if n.casefold() == alvo]
    achados = exatos or [s for s, n in jogadores.items() if alvo in n.casefold()]
    if len(achados) != 1:
        problema = "mais de um jogador combina com" if achados else "ninguém combina com"
        raise ValueError(f"{problema} '{busca}'. Jogadores: {', '.join(jogadores.values())}")
    return achados[0]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("demo", nargs="?", type=Path, help="arquivo .dem (padrão: a mais recente do CS2)")
    ap.add_argument("-j", "--jogador", help="nick, parte do nick ou SteamID64")
    ap.add_argument("-m", "--minimo", type=int, default=25, help="pontuação mínima (padrão: 25)")
    args = ap.parse_args()

    caminho = args.demo
    if caminho is None:
        demos = sorted(REPLAYS.glob("*.dem"), key=lambda p: p.stat().st_mtime)
        if not demos:
            ap.error(f"nenhuma demo em {REPLAYS}; informe o caminho do arquivo")
        caminho = demos[-1]
    if not caminho.is_file():
        ap.error(f"arquivo não encontrado: {caminho}")

    print(f"Lendo {caminho.name}...")
    partida = carregar(caminho)
    if not args.jogador:
        print("Informe o jogador com -j. Nesta partida:")
        for sid, nick in partida.jogadores.items():
            print(f"  {sid}  {nick}")
        return 0

    sid = achar_jogador(args.jogador, partida.jogadores)
    lances = detectar(partida.rounds, sid, args.minimo)
    print(f"{partida.mapa}, {len(partida.rounds)} rounds, jogador {partida.jogadores[sid]}\n")
    if not lances:
        print("Nenhum highlight. Tente um --minimo menor.")
    for i, h in enumerate(lances, 1):
        duracao = sum(b - a for a, b in h.trechos) / TICKRATE
        armas = ", ".join(dict.fromkeys(k.arma for k in h.kills))
        trechos = "  ".join(f"{a}-{b}" for a, b in h.trechos)
        print(f"{i:2}. Round {h.round:<2} {h.pontos:>4} pts  {' + '.join(h.motivos)}")
        print(f"    {armas or 'sem kills'} | {duracao:.0f}s | ticks {trechos}")

    SAIDA.mkdir(exist_ok=True)
    destino = SAIDA / f"{caminho.stem}_{sid}.json"
    dados = {
        "demo": str(caminho.resolve()),
        "mapa": partida.mapa,
        "tickrate": TICKRATE,
        "jogador": {"steamid": sid, "nick": partida.jogadores[sid]},
        "highlights": [asdict(h) for h in lances],
    }
    destino.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSalvo em {destino}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as erro:
        sys.exit(f"Erro: {erro}")
