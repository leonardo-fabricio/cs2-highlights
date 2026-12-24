"""Grava os highlights de um .json gerado pelo main.py e monta o vídeo final."""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

PROJETO = Path(__file__).parent
SAIDA = PROJETO / "saida"
VIDEOS = PROJETO / "videos"
# Fora do OneDrive e sem acento no caminho, o que o HLAE e o CS2 nem sempre aceitam.
TRABALHO = Path(os.environ["LOCALAPPDATA"]) / "cs2-highlights"
HLAE = TRABALHO / "hlae"
CS2 = Path(
    r"C:\Program Files (x86)\Steam\steamapps\common"
    r"\Counter-Strike Global Offensive\game\bin\win64\cs2.exe"
)


def achar_ffmpeg() -> Path:
    opcoes = [
        TRABALHO / "ffmpeg" / "bin" / "ffmpeg.exe",
        Path(r"C:\Program Files (x86)\HLAE FFMPEG\ffmpeg\bin\ffmpeg.exe"),
        Path(shutil.which("ffmpeg") or "ffmpeg.exe"),
    ]
    return next((p for p in opcoes if p.is_file()), opcoes[0])


FFMPEG = achar_ffmpeg()


def pids(programa: str) -> set[int]:
    saida = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {programa}", "/FO", "CSV", "/NH"],
        capture_output=True, text=True, errors="replace",
    ).stdout
    return {
        int(l[1]) for l in csv.reader(saida.splitlines())
        if len(l) > 1 and l[0].lower() == programa
    }


def comandos(fps: int) -> list[str]:
    """Comandos de console executados depois que a demo carrega."""
    return [
        "unbindall",  # teclas soltas não atrapalham; só vale na configuração separada
        "spec_show_xray 0",
        "mirv_endofmatch 0",  # sem a tela de fim de partida
        "tv_listen_voice_indices 0",  # sem a voz dos jogadores
        "tv_listen_voice_indices_h 0",
        "mirv_streams record screen enabled 1",
        f"mirv_streams record fps {fps}",
        "mirv_streams record startMovieWav 1",
        "mirv_streams settings add ffmpeg cs2hl "
        '"-c:v libx264 -preset veryfast -crf 16 -pix_fmt yuv420p '
        '{QUOTE}{AFX_OUTPUT_FILE}{QUOTE}"',
        "mirv_streams record screen settings cs2hl",
    ]


# Reaplicados antes de cada trecho, porque a interface pode voltar ao pular na demo.
LIMPAR_TELA = [
    "demo_ui_mode 0",
    "r_show_build_info 0",
    "cl_trueview_show_status 0",
    "mirv_panorama panelStyle panelId=trueview_row opacity=0",
]


def preparar(demo: Path, steamid: str, trechos: list, pasta: Path, fps: int) -> Path:
    pasta.mkdir(parents=True)
    (TRABALHO / "config" / "cfg").mkdir(parents=True, exist_ok=True)
    (HLAE / "ffmpeg" / "ffmpeg.ini").write_text(f"[Ffmpeg]\nPath={FFMPEG}\n")
    if not str(demo).isascii():
        demo = Path(shutil.copy(demo, pasta / "partida.dem"))
    config = {
        "demo": demo.as_posix(),
        "steamid": steamid,
        "trechos": trechos,
        "pasta": str(pasta),
        "comandos": comandos(fps),
        "limpar": LIMPAR_TELA,
    }
    modelo = (PROJETO / "gravador.js").read_text(encoding="utf-8")
    script = pasta / "gravador.js"
    script.write_text(
        modelo.replace("/*CONFIG*/ null", json.dumps(config)), encoding="utf-8"
    )
    return script


def rodar_cs2(script: Path, largura: int, altura: int, limite: float) -> None:
    # -insecure impede a entrada em servidores com VAC enquanto o HLAE está carregado.
    linha = (
        "-steam -insecure +sv_lan 1 -console -condebug -novid -afxDisableSteamStorage "
        f"-sw -noborder -w {largura} -h {altura} +demo_ui_mode 0 "
        f'+mirv_script_load "{script.as_posix()}"'  # aspas: o usuário pode ter espaço no nome
    )
    # Pasta de configuração separada: as configurações do jogador não são alteradas.
    ambiente = os.environ | {"USRLOCALCSGO": str(TRABALHO / "config")}
    subprocess.Popen(
        [str(HLAE / "HLAE.exe"), "-customLoader", "-noGui", "-autoStart",
         "-hookDllPath", str(HLAE / "x64" / "AfxHookSource2.dll"),
         "-programPath", str(CS2), "-cmdLine", linha],
        env=ambiente,
    )
    prazo = time.monotonic() + 90
    while not (jogo := pids("cs2.exe")):
        if time.monotonic() > prazo:
            raise ValueError("o CS2 não abriu em 90 s")
        time.sleep(1)
    prazo = time.monotonic() + limite
    while pids("cs2.exe") & jogo:
        if time.monotonic() > prazo:
            for pid in jogo:  # só o processo que este script abriu
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
            raise ValueError("a gravação passou do tempo limite; o CS2 foi fechado")
        time.sleep(1)


def ffmpeg(*args: object) -> None:
    r = subprocess.run(
        [str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", *map(str, args)],
        capture_output=True, text=True, errors="replace",
    )
    if r.returncode:
        raise ValueError(f"FFmpeg falhou: {r.stderr.strip()[-800:]}")


def duracao(arquivo: Path) -> float:
    r = subprocess.run(
        [str(FFMPEG.with_name("ffprobe.exe")), "-v", "error", "-show_entries",
         "format=duration", "-of", "csv=p=0", str(arquivo)],
        capture_output=True, text=True, errors="replace",
    )
    return float(r.stdout.strip() or 0)


def achar_takes(pasta: Path, segundos: list[float]) -> list[tuple[Path, Path]]:
    """A última tentativa de cada trecho, conferindo se tem a duração esperada."""
    takes = []
    for i, esperado in enumerate(segundos):
        tentativas = sorted(pasta.glob(f"t{i:03}-*"))
        ultima = tentativas[-1] if tentativas else pasta / "nada"
        video, audio = next(ultima.rglob("*.mp4"), None), next(ultima.rglob("*.wav"), None)
        if not video or not audio:
            raise ValueError(f"o trecho {i + 1} não foi gravado. Arquivos em {pasta}")
        if abs(duracao(video) - esperado) > 1.5:
            raise ValueError(
                f"o trecho {i + 1} tem {duracao(video):.1f}s em vez de {esperado:.1f}s. "
                f"Arquivos em {pasta}"
            )
        takes.append((video, audio))
    return takes


def juntar(takes: list[tuple[Path, Path]], destino: Path, fps: int) -> None:
    entradas, filtros, ordem = [], [], ""
    for i, (video, audio) in enumerate(takes):
        entradas += ["-i", video, "-i", audio]
        filtros.append(f"[{2*i}:v]fps={fps},setsar=1,format=yuv420p[v{i}]")
        filtros.append(f"[{2*i+1}:a]aresample=48000,aformat=channel_layouts=stereo,afade=d=0.05[a{i}]")
        ordem += f"[v{i}][a{i}]"
    filtros.append(f"{ordem}concat=n={len(takes)}:v=1:a=1[v][a]")
    ffmpeg(*entradas, "-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", destino)


def data_da_partida(demo: Path) -> date:
    """Data em que foi jogada, lida do .dem.info; sem ele, a data do arquivo da demo."""
    info = Path(f"{demo}.info")
    if info.is_file():
        # Protobuf: o campo 2 é o horário da partida, em segundos (Unix).
        dados, i = info.read_bytes()[:64], 0

        def varint() -> int:
            nonlocal i
            valor = desloca = 0
            while True:
                byte = dados[i]
                i += 1
                valor |= (byte & 0x7F) << desloca
                desloca += 7
                if byte < 0x80:
                    return valor

        try:
            while (chave := varint()) & 7 == 0:
                valor = varint()
                if chave >> 3 == 2:
                    return datetime.fromtimestamp(valor).date()
        except (IndexError, OSError, OverflowError, ValueError):
            pass
    return date.fromtimestamp(demo.stat().st_mtime)


def pasta_do_video(dados: dict, origem: str) -> Path:
    """Ex.: videos/mirage_2026-12-05. Outra partida no mesmo mapa e dia vira _2, _3..."""
    mapa = dados["mapa"].split("_", 1)[-1]
    base = f"{mapa}_{data_da_partida(Path(dados['demo'])):%Y-%m-%d}"
    n = 1
    while True:
        pasta = VIDEOS / (base if n == 1 else f"{base}_{n}")
        registro = pasta / "highlights.json"
        if not pasta.exists():
            return pasta
        if registro.is_file():
            if json.loads(registro.read_text(encoding="utf-8")).get("origem") == origem:
                return pasta
        n += 1


def montar(dados: dict, origem: str, lances: list[dict], takes: list[tuple[Path, Path]],
           destino: Path, fps: int) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    juntar(takes, destino / "highlights.mp4", fps)
    # O vertical.py usa isto para saber em que momento do vídeo está cada kill.
    (destino / "highlights.json").write_text(
        json.dumps({"origem": origem, "tickrate": dados["tickrate"], "highlights": lances}),
        encoding="utf-8",
    )


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("json", nargs="?", type=Path, help="arquivo de saida/ (padrão: o mais recente)")
    ap.add_argument("-r", "--rounds", type=int, nargs="+", help="grava só estes rounds")
    ap.add_argument("-t", "--top", type=int, help="grava só os N melhores lances")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--resolucao", default="1920x1080")
    ap.add_argument("--manter", action="store_true", help="não apaga os arquivos brutos")
    args = ap.parse_args()

    arquivo = args.json or max(SAIDA.glob("*.json"), key=lambda p: p.stat().st_mtime, default=None)
    if not arquivo or not arquivo.is_file():
        ap.error("nenhum .json encontrado; rode o main.py antes")
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    lances = [h for h in dados["highlights"] if not args.rounds or h["round"] in args.rounds]
    lances = sorted(lances[: args.top], key=lambda h: h["round"])
    if not lances:
        ap.error("nenhum lance selecionado")
    demo = Path(dados["demo"])
    for p in (demo, CS2, FFMPEG, HLAE / "HLAE.exe"):
        if not p.is_file():
            raise ValueError(f"não encontrei {p}")
    if pids("cs2.exe"):
        raise ValueError("feche o CS2 antes de gravar")
    if not pids("steam.exe"):
        raise ValueError("abra a Steam antes de gravar")

    largura, altura = map(int, args.resolucao.split("x"))
    trechos = [t for h in lances for t in h["trechos"]]
    duracoes = [(b - a) / dados["tickrate"] for a, b in trechos]
    segundos = sum(duracoes)
    pasta = TRABALHO / "gravacoes" / time.strftime("%Y%m%d-%H%M%S")
    print(f"{len(lances)} lances, {len(trechos)} trechos, {segundos:.0f}s de vídeo.")
    print("O CS2 vai abrir e fechar sozinho. Não mexa nele durante a gravação.")
    script = preparar(demo, dados["jogador"]["steamid"], trechos, pasta, args.fps)
    rodar_cs2(script, largura, altura, limite=300 + 60 * len(trechos) + 10 * segundos)

    print("Montando o vídeo...")
    destino = pasta_do_video(dados, arquivo.stem)
    montar(dados, arquivo.stem, lances, achar_takes(pasta, duracoes), destino, args.fps)
    if not args.manter:
        shutil.rmtree(pasta)
    print(f"Pronto: {destino / 'highlights.mp4'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as erro:
        sys.exit(f"Erro: {erro}")
