"""Faz a versão vertical (1080x1920, TikTok/Shorts) do highlights.mp4 criado pelo gravar.py."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from gravar import VIDEOS, ffmpeg

# Killfeed no vídeo original de 1920x1080: largura, altura, x, y
KILLFEED = (580, 150, 1340, 64)
KILLFEED_LARGURA = 960  # no vídeo vertical
KILLFEED_Y = 390  # abaixo do placar
KILLFEED_SEGUNDOS = 3.0


def janelas_das_kills(lances: list[dict], tickrate: int) -> list[tuple[float, float]]:
    """Quando mostrar o killfeed, em segundos do vídeo completo."""
    janelas: list[tuple[float, float]] = []
    passado = 0.0
    for lance in lances:
        for inicio, fim in lance["trechos"]:
            duracao = (fim - inicio) / tickrate
            for k in lance["kills"]:
                if inicio <= k["tick"] <= fim:
                    a = passado + (k["tick"] - inicio) / tickrate
                    b = min(a + KILLFEED_SEGUNDOS, passado + duracao)
                    if janelas and a <= janelas[-1][1]:
                        janelas[-1] = (janelas[-1][0], b)
                    else:
                        janelas.append((a, b))
            passado += duracao
    return janelas


def converter(origem: Path, destino: Path, janelas: list[tuple[float, float]]) -> None:
    l, a, x, y = KILLFEED
    altura = round(a * KILLFEED_LARGURA / l / 2) * 2
    # Tudo relativo a 1080p, para aceitar gravações em outra resolução.
    filtro = (
        "[0:v]scale=1920:1080,split[jogo][feed];"
        "[jogo]crop=608:1080,scale=1080:1920:flags=lanczos,unsharp=5:5:0.5[fundo];"
        f"[feed]crop={l}:{a}:{x}:{y},scale={KILLFEED_LARGURA}:{altura}:flags=lanczos[feed2];"
        # Máscara de bordas suaves, para o killfeed não parecer um retângulo colado.
        f"color=black:s={KILLFEED_LARGURA}x{altura}:r=60,format=gray,"
        f"drawbox=x=14:y=14:w={KILLFEED_LARGURA - 28}:h={altura - 28}:color=white:t=fill,"
        "boxblur=7:2[mascara];[feed2][mascara]alphamerge[kills];"
        f"[fundo][kills]overlay=(W-w)/2:{KILLFEED_Y}:shortest=1:enable='"
        + ("+".join(f"between(t,{i:.3f},{f:.3f})" for i, f in janelas) or "0")
        + "',setsar=1,format=yuv420p[v]"
    )
    ffmpeg("-i", origem, "-filter_complex", filtro, "-map", "[v]", "-map", "0:a",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "16M",
           "-bufsize", "32M", "-c:a", "copy", "-movflags", "+faststart", destino)


def fazer_vertical(pasta: Path) -> Path:
    dados = json.loads((pasta / "highlights.json").read_text(encoding="utf-8"))
    destino = pasta / "highlights-vertical.mp4"
    janelas = janelas_das_kills(dados["highlights"], dados["tickrate"])
    converter(pasta / "highlights.mp4", destino, janelas)
    return destino


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pasta", nargs="?", type=Path, help="pasta da partida em videos/ (padrão: a mais recente)")
    args = ap.parse_args()
    gravadas = sorted(VIDEOS.glob("*/highlights.json"), key=lambda p: p.stat().st_mtime)
    pasta = args.pasta or (gravadas[-1].parent if gravadas else None)
    if not pasta or not all((pasta / n).is_file() for n in ("highlights.json", "highlights.mp4")):
        ap.error("nenhum vídeo encontrado; rode o gravar.py antes")
    print("Convertendo...")
    print(f"Pronto: {fazer_vertical(pasta)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as erro:
        sys.exit(f"Erro: {erro}")
