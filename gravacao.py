"""
gravacao.py  --  Auto_PES21

Liga e desliga a gravacao da NVIDIA conferindo o resultado na pasta de videos.

O Alt+F9 e um botao so: liga se estiver desligada, desliga se estiver ligada.
Em 22/12/2026 a gravacao ficou ligada de uma rodada interrompida, o "ligar" do
jogo seguinte desligou, e as 5 partidas foram gravadas ao contrario (so os
intervalos entre elas). Por isso aqui nada e apertado as cegas:

  - gravacao ligada = video recente na pasta que a NVIDIA ainda segura (o
    Windows recusa mudar o nome dele);
  - depois de ligar, tem que aparecer um video novo (a NVIDIA cria o arquivo
    em 1 segundo).
"""

import os
import time
from pathlib import Path

EXTENSOES_VIDEO = (".mp4", ".mkv", ".mov", ".avi")

SEGUNDOS_VIDEO_APARECER = 12    # depois do Alt+F9 de ligar
SEGUNDOS_VIDEO_FECHAR   = 30    # depois do Alt+F9 de desligar
SEGUNDOS_VIDEO_RECENTE  = 300   # gravando, a data do arquivo anda junto; um
                                # video velho aberto em outro programa nao conta
TENTATIVAS_LIGAR        = 3


def listar_videos(pasta: Path) -> set:
    """Os videos da raiz da pasta (a NVIDIA grava ali). Subpasta fica de fora:
    o editor dos gols da rodada cria .mp4 em Enviados/ e um deles podia
    passar por "video novo" da partida. Set porque so importa QUAIS existem."""
    return {
        c for c in Path(pasta).iterdir()
        if c.is_file() and c.suffix.lower() in EXTENSOES_VIDEO
    }


def em_uso(video: Path) -> bool:
    """Algum programa ainda segura o arquivo? (mudar o nome para o mesmo nome)"""
    try:
        os.rename(video, video)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def video_gravando(pasta: Path):
    """O video que a NVIDIA esta gravando agora, ou None."""
    recentes = []
    for video in listar_videos(pasta):
        try:
            data = video.stat().st_mtime
        except OSError:
            continue
        if time.time() - data < SEGUNDOS_VIDEO_RECENTE and em_uso(video):
            recentes.append((data, video))
    return max(recentes)[1] if recentes else None


def _alternar() -> None:
    import teclado   # so aqui: o painel importa este modulo sem precisar de teclas
    teclado.alternar_gravacao()


def _esperar(condicao, segundos: float):
    limite = time.time() + segundos
    while True:
        valor = condicao()
        if valor or time.time() > limite:
            return valor
        time.sleep(0.5)


def desligar_se_ligada(pasta: Path, avisar=print) -> bool:
    """Se tiver gravacao ligada, desliga. Devolve False se nao conseguiu."""
    for _ in range(2):
        video = video_gravando(pasta)
        if video is None:
            return True
        # A NVIDIA pode so estar terminando de salvar: nesse caso ele solta sozinho.
        if _esperar(lambda: not em_uso(video), 5):
            continue
        antes = listar_videos(pasta)
        avisar(f"a gravacao estava ligada ({video.name}), desligando")
        _alternar()
        if _esperar(lambda: (listar_videos(pasta) - antes) or not em_uso(video),
                    SEGUNDOS_VIDEO_FECHAR) and listar_videos(pasta) - antes:
            # Era outro programa segurando o arquivo: acabei de LIGAR. Desfaz.
            _alternar()
            time.sleep(3)
            return True
    return video_gravando(pasta) is None


def ligar(pasta: Path, avisar=print):
    """Liga a gravacao e devolve o video novo, ou None se nenhum apareceu."""
    if not desligar_se_ligada(pasta, avisar):
        avisar("nao consegui desligar a gravacao que ja estava ligada")
        return None
    antes = listar_videos(pasta)
    for tentativa in range(TENTATIVAS_LIGAR):
        _alternar()
        novos = _esperar(lambda: listar_videos(pasta) - antes, SEGUNDOS_VIDEO_APARECER)
        if novos:
            return sorted(novos)[0]
        avisar(f"nenhum video novo na pasta, tentando de novo ({tentativa + 1}/{TENTATIVAS_LIGAR})")
    return None
