"""
navegar.py  --  Auto_PES21 / etapa 4

Leva o cursor ate um time especifico na lista, e SO devolve sucesso depois de
conferir na tela que chegou no time certo.

A estrategia tem tres partes:

  ANCORAR   - manda muitos "Cima" para grudar no topo da lista. Como a lista
              nao da a volta (testamos), o cursor para no primeiro time.
              Assim a navegacao nunca depende de onde o cursor estava.

  CONTAR    - manda N "Baixo", onde N e a posicao do time na ordem alfabetica.

  CONFERIR  - le o nome que ficou selecionado e compara com o template daquele
              time. So aqui e que o sucesso e declarado.

Se a conferencia falhar, tenta o caminho inteiro de novo. A falha mais provavel
nao e a logica, e uma tecla que o jogo deixou passar - e isso se resolve
refazendo o percurso. Mas depois de algumas tentativas, desiste e avisa, em vez
de seguir com o time errado.
"""

# ==========================================================================
# CONFIGURACOES
# ==========================================================================

# Uma pasta de templates por liga do jogo (times.LIGAS).
PASTAS_TEMPLATES = {"A": "templates/times", "B": "templates/times_b"}
PASTA_TEMPLATES = PASTAS_TEMPLATES["A"]   # nome antigo, para quem ainda importa

# Nome da liga em destaque na lista de ligas de cada painel (calibrar_ligas.py).
# A Serie A manteve o nome de arquivo de antes.
TEMPLATES_LIGA = {
    ("casa", "A"): "templates/liga_casa_brasileirao.png",
    ("fora", "A"): "templates/liga_fora_brasileirao.png",
    ("casa", "B"): "templates/liga_casa_brasileirao_b.png",
    ("fora", "B"): "templates/liga_fora_brasileirao_b.png",
}
# "Brasileirao Serie A" e "Brasileirao Serie B" so diferem na ultima letra, entao
# as duas passam do LIMIAR_NOME_TIME. Vale a mais parecida, e com esta folga
# sobre a outra - senao e "nao sei", e nao um chute.
FOLGA_ENTRE_LIGAS = 0.02

TECLAS_PARA_ANCORAR = 25   # "Cima" suficientes para grudar no topo
TENTATIVAS = 3             # quantas vezes refazer o caminho antes de desistir

PAUSA_APOS_MOVER  = 0.6    # depois de UMA tecla
PAUSA_APOS_RAJADA = 2.5    # depois de VARIAS teclas seguidas

VERIFICAR_ANCORA = True    # confere que o topo e mesmo o primeiro time

# ==========================================================================

import time
from pathlib import Path

from PIL import Image

import teclado
import times
import visao


def caminho_do_template(painel: str, nome_do_time: str, liga: str = None) -> Path:
    if liga is None:
        liga = times.liga_do_time(nome_do_time)
    return Path(PASTAS_TEMPLATES[liga]) / f"{painel}_{times.apelido(nome_do_time)}.png"


def mascara_do_template(painel: str, nome_do_time: str, liga: str = None) -> list:
    """Le o template salvo na calibracao e devolve a mascara do texto."""
    if liga is None:
        liga = times.liga_do_time(nome_do_time)
    caminho = caminho_do_template(painel, nome_do_time, liga)
    if not caminho.is_file():
        extra = "" if liga == "A" else " b"
        raise FileNotFoundError(
            f"Falta o template de '{nome_do_time}' (liga {liga}) no painel '{painel}'.\n"
            f"Esperado em: {caminho.resolve()}\n"
            f"Rode primeiro:  python calibrar_times.py {painel}{extra}"
        )
    return visao.mascara_texto_verde(Image.open(caminho))


def caminho_do_template_liga(painel: str, liga: str) -> Path:
    return Path(TEMPLATES_LIGA[(painel, liga)])


def qual_liga_destacada(painel: str, mascara: list = None) -> tuple:
    """Diz qual liga esta em destaque na lista de LIGAS do painel.

    Devolve (liga, semelhanca): liga e "A", "B" ou None (nenhuma das duas, ou
    as duas parecidas demais para decidir). Liga sem template calibrado nao
    entra na comparacao.
    """
    if mascara is None:
        mascara = visao.ler_regiao(visao.regiao_do_painel(painel))
    if not visao.tem_texto(mascara):
        return None, 0.0
    notas = {}
    for liga in times.LIGAS:
        caminho = caminho_do_template_liga(painel, liga)
        if caminho.is_file():
            notas[liga] = visao.sobreposicao(
                mascara, visao.mascara_texto_verde(Image.open(caminho)))
    if not notas:
        return None, 0.0
    ordem = sorted(notas.items(), key=lambda kv: kv[1], reverse=True)
    melhor, valor = ordem[0]
    if valor < visao.LIMIAR_NOME_TIME:
        return None, valor
    if len(ordem) > 1 and valor - ordem[1][1] < FOLGA_ENTRE_LIGAS:
        return None, valor
    return melhor, valor


def ir_para_liga(painel: str, liga: str, falar=print) -> bool:
    """Na lista de LIGAS do painel, deixa `liga` em destaque (sem confirmar).

    A Serie B do jogo fica logo abaixo da Serie A: uma tecla separa as duas.
    So declara sucesso depois de ver a liga certa na tela.
    """
    if not caminho_do_template_liga(painel, liga).is_file():
        falar(f"      FALTA o template da liga {liga} no painel '{painel}'. Rode:  "
              f"python calibrar_ligas.py {painel} {liga.lower()}")
        return False
    for _ in range(TENTATIVAS):
        atual, s = qual_liga_destacada(painel)
        if atual == liga:
            falar(f"      OK - {times.NOME_DA_LIGA[liga]} em destaque ({s:.3f})")
            return True
        if atual is None:
            falar(f"      nao reconheci a liga em destaque ({s:.3f})")
            time.sleep(PAUSA_APOS_MOVER)
            continue
        falar(f"      em destaque: {times.NOME_DA_LIGA[atual]} - indo para a "
              f"{times.NOME_DA_LIGA[liga]}")
        passos = times.LIGAS.index(liga) - times.LIGAS.index(atual)
        if passos > 0:
            teclado.baixo(passos)
        else:
            teclado.cima(-passos)
        time.sleep(PAUSA_APOS_MOVER * 2)
    atual, s = qual_liga_destacada(painel)
    if atual == liga:
        falar(f"      OK - {times.NOME_DA_LIGA[liga]} em destaque ({s:.3f})")
        return True
    falar(f"      DESISTI de deixar a {times.NOME_DA_LIGA[liga]} em destaque.")
    return False


def ler_da_tela(painel: str, espera: float) -> list:
    """Espera a animacao terminar e le o nome selecionado agora na tela.

    Usa visao.ler_regiao, que insiste se a captura vier vazia: em teste, o
    ImageGrab devolveu um quadro em branco entre duas leituras sem nenhuma
    tecla no meio. Uma captura ruim nao pode virar "time errado".
    """
    time.sleep(espera)
    return visao.ler_regiao(visao.regiao_do_painel(painel))


def confere(mascara_tela: list, mascara_alvo: list) -> tuple:
    """Compara o que esta na tela com o esperado.

    Devolve (bateu, semelhanca). Leitura vazia nunca conta como sucesso: ela
    significa "nao consegui ler", e nao "e outro time".
    """
    if not visao.tem_texto(mascara_tela):
        return False, 0.0
    semelhanca = visao.sobreposicao(mascara_tela, mascara_alvo)
    return semelhanca >= visao.LIMIAR_NOME_TIME, semelhanca


def ancorar(painel: str, falar=print, liga: str = "A") -> bool:
    """Leva o cursor ao primeiro time da lista e confirma que chegou la."""
    teclado.cima(TECLAS_PARA_ANCORAR)

    if not VERIFICAR_ANCORA:
        time.sleep(PAUSA_APOS_RAJADA)
        return True

    primeiro = times.times_da_liga(liga)[0]
    na_tela = ler_da_tela(painel, PAUSA_APOS_RAJADA)
    bateu, semelhanca = confere(na_tela, mascara_do_template(painel, primeiro, liga))

    if bateu:
        falar(f"      ancora OK: topo da lista e '{primeiro}' ({semelhanca:.3f})")
        return True

    falar(f"      ancora FALHOU: o topo nao parece '{primeiro}' ({semelhanca:.3f})")
    return False


def ir_para_time(painel: str, nome_do_time: str, falar=print, liga: str = None) -> bool:
    """Leva o cursor ate o time pedido. Devolve True so se confirmar na tela.

    Espera a lista de times da liga certa ja aberta no painel."""
    if liga is None:
        liga = times.liga_do_time(nome_do_time)
    posicao = times.indice_do_time(nome_do_time, liga)      # ja valida o nome
    alvo = mascara_do_template(painel, nome_do_time, liga)

    falar(f"  -> '{nome_do_time}' (posicao {posicao}, liga {liga}) no painel '{painel}'")

    for tentativa in range(1, TENTATIVAS + 1):
        if TENTATIVAS > 1:
            falar(f"    tentativa {tentativa}/{TENTATIVAS}")

        if not ancorar(painel, falar, liga):
            continue

        if posicao > 0:
            teclado.baixo(posicao)
            espera = PAUSA_APOS_RAJADA if posicao > 1 else PAUSA_APOS_MOVER
        else:
            espera = PAUSA_APOS_MOVER

        na_tela = ler_da_tela(painel, espera)
        bateu, semelhanca = confere(na_tela, alvo)

        if bateu:
            falar(f"      OK - '{nome_do_time}' selecionado (semelhanca {semelhanca:.3f})")
            return True

        if not visao.tem_texto(na_tela):
            falar("      leitura vazia - o menu ainda devia estar animando")
        else:
            falar(f"      nao bateu (semelhanca {semelhanca:.3f}, "
                  f"precisa de {visao.LIMIAR_NOME_TIME})")

    falar(f"      DESISTI de chegar em '{nome_do_time}' apos {TENTATIVAS} tentativas.")
    return False


def qual_time_esta_selecionado(painel: str) -> tuple:
    """Diz qual time o cursor esta marcando agora, comparando com os templates de todos os times.

    Devolve (nome, semelhanca) ou (None, 0.0) se nao reconhecer nenhum.
    Util para diagnostico: em vez de so dizer "nao era o esperado", diz o que era.
    """
    nome, _liga, valor = qual_time_e_liga(painel)
    return nome, valor


def qual_time_e_liga(painel: str) -> tuple:
    """Como qual_time_esta_selecionado, mas diz tambem em que liga o painel esta.

    Devolve (nome, liga, semelhanca). liga e None quando o time aparece nas
    duas listas (Corinthians, Juventude, Parana): so pelo nome nao da para
    saber qual delas esta aberta.
    """
    na_tela = visao.ler_regiao(visao.regiao_do_painel(painel))
    if not visao.tem_texto(na_tela):
        return None, None, 0.0

    melhor_nome, melhor_valor = None, 0.0
    for liga in times.LIGAS:
        for nome in times.times_da_liga(liga):
            try:
                valor = visao.sobreposicao(na_tela, mascara_do_template(painel, nome, liga))
            except FileNotFoundError:
                continue
            if valor > melhor_valor:
                melhor_nome, melhor_valor = nome, valor

    if melhor_valor < visao.LIMIAR_NOME_TIME:
        return None, None, melhor_valor
    ligas = times.ligas_do_time(melhor_nome)
    return melhor_nome, (ligas[0] if len(ligas) == 1 else None), melhor_valor
