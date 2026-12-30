"""
teste_ligar_gravacao.py  --  Auto_PES21

Confere o gravacao.py com uma NVIDIA de mentira, sem apertar tecla nenhuma:
    python teste_ligar_gravacao.py
"""

import tempfile
import time
from pathlib import Path

import gravacao

gravacao.SEGUNDOS_VIDEO_APARECER = 2
gravacao.SEGUNDOS_VIDEO_FECHAR = 3


class Nvidia:
    """Um botao so, como o Alt+F9. O arquivo fica preso enquanto grava."""

    def __init__(self, pasta, ignorar=0):
        self.pasta, self.ignorar = Path(pasta), ignorar
        self.arquivo, self.numero, self.apertos = None, 0, 0

    def alternar(self):
        self.apertos += 1
        if self.ignorar:
            self.ignorar -= 1      # a tecla nao pegou
        elif self.arquivo:
            self.arquivo.close()
            self.arquivo = None
        else:
            self.numero += 1
            self.arquivo = open(self.pasta / f"video {self.numero}.mp4", "wb")
            self.arquivo.write(b"x")
            self.arquivo.flush()


def caso(nome, preparar, conferir, ignorar=0):
    with tempfile.TemporaryDirectory() as pasta:
        nvidia = Nvidia(pasta, ignorar)
        gravacao._alternar = nvidia.alternar
        extra = preparar(nvidia, Path(pasta))
        certo = conferir(nvidia, Path(pasta))
        for aberto in (nvidia.arquivo, extra):
            if aberto and hasattr(aberto, "close"):
                aberto.close()
        print(("OK    " if certo else "FALHOU"), nome)
        return certo


def nada(nvidia, pasta):
    return None


def ja_ligada(nvidia, pasta):
    nvidia.alternar()


def ligou(nvidia, pasta):
    video = gravacao.ligar(pasta, lambda t: None)
    return video is not None and nvidia.arquivo is not None and Path(nvidia.arquivo.name) == video


def cinco_jogos(nvidia, pasta):
    for _ in range(5):
        video = gravacao.ligar(pasta, lambda t: None)
        if nvidia.arquivo is None or Path(nvidia.arquivo.name) != video:
            return False
        nvidia.alternar()
        if not gravacao.desligar_se_ligada(pasta) or nvidia.arquivo:
            return False
    return True


def desligou(nvidia, pasta):
    return gravacao.desligar_se_ligada(pasta, lambda t: None) and nvidia.arquivo is None


def video_aberto_em_outro_programa(nvidia, pasta):
    arquivo = open(pasta / "antigo.mp4", "wb")
    return arquivo


if __name__ == "__main__":
    inicio = time.time()
    resultados = [
        caso("desligada: liga", nada, ligou),
        caso("ja ligada (22/12): fecha a velha e liga outra", ja_ligada, ligou),
        caso("ja ligada: os 5 jogos saem gravados certo", ja_ligada, cinco_jogos),
        caso("a primeira tecla nao pegou: tenta de novo", nada, ligou, ignorar=1),
        caso("nenhuma tecla pega: avisa em vez de seguir", nada,
             lambda n, p: gravacao.ligar(p, lambda t: None) is None, ignorar=99),
        caso("robo parado no meio: desliga", ja_ligada, desligou),
        caso("nada gravando: nao aperta nada", nada, lambda n, p: desligou(n, p) and n.apertos == 0),
        caso("video aberto em outro programa: termina desligada",
             video_aberto_em_outro_programa, lambda n, p: (gravacao.desligar_se_ligada(p, lambda t: None), n.arquivo is None)[1]),
    ]
    print(f"{sum(resultados)}/{len(resultados)} em {time.time() - inicio:.0f}s")
    raise SystemExit(0 if all(resultados) else 1)
