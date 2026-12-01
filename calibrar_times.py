"""
calibrar_times.py  --  Auto_PES21 / etapa 3

Monta sozinho a "ficha de identidade" visual de cada time, andando pela lista
e fotografando o nome em cada posicao.

Ele faz tres coisas, nessa ordem:

  1. TESTA A TECLA   - confirma que o jogo responde as setas do teclado.
  2. TESTA A ANCORA  - descobre se a lista DA A VOLTA quando chega no topo.
                       Isso decide se da para navegar contando teclas.
  3. FOTOGRAFA TUDO  - anda de cima para baixo salvando o nome de cada time.

Por que isso e necessario: voce me disse que o cursor as vezes reabre numa
posicao diferente da esperada. Entao o script nunca pode contar teclas "a
partir de onde esta" - precisa primeiro ir ate um ponto conhecido (o topo) e
depois conferir POR IMAGEM que chegou no time certo.
"""

# ==========================================================================
# CONFIGURACOES
# ==========================================================================

PAINEL_PADRAO = "casa"   # usado se voce rodar sem argumento

PASTA_TEMPLATES = "templates/times"

SEGUNDOS_CONTAGEM = 8    # tempo para voltar ao PES
TECLAS_PARA_ANCORAR = 25 # quantos "Cima" para garantir que chegou no topo
PAUSA_APOS_MOVER   = 0.6   # espera a animacao depois de UMA tecla
PAUSA_APOS_RAJADA  = 2.5   # espera depois de VARIAS teclas seguidas.
                           # Precisa ser bem maior: 25 teclas enfileiram
                           # uma rolagem longa, e fotografar no meio dela
                           # foi exatamente o que quebrou a 1a versao.

# ==========================================================================

import json
import sys
import time
from difflib import get_close_matches
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

import teclado
import times
import visao

# Permite escolher o painel (e a liga do jogo) pela linha de comando:
#     python calibrar_times.py fora        -> Serie A do jogo (lista de times.py)
#     python calibrar_times.py casa b      -> Serie B do jogo (le os nomes na tela)
# Sem argumento, usa o PAINEL_PADRAO definido la em cima.
PAINEL = sys.argv[1].strip().lower() if len(sys.argv) > 1 else PAINEL_PADRAO
if PAINEL not in ("casa", "fora"):
    print(f"ERRO: painel deve ser 'casa' ou 'fora', recebi '{PAINEL}'.")
    sys.exit(1)
LIGA = sys.argv[2].strip().upper() if len(sys.argv) > 2 else "A"
if LIGA not in times.LIGAS:
    print(f"ERRO: liga deve ser 'a' ou 'b', recebi '{sys.argv[2]}'.")
    sys.exit(1)
if LIGA == "B":
    PASTA_TEMPLATES = "templates/times_b"
PASTA_LIDAS = f"diagnostico_calibracao_b_{PAINEL}"   # fotos da lista (fica fora do git)

MAXIMO_NA_LISTA = 40   # Serie B: anda ate a lista parar de mudar (o fim)


def contagem_regressiva(segundos: int) -> None:
    for restante in range(segundos, 0, -1):
        print(f"  Volte para o PES...  {restante:2d}s ", end="\r", flush=True)
        time.sleep(1)
    print("  Comecando!                       ")


def fotografar_nome(espera: float = None):
    """Espera a animacao, fotografa a regiao do nome e devolve (recorte, mascara)."""
    time.sleep(PAUSA_APOS_MOVER if espera is None else espera)
    tela = visao.capturar_tela()
    recorte = tela.crop(visao.regiao_do_painel(PAINEL))
    return recorte, visao.mascara_texto_verde(recorte)


def testar_tecla() -> bool:
    """Confirma que o jogo responde as setas.

    Aperto Baixo e vejo se o nome mudou. Se nao mudou, pode ser que o cursor ja
    estivesse no ultimo item - entao tento Cima. Se nenhum dos dois muda nada,
    a tecla nao esta chegando no jogo.
    """
    print("\n[1/3] Testando se o jogo responde as setas...")
    _, antes = fotografar_nome()

    # Sem esta checagem, duas leituras VAZIAS dariam sobreposicao 0.0 e o teste
    # "passaria" sem nunca ter enxergado nada na tela. Foi esse o erro que fez a
    # primeira versao concluir que a lista dava a volta.
    if not visao.tem_texto(antes):
        print(f"      FALHOU - nao achei nome de time na regiao "
              f"{visao.regiao_do_painel(PAINEL)}.")
        print("      O painel certo esta ativo? O jogo esta em 1920x1080?")
        return False

    teclado.baixo()
    _, depois = fotografar_nome()
    if visao.sobreposicao(antes, depois) < visao.LIMIAR_NOME_TIME:
        print("      OK - o jogo respondeu ao 'Baixo'.")
        return True

    print("      'Baixo' nao mudou nada (o cursor pode estar no fim). Tentando 'Cima'...")
    teclado.cima()
    _, depois = fotografar_nome()
    if visao.sobreposicao(antes, depois) < visao.LIMIAR_NOME_TIME:
        print("      OK - o jogo respondeu ao 'Cima'.")
        return True

    print("      FALHOU - o nome nao mudou com nenhuma das duas setas.")
    return False


def testar_ancora() -> bool:
    """Descobre se da para usar o topo da lista como ponto de partida confiavel.

    Mando muitos 'Cima' para grudar no topo e fotografo. Depois mando mais
    alguns 'Cima' e fotografo de novo. Se a lista NAO da a volta, o cursor fica
    parado no primeiro item e as duas fotos sao iguais. Se ela DA a volta, o
    cursor continua andando e as fotos ficam diferentes.
    """
    print(f"\n[2/3] Testando a ancora ({TECLAS_PARA_ANCORAR}x 'Cima' para grudar no topo)...")
    teclado.cima(TECLAS_PARA_ANCORAR)
    _, no_topo = fotografar_nome(PAUSA_APOS_RAJADA)

    teclado.cima(3)
    _, ainda_no_topo = fotografar_nome(PAUSA_APOS_RAJADA)

    if not visao.tem_texto(no_topo) or not visao.tem_texto(ainda_no_topo):
        print("      INCONCLUSIVO - leitura vazia, o menu ainda devia estar rolando.")
        print(f"      Aumente PAUSA_APOS_RAJADA (esta em {PAUSA_APOS_RAJADA}s).")
        return False

    parecenca = visao.sobreposicao(no_topo, ainda_no_topo)
    if parecenca >= visao.LIMIAR_NOME_TIME:
        print(f"      OK - a lista PARA no topo (sobreposicao {parecenca:.3f}).")
        print("      Da para ancorar e contar teclas com seguranca.")
        return True

    print(f"      A lista DA A VOLTA (sobreposicao {parecenca:.3f}).")
    print("      Ancorar pelo topo nao funciona - vou precisar de outra estrategia.")
    return False


def fotografar_lista() -> list:
    """Anda do topo ate o fim, guardando a foto do nome em cada posicao."""
    print(f"\n[3/3] Fotografando os {len(times.TIMES)} times, de cima para baixo...")
    capturas = []

    recorte, mascara = fotografar_nome()
    capturas.append((recorte, mascara))
    print(f"      [ 0] {times.TIMES[0]}")

    for i in range(1, len(times.TIMES)):
        teclado.baixo()
        recorte, mascara = fotografar_nome()
        capturas.append((recorte, mascara))
        pixels = sum(mascara)
        if not visao.tem_texto(mascara):
            print(f"      [{i:2d}] LEITURA VAZIA - aumente PAUSA_APOS_MOVER.")
            raise SystemExit(1)
        print(f"      [{i:2d}] {times.TIMES[i]:14s}  ({pixels} pixels de texto)")

    return capturas


def fotografar_lista_ate_o_fim() -> list:
    """Serie B do jogo: a lista nao vem de times.py, entao anda ate ela parar.

    O cursor ja esta no topo (testar_ancora). A cada Baixo fotografa; quando a
    foto fica igual a anterior, o cursor bateu no fim da lista."""
    print("\n[3/3] Fotografando a lista inteira, de cima para baixo...")
    capturas = [fotografar_nome()]
    for _ in range(MAXIMO_NA_LISTA - 1):
        teclado.baixo()
        recorte, mascara = fotografar_nome()
        if not visao.tem_texto(mascara):
            print("      LEITURA VAZIA - aumente PAUSA_APOS_MOVER.")
            raise SystemExit(1)
        if visao.sobreposicao(mascara, capturas[-1][1]) >= visao.LIMIAR_NOME_TIME:
            break   # nao andou: fim da lista
        capturas.append((recorte, mascara))
    print(f"      {len(capturas)} times na lista.")
    return capturas


def imagem_para_ocr(mascara: list, tamanho: tuple, escala: int = 2,
                    recortar: bool = False, engrossar: bool = False) -> Image.Image:
    """Texto verde -> preto no branco, ampliado: o OCR le bem melhor assim.

    recortar: so o retangulo do texto, com margem (nome curto num fundo branco
    enorme as vezes volta vazio). engrossar: letras mais grossas."""
    img = Image.new("L", tamanho)
    img.putdata([0 if m else 255 for m in mascara])
    if recortar:
        caixa = ImageOps.invert(img).getbbox()
        if caixa:
            margem = 12
            img = ImageOps.expand(img.crop(caixa), border=margem, fill=255)
    if engrossar:
        img = img.filter(ImageFilter.MinFilter(3))
    return img.resize((img.width * escala, img.height * escala), Image.LANCZOS).convert("RGB")


# Do jeito de sempre para o mais insistente: para no primeiro que ler algo
# parecido com um nome conhecido.
TENTATIVAS_OCR = [
    dict(escala=2),
    dict(escala=3, recortar=True),
    dict(escala=4, recortar=True),
    dict(escala=3, recortar=True, engrossar=True),
    dict(escala=5, recortar=True, engrossar=True),
]


def ler_nomes(capturas: list) -> list:
    """Le o nome de cada foto (OCR do Windows) e corrige pelos nomes conhecidos.

    Devolve [(nome, lido, conhecido)]. Nome fora de times.NOMES_CONHECIDOS_B
    fica como o OCR leu (conhecido=False). Se sobrar exatamente UMA foto sem
    nome e UM nome conhecido sem foto, um e o outro (por eliminacao)."""
    from extrair_eventos import OCR   # so aqui: o resto da calibracao nao precisa
    ocr = OCR()
    conhecidos = {times.normalizar(t): t for t in times.NOMES_CONHECIDOS_B}
    nomes = []
    for recorte, mascara in capturas:
        lido, achado = "", None
        for opcoes in TENTATIVAS_OCR:
            linhas = ocr.ler(imagem_para_ocr(mascara, recorte.size, **opcoes))
            texto = " ".join(l.texto for l in linhas).strip()
            if not texto:
                continue
            lido = lido or texto
            parecido = get_close_matches(times.normalizar(texto), list(conhecidos), n=1, cutoff=0.6)
            if parecido:
                lido, achado = texto, conhecidos[parecido[0]]
                break
        nomes.append((achado, lido, True) if achado else (lido, lido, False))

    usados = {n for n, _, ok in nomes if ok}
    sobrando = [t for t in times.NOMES_CONHECIDOS_B if t not in usados]
    sem_nome = [i for i, (_, _, ok) in enumerate(nomes) if not ok]
    if len(sem_nome) == 1 and len(sobrando) == 1:
        i = sem_nome[0]
        print(f"      posicao {i}: OCR leu '{nomes[i][1]}' - so sobrou '{sobrando[0]}', fica ele.")
        nomes[i] = (sobrando[0], nomes[i][1], True)
    return nomes


def perguntar_nomes(nomes: list) -> list:
    """Para cada posicao que o OCR nao resolveu, pergunta no terminal qual e.

    As fotos estao em PASTA_LIDAS (NN.png) para voce abrir e ver."""
    sem_nome = [i for i, (_, _, ok) in enumerate(nomes) if not ok]
    if not sem_nome:
        return nomes
    usados = {n for n, _, ok in nomes if ok}
    sobrando = [t for t in times.NOMES_CONHECIDOS_B if t not in usados]
    print(f"\nO OCR nao resolveu {len(sem_nome)} posicao(oes). As fotos estao em:")
    print(f"  {Path(PASTA_LIDAS).resolve()}")
    for i in sem_nome:
        print(f"\nPosicao {i} (foto {i:02d}.png, OCR leu '{nomes[i][1]}'). Qual e o time?")
        for k, t in enumerate(sobrando, 1):
            print(f"  {k}. {t}")
        resposta = input("Numero (Enter = digitar o nome): ").strip()
        if resposta.isdigit() and 1 <= int(resposta) <= len(sobrando):
            nome = sobrando.pop(int(resposta) - 1)
        else:
            nome = input("Nome do time como aparece no jogo: ").strip()
            if nome in sobrando:
                sobrando.remove(nome)
        nomes[i] = (nome, nomes[i][1], bool(nome))
    return nomes


def salvar_lidas(capturas: list) -> None:
    """Guarda cada foto da lista (NN.png), para conferir o que o OCR viu."""
    pasta = Path(PASTA_LIDAS)
    pasta.mkdir(parents=True, exist_ok=True)
    for i, (recorte, _) in enumerate(capturas):
        recorte.save(pasta / f"{i:02d}.png")


def conferir_distintos(capturas: list, nomes: list = None) -> bool:
    """Confere que nao ha duas posicoes com o mesmo nome.

    Se duas baterem, ou a lista tem menos times do que eu pensava, ou o cursor
    travou em algum ponto e parou de andar. Nos dois casos e erro.
    """
    print(f"\nConferindo que os {len(capturas)} nomes sao mesmo diferentes entre si...")
    problemas = []
    for i in range(len(capturas)):
        for j in range(i + 1, len(capturas)):
            s = visao.sobreposicao(capturas[i][1], capturas[j][1])
            if s >= visao.LIMIAR_NOME_TIME:
                problemas.append((i, j, s))

    if nomes is None:
        nomes = times.TIMES
    repetidos = [n for n in set(nomes) if nomes.count(n) > 1]
    if problemas or repetidos:
        for i, j, s in problemas:
            print(f"  PROBLEMA: posicao {i} ({nomes[i]}) e {j} "
                  f"({nomes[j]}) parecem o MESMO nome (sobreposicao {s:.3f})")
        for n in repetidos:
            print(f"  PROBLEMA: o OCR achou '{n}' em mais de uma posicao")
        return False

    print("  OK - todos diferentes.")
    return True


def salvar(capturas: list, nomes: list = None) -> None:
    if nomes is None:
        nomes = times.TIMES
    pasta = Path(PASTA_TEMPLATES)
    pasta.mkdir(parents=True, exist_ok=True)
    for time_nome, (recorte, _) in zip(nomes, capturas):
        destino = pasta / f"{PAINEL}_{times.apelido(time_nome)}.png"
        recorte.save(destino)
    print(f"\n{len(capturas)} template(s) salvos em: {pasta.resolve()}")


def salvar_ordem_b(nomes: list) -> None:
    """Grava a ordem da Serie B do jogo, que times.TIMES_B le."""
    anterior = times.TIMES_B
    with open(times.ARQUIVO_TIMES_B, "w", encoding="utf-8") as f:
        json.dump(nomes, f, ensure_ascii=False, indent=2)
    print(f"Ordem da Serie B do jogo gravada em: {times.ARQUIVO_TIMES_B}")
    if anterior and anterior != nomes:
        outro = "fora" if PAINEL == "casa" else "casa"
        print("ATENCAO: a ordem mudou em relacao a ultima calibracao. Calibre o")
        print(f"painel '{outro}' de novo:  python calibrar_times.py {outro} b")


def main() -> int:
    print("=" * 66)
    print(f"  CALIBRACAO DOS TIMES  --  painel '{PAINEL}', {times.NOME_DA_LIGA[LIGA]} do jogo")
    print("=" * 66)
    print(f"\nDeixe o PES na tela de selecao de times, com o painel"
          f" '{PAINEL.upper()}' ativo\ne a lista do {times.NOME_DA_LIGA[LIGA]} aberta.\n")

    contagem_regressiva(SEGUNDOS_CONTAGEM)

    if not testar_tecla():
        print("\n" + "-" * 66)
        print("PAROU: o jogo nao respondeu as setas.")
        print("-" * 66)
        print("  - O PES estava mesmo em foco durante a contagem?")
        print("  - Rode o terminal como Administrador.")
        print("  - Se o seu PES usa outras teclas, mude TECLA_CIMA/TECLA_BAIXO")
        print("    no arquivo teclado.py.")
        return 1

    if not testar_ancora():
        print("\n" + "-" * 66)
        print("PAROU: a lista da a volta, entao ancorar no topo nao serve.")
        print("-" * 66)
        print("Me avise que eu troco a estrategia de navegacao.")
        return 1

    if LIGA == "B":
        capturas = fotografar_lista_ate_o_fim()
        salvar_lidas(capturas)
        lidos = perguntar_nomes(ler_nomes(capturas))
        print("\nNomes lidos na tela:")
        for i, (nome, lido, conhecido) in enumerate(lidos):
            marca = "" if conhecido else "   <- NAO CONHECIDO, confira"
            extra = f"  (OCR: '{lido}')" if conhecido and times.normalizar(lido) != times.normalizar(nome) else ""
            print(f"  [{i:2d}] {nome}{extra}{marca}")
        nomes = [n for n, _, _ in lidos]
    else:
        capturas = fotografar_lista()
        nomes = None

    if not conferir_distintos(capturas, nomes):
        print("\n" + "-" * 66)
        print(f"PAROU: as fotos nao batem com uma lista de times distintos.")
        print("-" * 66)
        print(f"  - A lista aberta era mesmo a do {times.NOME_DA_LIGA[LIGA]}?")
        print("  - Aumente PAUSA_APOS_MOVER (o menu pode estar animando devagar).")
        return 1

    salvar(capturas, nomes)
    if LIGA == "B":
        salvar_ordem_b(nomes)
        if not all(c for _, _, c in lidos):
            print("ATENCAO: algum nome nao bateu com times.NOMES_CONHECIDOS_B. Se o time")
            print("foi renomeado no Editor PES, ponha o nome novo nessa lista e calibre de novo.")
    print("-" * 66)
    print("RESULTADO: OK - calibracao concluida.")
    print("-" * 66)
    print("Abra a pasta e confira se cada arquivo mostra o time do nome dele.")
    return 0


if __name__ == "__main__":
    try:
        codigo = main()
    except KeyboardInterrupt:
        print("\n\nInterrompido por voce (Ctrl+C).")
        codigo = 1
    sys.exit(codigo)
