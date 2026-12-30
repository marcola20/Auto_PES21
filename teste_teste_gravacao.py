"""
teste_teste_gravacao.py  --  Auto_PES21

Confere o teste_gravacao.py com gravadores de mentira, sem apertar tecla:
    python teste_teste_gravacao.py
"""

import tempfile
from pathlib import Path

import gravacao
import teste_gravacao

gravacao.SEGUNDOS_VIDEO_APARECER = 2
gravacao.SEGUNDOS_VIDEO_FECHAR = 3
teste_gravacao.SEGUNDOS_GRAVANDO = 3


class Gravador:
    def __init__(self, pasta, subpasta="", so_no_fim=False, prende=True,
                 renomeia=False, ignorar=()):
        self.pasta = Path(pasta) / subpasta
        self.pasta.mkdir(exist_ok=True)
        self.so_no_fim, self.prende, self.renomeia = so_no_fim, prende, renomeia
        self.ignorar, self.apertos = ignorar, 0
        self.gravando, self.arquivo = False, None

    def alternar(self):
        self.apertos += 1
        if self.apertos in self.ignorar:
            return
        self.gravando = not self.gravando
        video = self.pasta / "video.mp4"
        if self.gravando and not self.so_no_fim:
            self.arquivo = open(video, "wb")
            self.arquivo.write(b"x")
            self.arquivo.flush()
            if not self.prende:
                self.arquivo.close()
        elif not self.gravando:
            if self.arquivo:
                self.arquivo.close()
            else:
                video.write_bytes(b"x")
            if self.renomeia:
                video.rename(self.pasta / "final.mp4")


def caso(nome, esperado, **opcoes):
    with tempfile.TemporaryDirectory() as pasta:
        gravador = Gravador(pasta, **opcoes)
        problemas = teste_gravacao.testar(Path(pasta), gravador.alternar, lambda t: None)
        if gravador.arquivo:
            gravador.arquivo.close()
    certo = (len(problemas) == 1 and esperado in problemas[0]) if esperado else not problemas
    certo = certo and (not gravador.gravando)
    print("OK    " if certo else "FALHOU", nome, "" if certo else problemas)
    return certo


if __name__ == "__main__":
    resultados = [
        caso("grava como a NVIDIA", None),
        caso("salva em subpasta", "subpasta", subpasta="PES"),
        caso("arquivo so aparece no fim", "depois de DESLIGAR", so_no_fim=True),
        caso("nao prende o arquivo", "nao segura", prende=False),
        caso("muda o nome no fim", "mudou de nome", renomeia=True),
        caso("a tecla de ligar nao pegou: nao deixa gravando", "nao pegou", ignorar=(1,)),
        caso("a tecla de desligar nao pegou: nao deixa gravando", "nao pegou", ignorar=(2,)),
    ]
    print(f"{sum(resultados)}/{len(resultados)}")
    raise SystemExit(0 if all(resultados) else 1)
