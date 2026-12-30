"""
teste_gravacao.py  --  Auto_PES21

Confere se o gravador deste PC (NVIDIA, AMD, OBS...) serve para o robo. Leva
menos de 1 minuto e nao mexe em menu nenhum do PES. O rodar_jogos.py precisa que:

  1. o Alt+F9 apertado pelo Python ligue e desligue a gravacao;
  2. o video apareca na propria pasta_videos (subpasta nao vale);
  3. ele apareca logo depois de LIGAR, e nao so quando a gravacao termina;
  4. o gravador segure o arquivo enquanto grava (e assim que o gravacao.py
     sabe que esta gravando) e solte depois de desligar;
  5. o arquivo continue com o mesmo nome no fim.
"""

import sys
import time
from pathlib import Path

import gravacao

SEGUNDOS_CONTAGEM = 10   # tempo para voce clicar na janela do PES
SEGUNDOS_GRAVANDO = 15   # tem que passar do SEGUNDOS_VIDEO_APARECER do gravacao.py


def listar_tudo(pasta: Path) -> set:
    """Os videos da pasta e das subpastas: na subpasta o robo nao ve, mas aqui
    preciso achar para dizer qual e a pasta certa."""
    return {c for c in pasta.rglob("*")
            if c.is_file() and c.suffix.lower() in gravacao.EXTENSOES_VIDEO}


def tamanho(video: Path) -> int:
    try:
        return video.stat().st_size
    except OSError:
        return -1


def ainda_gravando(video: Path) -> bool:
    """Preso por algum programa, ou crescendo (gravador que nao prende o arquivo)."""
    if gravacao.em_uso(video):
        return True
    antes = tamanho(video)
    time.sleep(1)
    return tamanho(video) != antes


def testar(pasta: Path, alternar, avisar=print) -> list:
    """Grava um pedaco e devolve a lista de problemas (vazia = serve)."""
    antes = listar_tudo(pasta)

    def novos():
        return sorted(listar_tudo(pasta) - antes)

    avisar("[1/3] Alt+F9 para LIGAR...")
    inicio = time.time()
    alternar()
    durante = gravacao._esperar(novos, SEGUNDOS_GRAVANDO)
    demora = time.time() - inicio
    preso = False
    if durante:
        avisar(f"      video apareceu em {demora:.0f}s: {durante[0]}")
    time.sleep(max(0, SEGUNDOS_GRAVANDO - demora))
    if durante:
        preso = gravacao.em_uso(durante[0])

    avisar("[2/3] Alt+F9 para DESLIGAR...")
    alternar()
    avisar("[3/3] Esperando o gravador salvar...")
    solto = gravacao._esperar(
        lambda: novos() and not any(ainda_gravando(v) for v in novos()),
        gravacao.SEGUNDOS_VIDEO_FECHAR)
    finais = novos()

    if not finais and not durante:
        return ["Nenhum video novo apareceu. Confira se:\n"
                "    - o atalho de gravar do gravador e Alt+F9;\n"
                "    - o PES estava em foco;\n"
                "    - a pasta_videos e a pasta onde ele salva;\n"
                "    - nao precisa rodar como Administrador.\n"
                "    Olhe tambem se a gravacao nao ficou LIGADA."]
    if not solto:
        # O primeiro aperto nao pegou, entao o segundo LIGOU; ou o de desligar falhou.
        alternar()
        parou = gravacao._esperar(
            lambda: not any(ainda_gravando(v) for v in novos()),
            gravacao.SEGUNDOS_VIDEO_FECHAR)
        return ["Um dos dois Alt+F9 nao pegou: o video continuou gravando depois de desligar.\n"
                + ("    Ja desliguei. Rode o teste de novo." if parou else
                   "    NAO consegui desligar: pare a gravacao na mao.")]

    problemas = []
    video = (durante or finais)[0]
    if video.parent != pasta:
        problemas.append("O video caiu numa subpasta, e o robo so olha a pasta_videos.\n"
                         f"    Troque a pasta_videos para:\n    {video.parent}")
    if not durante:
        problemas.append("O video so apareceu depois de DESLIGAR. O robo espera ele logo no comeco\n"
                         "    e pararia no primeiro jogo achando que nao gravou.")
    else:
        if demora > gravacao.SEGUNDOS_VIDEO_APARECER:
            problemas.append(f"O video demorou {demora:.0f}s para aparecer; o robo espera "
                             f"{gravacao.SEGUNDOS_VIDEO_APARECER}s.")
        if not preso:
            problemas.append("O gravador nao segura o arquivo enquanto grava: o robo nao teria\n"
                             "    como saber que a gravacao esta ligada.")
        if video not in finais:
            problemas.append(f"O arquivo mudou de nome no fim ({video.name}): o robo o perderia.")
    return problemas


def contagem_regressiva(segundos: int) -> None:
    for restante in range(segundos, 0, -1):
        print(f"  Clique na janela do PES...  {restante:2d}s ", end="\r", flush=True)
        time.sleep(1)
    print(" " * 50, end="\r")


def main() -> int:
    from caminhos import PASTA_VIDEOS
    import teclado

    pasta = Path(PASTA_VIDEOS)
    print(f"TESTE DE GRAVACAO\nPasta dos videos: {pasta}\n")
    if not pasta.is_dir():
        print("ERRO: essa pasta nao existe. Confira a pasta_videos no caminhos.ini.")
        return 1
    if gravacao.video_gravando(pasta):
        print("ERRO: ja tem uma gravacao ligada. Desligue e rode de novo.")
        return 1

    contagem_regressiva(SEGUNDOS_CONTAGEM)
    problemas = testar(pasta, teclado.alternar_gravacao)
    print("-" * 62)
    if problemas:
        print("RESULTADO: FALHOU")
        for problema in problemas:
            print(f"  - {problema}")
        return 1
    print("RESULTADO: OK - este gravador serve para o robo.")
    print(f"Abra o video e confira se tem uns {SEGUNDOS_GRAVANDO}s, em 1920x1080 e com som.")
    return 0


if __name__ == "__main__":
    try:
        codigo = main()
    except KeyboardInterrupt:
        print("\n\nInterrompido por voce (Ctrl+C). Confira se a gravacao nao ficou ligada.")
        codigo = 1
    sys.exit(codigo)
