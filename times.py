"""
times.py  --  Auto_PES21

Lista dos times no PES 2021, na ORDEM em que aparecem na tela de selecao. A
ordem importa: e ela que diz quantas vezes apertar "Baixo" para chegar em cada
time.

Todos os times ficam dentro da competicao "Brasileirao Serie A" do PES, para a
navegacao usar uma lista so. Mas a ordem ali NAO e alfabetica: primeiro vem os
10 times da Serie A, depois os 8 da Serie B, e por fim os 2 que so completam a
liga do jogo (o PES exige 20). A serie de cada um vai no nome do video.

Os times da competicao "Brasileirao Serie B" DO JOGO (liga "B" aqui; e onde
vai morar a liga de base) ficam em outra lista, TIMES_B. Ela nao e digitada:
o calibrar_times.py le os nomes na tela (OCR) e grava a ordem em
templates/times_b/ordem.json. Assim, quando o Editor PES renomear ou trocar
esses times, basta calibrar de novo.

Nao confundir: a Serie B do SITE (SERIE_B abaixo) joga dentro da liga "A" do
jogo. A liga "B" do jogo e outra coisa.

Este arquivo e importado pelos outros scripts, entao a lista fica num lugar so.
"""

import json
import unicodedata
from pathlib import Path

SERIE_A = [
    "Botafogo",
    "Coritiba",
    "Cruzeiro",
    "Flamengo",
    "Fluminense",
    "Grêmio",
    "Palmeiras",
    "Santos",
    "São Paulo",
    "Vasco",
]

SERIE_B = [
    "Corinthians",
    "EC Juventude",
    "Figueirense",
    "Inter",
    "Náutico",
    "Paraná",
    "Sport",
    "Vitória",
]

# Nao jogam nenhuma das series, mas estao no fim da lista do PES. Ficam aqui
# para a calibracao fotografar a lista inteira e o reconhecimento nao se
# confundir se o cursor parar num deles.
FORA_DAS_SERIES = [
    "Portuguesa",
    "Ipatinga",
]

TIMES = SERIE_A + SERIE_B + FORA_DAS_SERIES

# Ligas do jogo que a navegacao sabe usar. Na lista de ligas da tela de
# selecao, a Serie B do jogo vem logo ABAIXO da Serie A.
LIGA_A, LIGA_B = "A", "B"
LIGAS = (LIGA_A, LIGA_B)
NOME_DA_LIGA = {LIGA_A: "Brasileirão Série A", LIGA_B: "Brasileirão Série B"}

ARQUIVO_TIMES_B = Path(__file__).resolve().parent / "templates" / "times_b" / "ordem.json"

# Os 20 times da Serie B do jogo (modo edicao, print de 30/11/2026, lido linha
# por linha). So servem para a calibracao corrigir o OCR ("Crlciuma" ->
# "Criciúma"); a ORDEM que vale e a da tela de selecao, gravada em ordem.json.
# Os 10 primeiros viram a liga de base (na selecao eles vem primeiro, em ordem
# alfabetica); os outros 10 ficam para os veteranos sem clube do site.
NOMES_CONHECIDOS_B = [
    "Bahia", "Ceará", "Goiás", "Atlético Paranaense", "Vila Nova", "CRB",
    "Atlético MG", "Criciúma", "Fortaleza EC", "Brasiliense FC",
    "América-RN", "ABC", "Grêmio Barueri", "Ponte Preta", "Marília", "Avaí",
    "Gama", "São Caetano", "Santo André", "CA Bragantino",
]


def _ler_times_b() -> list:
    """A ordem da Serie B do jogo gravada pela calibracao ([] se nao calibrou)."""
    try:
        with open(ARQUIVO_TIMES_B, encoding="utf-8") as f:
            lista = json.load(f)
    except (OSError, ValueError):
        return []
    return [str(t) for t in lista] if isinstance(lista, list) else []


TIMES_B = _ler_times_b()


# Os 10 primeiros da Serie B do jogo (na ordem da tela de selecao) sao a liga
# de base; os outros 10 guardam os veteranos sem clube.
TIMES_NA_BASE = 10


def eh_da_base(nome: str) -> bool:
    """O time e um dos 10 da liga de base?"""
    alvo = normalizar(nome)
    return any(normalizar(t) == alvo for t in TIMES_B[:TIMES_NA_BASE])


def times_da_liga(liga: str) -> list:
    if liga == LIGA_A:
        return TIMES
    if liga == LIGA_B:
        return TIMES_B
    raise ValueError(f"Liga deve ser 'A' ou 'B', recebi '{liga}'.")


def todos_os_times() -> list:
    """Os times das duas ligas, sem repetir (a Serie B do jogo tambem tem
    Corinthians, Juventude e Parana, que jogam pela liga A)."""
    return list(dict.fromkeys(TIMES + TIMES_B))


def ligas_do_time(nome: str) -> list:
    """Em quais ligas do jogo o time aparece (pode ser nas duas)."""
    alvo = normalizar(nome)
    return [liga for liga in LIGAS
            if any(normalizar(t) == alvo for t in times_da_liga(liga))]


def liga_do_time(nome: str) -> str:
    """A liga em que o script escolhe o time. Quem esta nas duas joga pela A:
    e la que os times do site estao."""
    ligas = ligas_do_time(nome)
    if not ligas:
        raise ValueError(
            f"Time '{nome}' nao esta na lista. Os validos sao:\n  "
            + ", ".join(todos_os_times())
            + ("" if TIMES_B else
               "\n(A Serie B do jogo ainda nao foi calibrada: python calibrar_times.py casa b)")
        )
    return ligas[0]


def indice_do_time(nome: str, liga: str = None) -> int:
    """Diz em que posicao da lista da liga o time esta (0 = primeiro).

    Aceita o nome com ou sem acento, maiusculo ou minusculo, para voce nao
    precisar digitar "Grêmio" com acento toda vez. Sem `liga`, usa a liga em
    que o time e escolhido (liga_do_time).
    """
    if liga is None:
        liga = liga_do_time(nome)
    alvo = normalizar(nome)
    lista = times_da_liga(liga)
    for i, time in enumerate(lista):
        if normalizar(time) == alvo:
            return i
    raise ValueError(
        f"Time '{nome}' nao esta na liga {liga} do jogo. Os validos sao:\n  "
        + ", ".join(lista)
    )


def nome_oficial(nome: str) -> str:
    """O nome como esta na lista, com acento: 'gremio' -> 'Grêmio'.

    Serve para o nome do video sair bonito mesmo que em JOGOS o time tenha
    sido digitado sem acento.
    """
    liga = liga_do_time(nome)
    return times_da_liga(liga)[indice_do_time(nome, liga)]


def serie_do_time(nome: str):
    """'A', 'B', ou None para os times que so completam a liga do PES."""
    time = nome_oficial(nome)
    if time in SERIE_A:
        return "A"
    if time in SERIE_B:
        return "B"
    return None


def time_do_site(nome: str):
    """O time da lista que o site chama de `nome`, ou None se nao achar.

    O site nem sempre usa o nome do PES: "Internacional" e "Inter",
    "Juventude" e "EC Juventude". Vale o nome igual; senao, um que comeca o
    outro ("inter" / "internacional") ou e a ultima palavra dele ("juventude" /
    "ec juventude") - desde que so UM time da lista sirva, para nao chutar.
    """
    alvo = normalizar(nome)
    lista = todos_os_times()
    for time in lista:
        if normalizar(time) == alvo:
            return time
    parecidos = [time for time in lista
                 if _um_contem_o_outro(normalizar(time), alvo)]
    return parecidos[0] if len(parecidos) == 1 else None


def _um_contem_o_outro(a: str, b: str) -> bool:
    curto, longo = sorted((a, b), key=len)
    return longo.startswith(curto) or longo.endswith(" " + curto)


def normalizar(texto: str) -> str:
    """Tira acentos e deixa minusculo: 'São Paulo' -> 'sao paulo'."""
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return sem_acento.strip().lower()


def apelido(nome: str) -> str:
    """Nome seguro para usar em nome de arquivo: 'São Paulo' -> 'sao_paulo'."""
    return normalizar(nome).replace(" ", "_")


if __name__ == "__main__":
    print(f"{len(TIMES)} times cadastrados:\n")
    for i, time in enumerate(TIMES):
        serie = serie_do_time(time) or "-"
        print(f"  [{i:2d}]  {time:14s}  serie {serie}  ->  arquivo: {apelido(time)}.png")
    print(f"\nSerie B do jogo: {len(TIMES_B)} times"
          + ("" if TIMES_B else " (ainda nao calibrada)"))
    for i, time in enumerate(TIMES_B):
        print(f"  [{i:2d}]  {time:20s}  ->  arquivo: times_b/{apelido(time)}.png")
