"""
escalacoes_site.py  --  Auto_PES21

Antes de abrir o PES, poe no save a escalacao ATIVA de cada time do site:
formacao, titulares nos lugares e ordem do banco. Quem faz o trabalho e o
Editor PES (aplicar_escalacoes.py), que ja sabe ler e gravar o save com
backup; aqui so chamo ele e mostro o que fez.

So roda com a pasta do editor em caminhos.ini ([editor] pasta = ...). Sem
ela, ou se der qualquer erro, o jogo abre do mesmo jeito: a escalacao fica a
que ja estava no save.

O jogo so le o save ao ABRIR, por isso isto roda com o PES fechado. Mudanca
feita no site com o jogo aberto entra na proxima vez que o jogo abrir; o
rodar_jogos.py --auto, quando acha o jogo ja aberto, so CONFERE e avisa
(avisar_com_jogo_aberto).

LIGA DE BASE: com jogos da base na fila (definir_fila), o editor tambem poe
o RODIZIO da rodada deles (--rodada-base N): em cada time entram os 2
reservas de linha que menos comecaram, e o goleiro reserva a cada 3
rodadas. Uma rodada da base por vez: o jogo so le o save ao abrir.

COMO USAR SOZINHO:
    python escalacoes_site.py            aplica (com o PES fechado)
    python escalacoes_site.py --simular  so mostra o que mudaria
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import times
from caminhos import PASTA_EDITOR

SEGUNDOS_LIMITE = 300   # ler o save, baixar do site, criptografar e conferir

_rodada_base = None     # rodada da liga de base da fila (rodizio dos titulares); None = sem base


def definir_fila(caminho) -> None:
    """Le a fila do painel ([{casa, fora, competicao, rodada}]) e guarda a
    rodada da liga de base que vai ser jogada. Mais de uma rodada da base na
    mesma fila: vale a menor, e as outras repetem a escalacao dela (avisa)."""
    global _rodada_base
    _rodada_base = None
    try:
        with open(caminho, encoding="utf-8") as f:
            fila = json.load(f)
    except (OSError, ValueError):
        return
    rodadas = set()
    for jogo in fila:
        da_base = re.search(r"base|academia", jogo.get("competicao") or "", re.I) or (
            times.eh_da_base(jogo.get("casa", "")) and times.eh_da_base(jogo.get("fora", "")))
        numero = re.search(r"\d+", str(jogo.get("rodada") or ""))
        if da_base and numero:
            rodadas.add(int(numero.group()))
    if not rodadas:
        return
    _rodada_base = min(rodadas)
    if len(rodadas) > 1:
        outras = ", ".join(str(r) for r in sorted(rodadas)[1:])
        print(f"  AVISO - a fila tem mais de uma rodada da liga de base. O rodizio")
        print(f"  vale para a rodada {_rodada_base}; a(s) rodada(s) {outras} vao com os")
        print(f"  mesmos titulares. Para rodar o rodizio certo, uma rodada por vez.")


def aplicar(simular: bool = False) -> bool:
    """Roda o aplicar_escalacoes.py do editor. Devolve True se terminou bem
    (gravou ou ja estava igual). Nunca levanta erro: quem chama segue."""
    return _rodar(simular)[0]


def avisar_com_jogo_aberto() -> None:
    """Com o PES ja aberto nao da para gravar (ele so le o save ao abrir e
    grava por cima ao sair). So confere e, se o site estiver diferente do
    jogo, avisa bem alto para fechar e abrir de novo."""
    if not PASTA_EDITOR:
        return
    print("  [0] Escalacoes do site (PES ja aberto: so confiro)")
    ok, saida = _rodar(simular=True, mostrar=False)
    if ok and "mudariam" in saida:
        for linha in saida.strip().splitlines():
            if not linha.startswith("Escala"):
                _mostrar(linha)
        print("      AVISO - o jogo esta com escalacao diferente da do site (ou do")
        print("      rodizio da liga de base). Feche o PES e rode de novo para o jogo")
        print("      abrir com as escalacoes certas.")
    elif ok:
        print("      OK - o jogo ja esta com as escalacoes do site.")
    else:
        _mostrar(saida)


def _mostrar(texto: str) -> None:
    codificacao = getattr(sys.stdout, "encoding", None) or "utf-8"
    for linha in texto.strip().splitlines():
        # Nome como "Petr Čech" nao existe no console do Windows (cp1252):
        # troco o que nao cabe por "?" em vez de parar com erro.
        print(f"      {linha}".encode(codificacao, "replace").decode(codificacao))


def _rodar(simular: bool, mostrar: bool = True):
    if not PASTA_EDITOR:
        return True, ""
    script = Path(PASTA_EDITOR) / "aplicar_escalacoes.py"
    if not script.is_file():
        print(f"      AVISO - escalacoes do site: nao achei {script}")
        return False, ""
    comando = [sys.executable, str(script)] + (["--simular"] if simular else [])
    if _rodada_base:
        comando += ["--rodada-base", str(_rodada_base)]
    ambiente = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(comando, cwd=PASTA_EDITOR, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=SEGUNDOS_LIMITE,
                           env=ambiente)
    except (OSError, subprocess.TimeoutExpired) as erro:
        print(f"      AVISO - escalacoes do site: {erro}")
        return False, ""
    saida = (r.stdout or "") + (r.stderr or "")
    if mostrar:
        _mostrar(saida)
        if r.returncode != 0 and not simular:
            print("      AVISO - escalacoes do site nao aplicadas; o jogo abre com as do save.")
    return r.returncode == 0, saida


if __name__ == "__main__":
    if not PASTA_EDITOR:
        print("Falta a pasta do Editor PES em caminhos.ini ([editor] pasta = ...).")
        sys.exit(1)
    sys.exit(0 if aplicar("--simular" in sys.argv) else 1)
