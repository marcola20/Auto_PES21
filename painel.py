"""
painel.py  --  Auto_PES21

O painel no navegador, para usar o projeto sem abrir codigo: monta a fila de
jogos pelas rodadas do site, ajusta o caminhos.ini e roda os quatro passos
(rodar_jogos, extrair_eventos, enviar_resultados e youtube/upar_videos)
mostrando a saida na tela.

NAO substitui os scripts: so chama eles, do mesmo jeito que o terminal. Tudo
continua funcionando sem o painel.

So a biblioteca padrao do Python, para nao precisar instalar nada a mais. A
pagina (HTML, CSS e JS) fica na pasta painel/.

Uso:
  python painel.py                  -> abre http://127.0.0.1:8021 no navegador
  python painel.py --sem-navegador  -> so sobe o servidor
"""

# ==========================================================================
# CONFIGURACOES
# ==========================================================================

PORTA = 8021              # se estiver ocupada, tenta as proximas
PORTAS_A_TENTAR = 10
SEGUNDOS_ESPERAR_OUTRO_PAINEL = 15   # porta ocupada: espera o painel que esta subindo

# O site fica numa hospedagem gratuita que dorme: a primeira chamada pode
# levar quase um minuto para acordar o servidor.
SEGUNDOS_TIMEOUT_SITE = 90

ARQUIVO_FILA = "fila_jogos.json"            # a fila montada no painel
ARQUIVO_CONTROLE = "resultados_enviados.json"   # do enviar_resultados.py
ARQUIVO_PLANO_YOUTUBE = "plano_youtube.json"    # o que a aba YouTube manda subir
EXTENSOES_VIDEO = (".mp4", ".mkv", ".mov", ".avi")

# ==========================================================================

import codecs
import configparser
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import certificados  # noqa: F401  (HTTPS com os certificados do certifi)
import atualizar
import gravacao
import times

PASTA_PROJETO = Path(__file__).resolve().parent
PASTA_PAGINA = PASTA_PROJETO / "painel"
ARQUIVO_INI = PASTA_PROJETO / "caminhos.ini"
EXEMPLO_INI = PASTA_PROJETO / "caminhos.exemplo.ini"

# Os campos do caminhos.ini que a pagina mostra, na ordem da tela.
CAMPOS_INI = [
    ("caminhos", "pasta_pes"),
    ("caminhos", "pasta_sider"),
    ("caminhos", "pasta_videos"),
    ("site", "url"),
    ("site", "token"),
    ("site", "base_jogadores"),
    ("youtube", "chrome"),
    ("youtube", "edicao"),
    ("youtube", "temporada"),
]

# Os scripts rodam com o python.exe mesmo quando o painel foi aberto pelo
# atalho (pythonw.exe, sem janela preta): o pythonw nao tem terminal, e a saida
# dos scripts e justamente o que o painel mostra.
_pythonw = Path(sys.executable)
if _pythonw.name.lower() == "pythonw.exe" and _pythonw.with_name("python.exe").is_file():
    PYTHON = str(_pythonw.with_name("python.exe"))
else:
    PYTHON = sys.executable

# Para o atalho achar um painel ja aberto em vez de abrir outro.
ID_DO_PAINEL = "auto_pes21"

TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".png": "image/png",
         ".svg": "image/svg+xml", ".ico": "image/x-icon"}


# --------------------------------------------------------------------------
# caminhos.ini
# --------------------------------------------------------------------------
# Leio o .ini aqui mesmo em vez de importar caminhos.py: aquele modulo para o
# programa (sys.exit) se uma pasta estiver vazia - justo o que o painel
# precisa deixar voce consertar.

def ler_ini() -> configparser.ConfigParser:
    if not ARQUIVO_INI.exists():
        shutil.copyfile(EXEMPLO_INI, ARQUIVO_INI)
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(ARQUIVO_INI, encoding="utf-8")
    return ini


def valor_ini(ini, secao: str, chave: str) -> str:
    return ini.get(secao, chave, fallback="").strip().strip('"')


def expandir(caminho: str) -> Path:
    return Path(caminho).expanduser()


def gravar_ini(novos: dict) -> None:
    """Troca so os valores, linha a linha, e mantem os comentarios do arquivo.

    novos: {(secao, chave): valor}. Chave que nao existe entra no fim da
    secao dela; secao que nao existe entra no fim do arquivo.
    """
    with open(ARQUIVO_INI, encoding="utf-8", newline="") as f:
        texto = f.read()
    quebra = "\r\n" if "\r\n" in texto else "\n"     # o Bloco de Notas grava \r\n
    linhas = texto.splitlines()
    secao = None
    ultima_da_secao = {}          # secao -> indice da ultima linha com conteudo
    feitos = set()
    for i, linha in enumerate(linhas):
        m = re.match(r"\s*\[(.+?)\]\s*$", linha)
        if m:
            secao = m.group(1).strip()
            ultima_da_secao[secao] = i
            continue
        if secao and linha.strip():
            ultima_da_secao[secao] = i
        m = re.match(r"\s*([A-Za-z_]+)\s*[=:]", linha)
        if m and not linha.lstrip().startswith(("#", ";")):
            chave = (secao, m.group(1).lower())
            if chave in novos:
                linhas[i] = f"{chave[1]} = {novos[chave]}"
                feitos.add(chave)

    # De baixo para cima, para os indices de cima continuarem valendo.
    faltam = [c for c in novos if c not in feitos]
    for secao in sorted({s for s, _ in faltam if s in ultima_da_secao},
                        key=lambda s: -ultima_da_secao[s]):
        posicao = ultima_da_secao[secao] + 1
        for s, chave in faltam:
            if s == secao:
                linhas.insert(posicao, f"{chave} = {novos[(s, chave)]}")
                posicao += 1
    for secao in dict.fromkeys(s for s, _ in faltam if s not in ultima_da_secao):
        linhas += ["", f"[{secao}]"]
        linhas += [f"{chave} = {novos[(s, chave)]}" for s, chave in faltam if s == secao]

    temporario = ARQUIVO_INI.with_suffix(".tmp")
    with open(temporario, "w", encoding="utf-8", newline="") as f:
        f.write(quebra.join(linhas) + quebra)
    os.replace(temporario, ARQUIVO_INI)


def conferir_config(ini) -> dict:
    """O que da para conferir sem rodar nada: os arquivos estao onde deviam?"""
    pes = valor_ini(ini, "caminhos", "pasta_pes")
    sider = valor_ini(ini, "caminhos", "pasta_sider")
    videos = valor_ini(ini, "caminhos", "pasta_videos")
    base = valor_ini(ini, "site", "base_jogadores")

    def arquivo(pasta, nome):
        if not pasta:
            return {"ok": False, "texto": "vazio"}
        achou = (expandir(pasta) / nome).is_file()
        return {"ok": achou, "texto": f"achei o {nome}" if achou else f"nao achei o {nome} nesta pasta"}

    def pasta_existe(pasta):
        if not pasta:
            return {"ok": False, "texto": "vazio"}
        achou = expandir(pasta).is_dir()
        return {"ok": achou, "texto": "pasta encontrada" if achou else "essa pasta nao existe"}

    # Sem o arquivo, o extrair_eventos.py baixa a base do GitHub do site.
    if base and expandir(base).is_file():
        conf_base = {"ok": True, "texto": "arquivo encontrado"}
    else:
        conf_base = {"ok": None, "texto": ("arquivo nao encontrado: " if base else "vazio: ")
                     + "o extrator baixa a base do GitHub do site"}

    chrome = valor_ini(ini, "youtube", "chrome")
    if chrome:
        achou = expandir(chrome).is_file()
        conf_chrome = {"ok": achou, "texto": "achei o Chrome" if achou else "nao achei esse arquivo"}
    else:
        conf_chrome = {"ok": None, "texto": "vazio: o script procura o Chrome sozinho"}

    def numero(chave):
        valor = valor_ini(ini, "youtube", chave)
        if valor.isdigit():
            return {"ok": True, "texto": "vai no nome das playlists"}
        return {"ok": False, "texto": "preencha com um numero: sem ele o YouTube nao sobe"}

    return {
        "pasta_pes": arquivo(pes, "PES2021.exe"),
        "pasta_sider": arquivo(sider, "sider.exe"),
        "pasta_videos": pasta_existe(videos),
        "url": {"ok": bool(valor_ini(ini, "site", "url")) or None,
                "texto": "preenchido" if valor_ini(ini, "site", "url") else "vazio: sem rodadas do site e sem envio"},
        "token": {"ok": bool(valor_ini(ini, "site", "token")) or None,
                  "texto": "guardado" if valor_ini(ini, "site", "token") else "vazio: so da para simular o envio"},
        "base_jogadores": conf_base,
        "chrome": conf_chrome,
        "edicao": numero("edicao"),
        "temporada": numero("temporada"),
    }


def config_para_pagina() -> dict:
    ini = ler_ini()
    valores = {chave: valor_ini(ini, secao, chave) for secao, chave in CAMPOS_INI}
    # O token nunca volta para a pagina: ela so fica sabendo se ele existe.
    valores["token"] = ""
    return {"valores": valores, "conferencia": conferir_config(ini),
            "arquivo": str(ARQUIVO_INI)}


# --------------------------------------------------------------------------
# Site da liga
# --------------------------------------------------------------------------

class ErroDoSite(Exception):
    pass


def endereco_do_site(url: str) -> str:
    """So o comeco do endereco: 'https://site.com/liga/3' -> 'https://site.com'.

    A API fica sempre na raiz do site, e o site devolve a PAGINA dele (HTML,
    codigo 200) para qualquer caminho que nao conhece. Quem cola o link da
    barra do navegador numa tela do site recebia pagina em vez de dados.
    (O caminhos.py tem a mesma funcao: o painel nao importa ele.)"""
    url = url.strip().strip('"')
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    partes = urllib.parse.urlsplit(url)
    return f"{partes.scheme}://{partes.netloc}" if partes.netloc else url


def pedir_ao_site(caminho: str):
    url = endereco_do_site(valor_ini(ler_ini(), "site", "url"))
    if not url:
        raise ErroDoSite("A url do site esta vazia. Preencha na aba Configuracao.")
    try:
        with urllib.request.urlopen(url + caminho, timeout=SEGUNDOS_TIMEOUT_SITE) as resposta:
            texto = resposta.read().decode("utf-8", errors="replace")
        try:
            return json.loads(texto)
        except ValueError:
            raise ErroDoSite(f"{url} mandou uma pagina em vez dos dados. Confira a url na aba "
                             "Configuracao: e so o endereco do site, ex.: https://cbfv-app.onrender.com")
    except urllib.error.HTTPError as erro:
        raise ErroDoSite(f"O site respondeu com erro {erro.code}.")
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        motivo = getattr(erro, "reason", erro)
        raise ErroDoSite(f"Nao consegui falar com o site ({motivo}).")


def nomes_na_pasta_de_videos() -> set:
    """Nomes (sem extensao) de video e .json na pasta de videos, sem as subpastas.

    So a raiz: Enviados/ guarda jogos antigos, e o mesmo confronto pode ter
    se repetido em outra competicao.
    """
    pasta = expandir(valor_ini(ler_ini(), "caminhos", "pasta_videos"))
    if not pasta.is_dir():
        return set()
    return {p.stem for p in pasta.iterdir()
            if p.is_file() and p.suffix.lower() in EXTENSOES_VIDEO + (".json",)}


def nome_do_video(casa: str, fora: str) -> str:
    """O nome que o rodar_jogos.renomear_video() da ao video, sem extensao."""
    return f"{casa} vs {fora}"


# Fases do mata-mata no site (enum FaseKnockout), na ordem do chaveamento.
FASES_MATA_MATA = [
    ("Play-in", {1, 2, 3}),
    ("Playoff", {11, 12, 13, 14}),
    ("Quartas de final", {4, 5, 6, 7}),
    ("Semifinal", {8, 9}),
    ("Final", {10}),
]


def partida_para_pagina(casa_site: str, fora_site: str, jogada: bool,
                        gols_casa, gols_fora, wo: bool, na_pasta: set) -> dict:
    casa = times.time_do_site(casa_site)
    fora = times.time_do_site(fora_site)
    if not casa or not fora:
        situacao = "sem_time"
    elif jogada:
        situacao = "jogado"
    elif nome_do_video(casa, fora) in na_pasta:
        situacao = "gravado"
    else:
        situacao = "pendente"
    return {
        "casa_site": casa_site, "fora_site": fora_site,
        "casa": casa, "fora": fora, "situacao": situacao,
        "placar": f"{gols_casa} x {gols_fora}" if jogada and gols_casa is not None else None,
        "wo": wo,
    }


def rodadas_da_liga(liga_id: str) -> list:
    rodadas = pedir_ao_site(f"/api/liga/{urllib.parse.quote(liga_id)}/rodadas")
    # O mata-mata (Copa) fica fora das rodadas: o jogo so vira partida quando o
    # resultado chega, entao antes disso ele so existe no chaveamento.
    mata_mata = pedir_ao_site(f"/api/liga/{urllib.parse.quote(liga_id)}/knockout") or []
    do_mata_mata = {k["partidaId"] for k in mata_mata if k.get("partidaId")}
    na_pasta = nomes_na_pasta_de_videos()
    resultado = []
    for rodada in rodadas:
        # A partida do mata-mata ja criada aparece tambem numa rodada: fica so na fase dela.
        jogos = [p for p in rodada.get("partidas") or [] if p.get("partidaId") not in do_mata_mata]
        if not jogos and rodada.get("partidas"):
            continue
        partidas = [partida_para_pagina(p["timeCasaNome"], p["timeForaNome"],
                                        p.get("status") == 2 or p.get("isWO"),
                                        p.get("golsCasa"), p.get("golsFora"),
                                        bool(p.get("isWO")), na_pasta)
                    for p in jogos]
        resultado.append({
            "numero": rodada.get("numero"), "titulo": rodada.get("titulo"),
            "data": rodada.get("dataHora"), "partidas": partidas,
        })
    # Fase nova no site que o painel ainda nao conhece aparece com o nome que
    # o site da, em vez de sumir calada (foi o que aconteceu com o Playoff).
    conhecidas = set().union(*(fases for _, fases in FASES_MATA_MATA))
    novas = [(k.get("faseLabel") or f"Fase {k['fase']}", {k["fase"]}) for k in mata_mata
             if k.get("fase") is not None and k["fase"] not in conhecidas]
    for nome, fases in novas + FASES_MATA_MATA:
        # So os jogos com os dois times definidos (a semi espera as quartas).
        jogos = sorted((k for k in mata_mata
                        if k.get("fase") in fases and k.get("timeCasaNome") and k.get("timeForaNome")),
                       key=lambda k: k["fase"])
        if not jogos:
            continue
        # Em andamento = empatou e espera os penaltis: o jogo ja foi simulado.
        partidas = [partida_para_pagina(k["timeCasaNome"], k["timeForaNome"],
                                        bool(k.get("vencedorId")) or k.get("partidaStatus") in (1, 2),
                                        k.get("golsCasa"), k.get("golsFora"), False, na_pasta)
                    for k in jogos]
        resultado.append({"numero": None, "titulo": nome, "data": None, "partidas": partidas})
    return resultado


# --------------------------------------------------------------------------
# Fila e pasta de videos
# --------------------------------------------------------------------------

def ler_fila() -> list:
    caminho = PASTA_PROJETO / ARQUIVO_FILA
    if not caminho.exists():
        return []
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except ValueError:
        return []


def gravar_fila(fila: list) -> list:
    limpa = []
    for jogo in fila:
        casa, fora = times.nome_oficial(jogo["casa"]), times.nome_oficial(jogo["fora"])
        limpa.append({"casa": casa, "fora": fora,
                      "competicao": (jogo.get("competicao") or None),
                      "rodada": jogo.get("rodada")})
    caminho = PASTA_PROJETO / ARQUIVO_FILA
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(json.dumps(limpa, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporario, caminho)
    return limpa


def fila_para_pagina() -> list:
    na_pasta = nomes_na_pasta_de_videos()
    return [dict(j, gravado=nome_do_video(j["casa"], j["fora"]) in na_pasta)
            for j in ler_fila()]


def situacao_dos_jogadores(pasta: Path, dados: dict):
    """Se o .json saiu sem as estatisticas de algum time, por que: None
    (tem os dois times, ou o jogo nao tem pasta de fotos), "sem_fotos" (a
    pasta existe mas os .png nao chegaram) ou "reler" (as fotos estao la:
    o botao "Ler jogadores" resolve). A pasta e Jogadores/<video> <data>,
    como no ler_jogadores.pasta_do_video (importar o extrator aqui pesaria)."""
    jogadores = dados.get("jogadores") or {}
    if jogadores.get("casa") and jogadores.get("fora"):
        return None
    try:
        data = datetime.fromisoformat(dados["gravado_em"]).strftime("%Y-%m-%d %H.%M.%S")
        fotos = next(p for p in (pasta / "Jogadores").iterdir()
                     if p.is_dir() and p.name.endswith(data))
    except (KeyError, TypeError, ValueError, OSError, StopIteration):
        return None
    return "reler" if any(fotos.glob("time*.png")) else "sem_fotos"


def situacao_dos_videos() -> dict:
    """Cada jogo da raiz da pasta de videos e em que passo ele esta."""
    pasta = expandir(valor_ini(ler_ini(), "caminhos", "pasta_videos"))
    if not pasta.is_dir():
        return {"pasta": str(pasta), "existe": False, "jogos": []}

    controle_arq = PASTA_PROJETO / ARQUIVO_CONTROLE
    try:
        controle = json.loads(controle_arq.read_text(encoding="utf-8")) if controle_arq.exists() else {}
    except ValueError:
        controle = {}

    jogos = {}
    for p in sorted(pasta.iterdir(), key=lambda p: p.stat().st_mtime):
        if not p.is_file():
            continue
        sufixo = p.suffix.lower()
        if sufixo not in EXTENSOES_VIDEO and sufixo != ".json":
            continue
        jogo = jogos.setdefault(p.stem, {"nome": p.stem, "video": None, "json": None})
        if sufixo in EXTENSOES_VIDEO:
            jogo["video"] = p.name
            continue
        info = {"arquivo": p.name, "status": None, "placar": None, "avisos": [], "envio": None}
        try:
            dados = json.loads(p.read_text(encoding="utf-8"))
            c, f = dados.get("casa") or {}, dados.get("fora") or {}
            info["status"] = dados.get("status")
            info["placar"] = f"{c.get('time')} {c.get('gols')} x {f.get('gols')} {f.get('time')}"
            info["avisos"] = dados.get("avisos") or []
            info["jogadores"] = situacao_dos_jogadores(pasta, dados)
        except (OSError, ValueError) as erro:
            info["status"] = "ilegivel"
            info["avisos"] = [f"nao consegui ler o .json: {erro}"]
        anotado = controle.get(p.name)
        if anotado:
            mesmo = anotado.get("hash") == hashlib.sha256(p.read_bytes()).hexdigest()
            info["envio"] = "enviado" if mesmo else "mudou"
            info["enviado_em"] = anotado.get("enviado_em")
        jogo["json"] = info

    return {"pasta": str(pasta), "existe": True, "jogos": list(jogos.values())}


# --------------------------------------------------------------------------
# Tarefa em andamento (um script por vez)
# --------------------------------------------------------------------------

TAREFAS = {
    "rodar":   {"titulo": "Rodar jogos", "script": "rodar_jogos.py"},
    "extrair": {"titulo": "Extrair eventos", "script": "extrair_eventos.py"},
    "jogadores": {"titulo": "Ler jogadores", "script": "extrair_eventos.py"},
    "enviar":  {"titulo": "Enviar resultados", "script": "enviar_resultados.py"},
    "youtube": {"titulo": "Subir no YouTube", "script": "youtube/upar_videos.py"},
    "youtube_login": {"titulo": "Entrar na conta do canal", "script": "youtube/login.py"},
    "youtube_importar": {"titulo": "Trazer do RPA_Youtube", "script": "youtube/importar_rpa.py"},
    "youtube_atribuir": {"titulo": "Atribuir links no site", "script": "atribuir_videos.py"},
    "youtube_liberar": {"titulo": "Liberar vídeo para subir de novo", "script": "youtube/upar_videos.py"},
}


class Tarefa:
    """O script que esta rodando e o que ele ja escreveu.

    A saida e guardada em linhas, imitando o terminal: uma linha que termina
    em "\\r" (o "esperando... 12s" do rodar_jogos) e reescrita pela seguinte,
    em vez de virar uma cascata de linhas.
    """

    def __init__(self):
        self.trava = threading.Lock()
        self.numero = 0
        self.nome = None
        self.titulo = None
        self.processo = None
        self.linhas = []
        self.provisoria = False
        self.resto = ""
        self.codigo = None
        self.parada = False
        self.inicio = None
        self.fim = None

    def rodando(self) -> bool:
        return self.processo is not None and self.processo.poll() is None

    def iniciar(self, nome: str, argumentos: list) -> None:
        with self.trava:
            if self.rodando():
                raise RuntimeError(f"Ja tem uma tarefa rodando: {self.titulo}.")
            self.numero += 1
            self.nome, self.titulo = nome, TAREFAS[nome]["titulo"]
            self.linhas, self.provisoria, self.resto = [], False, ""
            self.codigo, self.parada = None, False
            self.inicio, self.fim = time.time(), None
            comando = [PYTHON, "-u", TAREFAS[nome]["script"], *argumentos]
            self._anotar(f"[painel] {' '.join(comando[2:])}\n")
            ambiente = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            self.processo = subprocess.Popen(
                comando, cwd=PASTA_PROJETO, env=ambiente,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._ler, args=(self.processo,), daemon=True).start()

    def _ler(self, processo) -> None:
        decodificador = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while True:
            pedaco = processo.stdout.read1(4096)
            if not pedaco:
                break
            with self.trava:
                self._anotar(decodificador.decode(pedaco))
        codigo = processo.wait()
        with self.trava:
            self._anotar(decodificador.decode(b"", final=True))
            if self.resto:
                self._anotar("\n")
            self.codigo = codigo
            self.fim = time.time()
            if self.parada:
                self._anotar("[painel] Parado por voce.\n")
        if self.parada and self.nome == "rodar":
            self._desligar_gravacao()

    def _desligar_gravacao(self) -> None:
        """O taskkill nao deixa o rodar_jogos.py parar a gravacao: paro por ele."""
        avisos = []
        try:
            pasta = expandir(valor_ini(ler_ini(), "caminhos", "pasta_videos"))
            certo = gravacao.desligar_se_ligada(Path(pasta), avisos.append)
        except (Exception, SystemExit) as erro:   # sem pydirectinput o teclado.py sai
            avisos.append(str(erro))
            certo = False
        with self.trava:
            for aviso in avisos:
                self._anotar(f"[painel] {aviso}\n")
            if not certo:
                self._anotar("[painel] ATENCAO: a gravacao pode ter ficado ligada. Confira no gravador (NVIDIA/AMD).\n")

    def _anotar(self, texto: str) -> None:
        self.resto += texto
        while True:
            m = re.search(r"\r\n|\n|\r", self.resto)
            if not m:
                return
            # Um "\r" no fim pode ser a metade de um "\r\n" que ainda vai chegar.
            if m.group() == "\r" and m.end() == len(self.resto):
                return
            linha = self.resto[:m.start()].rstrip()
            self.resto = self.resto[m.end():]
            if self.provisoria:
                self.linhas[-1] = linha
            else:
                self.linhas.append(linha)
            self.provisoria = m.group() == "\r"

    def parar(self) -> None:
        with self.trava:
            if not self.rodando():
                return
            self.parada = True
            pid = self.processo.pid
        # /T leva junto o que o script abriu (o ffmpeg do extrair_eventos).
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def estado(self, desde: int) -> dict:
        with self.trava:
            # A ultima linha que o cliente ja tem pode ter sido reescrita
            # ("\r"): mando de novo a partir dela.
            inicio = max(0, min(desde - 1, len(self.linhas)))
            return {
                "numero": self.numero, "nome": self.nome, "titulo": self.titulo,
                "rodando": self.rodando(), "codigo": self.codigo, "parada": self.parada,
                "inicio": self.inicio, "fim": self.fim,
                "desde": inicio, "linhas": self.linhas[inicio:],
            }


tarefa = Tarefa()


def iniciar_tarefa(pedido: dict) -> None:
    nome = pedido.get("tarefa")
    if nome not in TAREFAS:
        raise ValueError("Tarefa desconhecida.")
    argumentos = []
    if nome == "rodar":
        fila = ler_fila()
        if not fila:
            raise ValueError("A fila de jogos esta vazia.")
        argumentos = ["--auto", "--fila", ARQUIVO_FILA]
    elif nome == "jogadores":
        arquivo = Path(str(pedido.get("arquivo") or "")).name
        if not arquivo.lower().endswith(".json"):
            raise ValueError("Faltou o .json do jogo.")
        argumentos = ["--jogadores", arquivo]
    elif nome == "enviar" and pedido.get("simular"):
        argumentos = ["--simular"]
    elif nome == "youtube_importar" and pedido.get("pasta"):
        argumentos = [str(pedido["pasta"])]
    elif nome == "youtube_atribuir":
        # Sem chave: todos os que tem link novo. Com chave: so esse video.
        if pedido.get("link"):
            argumentos += ["--link", str(pedido["link"]).strip()]
        if pedido.get("simular"):
            argumentos.append("--simular")
        if pedido.get("chave"):
            argumentos += ["--", str(pedido["chave"])]
    elif nome == "youtube_liberar":
        # Como tarefa, e nao rota direta: o painel ja recusa se outra tarefa
        # (um upload ainda rodando) estiver em andamento.
        arquivo = str(pedido.get("arquivo") or "").strip()
        if not arquivo:
            raise ValueError("Faltou o vídeo.")
        argumentos = ["--liberar", arquivo]
    elif nome == "youtube":
        # As respostas que o upar_videos.py perguntaria no terminal; ele
        # confere tudo de novo (video ainda na pasta, rodada, horario).
        plano = pedido.get("plano")
        if not isinstance(plano, dict):
            raise ValueError("Faltou o plano do YouTube.")
        caminho = PASTA_PROJETO / ARQUIVO_PLANO_YOUTUBE
        caminho.write_text(json.dumps(plano, ensure_ascii=False, indent=2), encoding="utf-8")
        argumentos = ["--plano", ARQUIVO_PLANO_YOUTUBE]
        if pedido.get("simular"):
            argumentos.append("--simular")
    tarefa.iniciar(nome, argumentos)


def situacao_do_youtube() -> dict:
    """O que a aba YouTube precisa: competicoes e videos, pelo --listar do
    proprio upar_videos.py (assim a regra de quais videos podem subir fica
    num lugar so)."""
    resultado = subprocess.run(
        [PYTHON, "youtube/upar_videos.py", "--listar"],
        cwd=PASTA_PROJETO, capture_output=True, timeout=60,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    saida = resultado.stdout.decode("utf-8", errors="replace").strip()
    if resultado.returncode != 0:
        # O config.py para com sys.exit("ERRO: ...") quando falta algo no
        # caminhos.ini: essa mensagem e o que interessa mostrar.
        erro = resultado.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(saida or erro or "upar_videos.py --listar falhou")
    dados = json.loads(saida)
    dados["playwright"] = importlib.util.find_spec("playwright") is not None
    return dados


def links_do_youtube() -> list:
    """O que ja subiu, com o link e se ele ja esta no site (atribuir_videos.py --listar)."""
    resultado = subprocess.run(
        [PYTHON, "atribuir_videos.py", "--listar"],
        cwd=PASTA_PROJETO, capture_output=True, timeout=60,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    saida = resultado.stdout.decode("utf-8", errors="replace").strip()
    if resultado.returncode != 0:
        erro = resultado.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(saida or erro or "atribuir_videos.py --listar falhou")
    return json.loads(saida)


# --------------------------------------------------------------------------
# Atualizacao (atualizar.py)
# --------------------------------------------------------------------------
# A pagina pergunta ao abrir; o GitHub so e consultado de hora em hora.

MINUTOS_ENTRE_CONSULTAS_GITHUB = 60
_atualizacao = {"quando": 0.0, "info": None}
# main() olha isto quando o servidor para: True = abrir o painel de novo
# (a versao nova) em vez de so sair.
reabrir_depois = False


def situacao_da_atualizacao(forcar: bool = False) -> dict:
    agora = time.time()
    if forcar or _atualizacao["info"] is None or \
            agora - _atualizacao["quando"] > MINUTOS_ENTRE_CONSULTAS_GITHUB * 60:
        _atualizacao.update(quando=agora, info=atualizar.procurar())
    info = dict(_atualizacao["info"])
    info.pop("url", None)
    return info


def aplicar_atualizacao(servidor) -> str:
    """Troca o codigo pela versao nova e agenda o painel para reabrir.

    Segura a trava da tarefa o tempo todo: nenhum script comeca no meio da
    troca de arquivos."""
    global reabrir_depois
    with tarefa.trava:
        if tarefa.rodando():
            raise RuntimeError(f"{tarefa.titulo} esta rodando. Atualize quando terminar.")
        situacao_da_atualizacao(forcar=True)
        try:
            versao = atualizar.aplicar(_atualizacao["info"], falar=print)
        except atualizar.ErroAtualizacao as erro:
            raise RuntimeError(str(erro))
    reabrir_depois = True
    # Em outra thread: shutdown() espera este pedido terminar.
    threading.Thread(target=servidor.shutdown, daemon=True).start()
    return versao


def reabrir_painel() -> None:
    """Sobe o painel de novo (agora com o codigo novo), sem abrir outra aba:
    a pagina que ja esta aberta espera ele voltar e recarrega."""
    exe = Path(sys.executable)
    sem_janela = exe.with_name("pythonw.exe")
    exe = sem_janela if sem_janela.is_file() else exe
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(exe), str(PASTA_PROJETO / "painel.py"), "--sem-navegador"],
                     cwd=PASTA_PROJETO, creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def caminho_da_foto(pedido: str):
    """So deixa abrir os .png das pastas de diagnostico do projeto."""
    caminho = (PASTA_PROJETO / pedido).resolve()
    try:
        relativo = caminho.relative_to(PASTA_PROJETO)
    except ValueError:
        return None
    if caminho.suffix.lower() != ".png" or not relativo.parts[0].startswith("diagnostico"):
        return None
    return caminho if caminho.is_file() else None


# --------------------------------------------------------------------------
# Servidor
# --------------------------------------------------------------------------

class Pedido(BaseHTTPRequestHandler):
    server_version = "AutoPES21"

    def log_message(self, formato, *args):
        pass   # o terminal fica limpo; o que importa aparece na pagina

    # So responde a quem abriu pelo proprio PC. O painel roda scripts que
    # apertam teclas: uma pagina qualquer da internet nao pode chamar isso.
    def _origem_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _responder(self, codigo: int, corpo: bytes, tipo: str) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, dados, codigo: int = 200) -> None:
        self._responder(codigo, json.dumps(dados, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8")

    def _erro(self, mensagem: str, codigo: int = 400) -> None:
        self._json({"erro": mensagem}, codigo)

    def _corpo(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(tamanho).decode("utf-8") or "{}")

    def do_GET(self):
        if not self._origem_ok():
            return self._erro("Acesso so pelo proprio PC.", 403)
        url = urllib.parse.urlparse(self.path)
        consulta = urllib.parse.parse_qs(url.query)
        rota = url.path

        try:
            if rota == "/api/config":
                return self._json(config_para_pagina())
            if rota == "/api/ping":
                return self._json({"app": ID_DO_PAINEL, "versao": atualizar.versao_local()})
            if rota == "/api/atualizacao":
                return self._json(situacao_da_atualizacao(forcar="forcar" in consulta))
            if rota == "/api/youtube":
                return self._json(situacao_do_youtube())
            if rota == "/api/youtube/links":
                return self._json(links_do_youtube())
            if rota == "/api/times":
                return self._json(times.todos_os_times())
            if rota == "/api/competicoes":
                ligas = pedir_ao_site("/api/liga/ativas")
                return self._json([{"id": l["ligaId"], "nome": l["nome"]} for l in ligas])
            if rota == "/api/rodadas":
                return self._json(rodadas_da_liga(consulta.get("liga", [""])[0]))
            if rota == "/api/fila":
                return self._json(fila_para_pagina())
            if rota == "/api/videos":
                return self._json(situacao_dos_videos())
            if rota == "/api/tarefa":
                return self._json(tarefa.estado(int(consulta.get("desde", ["0"])[0])))
            if rota == "/foto":
                caminho = caminho_da_foto(consulta.get("p", [""])[0])
                if not caminho:
                    return self._erro("Foto nao encontrada.", 404)
                return self._responder(200, caminho.read_bytes(), "image/png")
        except ErroDoSite as erro:
            return self._erro(str(erro), 502)
        except (ValueError, subprocess.TimeoutExpired) as erro:
            return self._erro(str(erro), 500)

        # Arquivos da pagina.
        nome = "index.html" if rota == "/" else rota.lstrip("/")
        arquivo = (PASTA_PAGINA / nome).resolve()
        if arquivo.parent != PASTA_PAGINA or not arquivo.is_file():
            return self._erro("Nao encontrado.", 404)
        self._responder(200, arquivo.read_bytes(),
                        TIPOS.get(arquivo.suffix, "application/octet-stream"))

    def do_POST(self):
        # Exigir JSON tambem barra formularios de outros sites: o navegador
        # nao manda Content-Type application/json entre sites sem perguntar.
        if not self._origem_ok() or \
                not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._erro("Acesso so pelo proprio PC.", 403)
        rota = urllib.parse.urlparse(self.path).path
        try:
            pedido = self._corpo()
            if rota == "/api/config":
                novos = {}
                for secao, chave in CAMPOS_INI:
                    if chave not in pedido:
                        continue
                    valor = str(pedido[chave]).strip()
                    if "\n" in valor or "\r" in valor:
                        return self._erro(f"'{chave}' nao pode ter quebra de linha.")
                    # Token vazio = manter o que ja esta guardado.
                    if chave == "token" and not valor and not pedido.get("apagar_token"):
                        continue
                    if chave == "url":
                        valor = endereco_do_site(valor)
                    novos[(secao, chave)] = valor
                gravar_ini(novos)
                return self._json(config_para_pagina())
            if rota == "/api/fila":
                gravar_fila(pedido.get("fila") or [])
                return self._json(fila_para_pagina())
            if rota == "/api/tarefa":
                iniciar_tarefa(pedido)
                return self._json(tarefa.estado(0))
            if rota == "/api/tarefa/parar":
                tarefa.parar()
                return self._json({"ok": True})
            if rota == "/api/atualizar":
                return self._json({"versao": aplicar_atualizacao(self.server)})
            if rota == "/api/atalho":
                import criar_atalho
                return self._json({"caminho": str(criar_atalho.criar_atalho())})
            if rota == "/api/fechar":
                if tarefa.rodando():
                    if not pedido.get("forcar"):
                        return self._erro(f"{tarefa.titulo} ainda esta rodando.", 409)
                    tarefa.parar()
                # Em outra thread: shutdown() espera este pedido terminar.
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return self._json({"ok": True})
        except (ValueError, KeyError, RuntimeError, OSError) as erro:
            return self._erro(str(erro))
        return self._erro("Nao encontrado.", 404)


class Servidor(ThreadingHTTPServer):
    # No Windows, SO_REUSEADDR deixa DOIS programas ouvirem a mesma porta: um
    # segundo painel subiria calado em cima do primeiro. Sem ele, a porta
    # ocupada da erro e eu tento a proxima.
    allow_reuse_address = False
    daemon_threads = True


def avisar(mensagem: str) -> None:
    """print no terminal; aberto pelo atalho (pythonw, sem terminal), uma
    caixa de mensagem - senao o erro sumiria sem ninguem ver."""
    if sys.stdout is not None:
        print(mensagem)
        return
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, mensagem, "Auto PES21", 0x10)


def e_o_painel(porta: int, segundos: float) -> bool:
    """True se quem esta na porta e um painel deste projeto.

    Espera um pouco: com dois cliques seguidos no atalho, o primeiro painel
    ja pegou a porta mas ainda pode nao estar respondendo.
    """
    limite = time.time() + segundos
    while True:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/ping", timeout=1) as resposta:
                return json.loads(resposta.read()).get("app") == ID_DO_PAINEL
        except (OSError, ValueError):
            if time.time() >= limite:
                return False
            time.sleep(0.3)


def main() -> int:
    if sys.stdout is not None:
        sys.stdout.reconfigure(errors="replace")
    os.chdir(PASTA_PROJETO)      # os scripts procuram templates/ a partir daqui
    abrir = "--sem-navegador" not in sys.argv

    # Quem decide e a porta: o primeiro a pegar e o painel. Se ela ja esta com
    # um painel (clicou no atalho de novo), so abro o navegador nele - um
    # segundo painel nao veria a tarefa do primeiro. Se esta com outro
    # programa, tento a proxima.
    servidor = None
    for porta in range(PORTA, PORTA + PORTAS_A_TENTAR):
        try:
            servidor = Servidor(("127.0.0.1", porta), Pedido)
            break
        except OSError:
            if e_o_painel(porta, SEGUNDOS_ESPERAR_OUTRO_PAINEL):
                print(f"O painel ja esta aberto em http://127.0.0.1:{porta}")
                if abrir:
                    webbrowser.open(f"http://127.0.0.1:{porta}")
                return 0
    if servidor is None:
        avisar(f"ERRO: nenhuma porta livre entre {PORTA} e {PORTA + PORTAS_A_TENTAR - 1}.")
        return 1
    endereco = f"http://127.0.0.1:{servidor.server_address[1]}"
    # Sem terminal (atalho) estes print nao vao a lugar nenhum, e tudo bem.
    print("=" * 66)
    print("  AUTO_PES21  --  painel")
    print("=" * 66)
    print(f"\n  Aberto em {endereco}")
    print("  Deixe esta janela aberta enquanto usa o painel (Ctrl+C fecha).\n")
    if abrir:
        webbrowser.open(endereco)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("Fechando o painel.")
        if tarefa.rodando():
            print("ATENCAO: a tarefa que estava rodando foi interrompida junto.")
            tarefa.parar()
    if reabrir_depois:
        # Solta a porta antes: o painel novo precisa dela.
        servidor.server_close()
        print("Abrindo a versao nova do painel.")
        reabrir_painel()
    return 0


if __name__ == "__main__":
    sys.exit(main())
