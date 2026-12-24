# CS2 Highlights

Lê uma demo (`.dem`) do CS2 e lista os melhores lances de um jogador.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

.venv\Scripts\python main.py                      # lista os jogadores da demo mais recente
.venv\Scripts\python main.py -j "nick"            # highlights da demo mais recente
.venv\Scripts\python main.py partida.dem -j nick -m 50
```

O resultado também vai para `saida/*.json`, com os ticks de cada trecho a gravar.
Os pesos da pontuação ficam no topo de `highlights.py`.

Testes: `.venv\Scripts\python -m unittest`

## Gravar os vídeos

Com a Steam aberta e o CS2 fechado:

```powershell
.venv\Scripts\python gravar.py            # grava o resultado mais recente do main.py
.venv\Scripts\python gravar.py -r 22      # só o round 22
.venv\Scripts\python gravar.py -t 3       # só os 3 melhores
```

Os vídeos vão para `videos/<mapa>_<data da partida>/`. O CS2 abre em modo `-insecure`, só para demos.
O HLAE e os arquivos temporários ficam em `%LOCALAPPDATA%\cs2-highlights`.

## Versão vertical (TikTok/Shorts)

Depois do `gravar.py`, sem precisar do CS2:

```powershell
.venv\Scripts\python vertical.py          # partida gravada mais recente
```

O resultado é o `highlights-vertical.mp4`, na mesma pasta do `highlights.mp4`.
