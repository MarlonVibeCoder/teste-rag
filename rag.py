"""
RAG simples: perguntas sobre seus PDFs usando o Llama (Ollama) ou o Claude.

Como funciona:
  1. "indexar"  -> lê os PDFs da pasta docs/, divide o texto em trechos,
                   gera um embedding (vetor numérico) para cada trecho e
                   salva tudo na pasta indice/.
  2. "perguntar" -> gera o embedding da pergunta, encontra os trechos mais
                   parecidos e manda esses trechos + a pergunta para o Llama
                   (pelo Ollama, grátis) ou para o Claude (pago).

Uso:
  python rag.py indexar
  python rag.py perguntar "Qual é o prazo de entrega?"
  python rag.py perguntar          (modo conversa: várias perguntas seguidas)
  python rag.py perguntar "..." --com claude   (usa o Claude em vez do Ollama)
"""

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

# ---------------------------------------------------------------------------
# Configurações (pode mudar à vontade)
# ---------------------------------------------------------------------------
PASTA_DOCS = Path("docs")
PASTA_INDICE = Path("indice")
ARQUIVO_VETORES = PASTA_INDICE / "vetores.npy"
ARQUIVO_TRECHOS = PASTA_INDICE / "trechos.json"

# Modelo de embeddings local e gratuito, que entende português.
# Na primeira vez ele é baixado da internet (cerca de 470 MB).
MODELO_EMBEDDINGS = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Quem escreve a resposta: "ollama" (grátis, roda no seu PC) ou "claude" (pago, pela API).
# Também dá para escolher na hora:  python rag.py perguntar --com claude
PROVEDOR_PADRAO = "ollama"

# Modelo do Ollama (precisa ter rodado antes:  ollama pull llama3.2)
MODELO_OLLAMA = "llama3.2"
URL_OLLAMA = "http://localhost:11434"

# Modelo do Claude (usado com --com claude).
MODELO_CLAUDE = "claude-opus-5-5"

TAMANHO_TRECHO = 1000  # caracteres por trecho
SOBREPOSICAO = 200  # caracteres repetidos entre um trecho e o próximo
QTD_TRECHOS = 5  # quantos trechos enviar ao Claude em cada pergunta


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def carregar_env(caminho: Path = Path(".env")) -> None:
    """Lê um arquivo .env simples (CHAVE=valor) e coloca no ambiente."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


_modelo = None


def modelo_embeddings():
    """Carrega o modelo de embeddings só uma vez (ele é pesado)."""
    global _modelo
    if _modelo is None:
        from sentence_transformers import SentenceTransformer

        print("Carregando modelo de embeddings (a primeira vez demora)...")
        _modelo = SentenceTransformer(MODELO_EMBEDDINGS)
    return _modelo


def gerar_embeddings(textos: list[str]) -> np.ndarray:
    # normalize_embeddings=True deixa os vetores com tamanho 1,
    # assim o "produto escalar" vira a similaridade de cosseno.
    return modelo_embeddings().encode(
        textos, normalize_embeddings=True, show_progress_bar=len(textos) > 20
    ).astype(np.float32)


# ---------------------------------------------------------------------------
# Passo 1: ler PDFs e dividir em trechos
# ---------------------------------------------------------------------------
def ler_pdf(caminho: Path) -> list[tuple[int, str]]:
    """Retorna uma lista de (número da página, texto da página)."""
    from pypdf import PdfReader

    leitor = PdfReader(caminho)
    paginas = []
    for numero, pagina in enumerate(leitor.pages, start=1):
        texto = (pagina.extract_text() or "").strip()
        if texto:
            paginas.append((numero, texto))
    return paginas


def dividir_em_trechos(texto: str) -> list[str]:
    """Divide um texto em pedaços de TAMANHO_TRECHO com SOBREPOSICAO."""
    texto = " ".join(texto.split())  # junta espaços e quebras de linha
    trechos = []
    inicio = 0
    while inicio < len(texto):
        fim = inicio + TAMANHO_TRECHO
        trechos.append(texto[inicio:fim])
        if fim >= len(texto):
            break
        inicio = fim - SOBREPOSICAO
    return trechos


def indexar() -> None:
    pdfs = sorted(PASTA_DOCS.glob("*.pdf"))
    if not pdfs:
        print(f"Nenhum PDF encontrado em '{PASTA_DOCS}/'. Coloque seus PDFs lá e rode de novo.")
        sys.exit(1)

    trechos = []  # cada item: {"arquivo", "pagina", "texto"}
    for pdf in pdfs:
        print(f"Lendo {pdf.name}...")
        paginas = ler_pdf(pdf)
        if not paginas:
            print(f"  Aviso: não achei texto em {pdf.name} (pode ser um PDF escaneado/imagem).")
        for numero, texto in paginas:
            for pedaco in dividir_em_trechos(texto):
                trechos.append({"arquivo": pdf.name, "pagina": numero, "texto": pedaco})

    if not trechos:
        print("Nenhum texto foi extraído dos PDFs.")
        sys.exit(1)

    print(f"Gerando embeddings para {len(trechos)} trechos...")
    vetores = gerar_embeddings([t["texto"] for t in trechos])

    PASTA_INDICE.mkdir(exist_ok=True)
    np.save(ARQUIVO_VETORES, vetores)
    ARQUIVO_TRECHOS.write_text(json.dumps(trechos, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Pronto! Índice salvo em '{PASTA_INDICE}/' ({len(pdfs)} PDF(s), {len(trechos)} trechos).")


# ---------------------------------------------------------------------------
# Passo 2: buscar trechos parecidos com a pergunta
# ---------------------------------------------------------------------------
def carregar_indice() -> tuple[np.ndarray, list[dict]]:
    if not ARQUIVO_VETORES.exists() or not ARQUIVO_TRECHOS.exists():
        print("Índice não encontrado. Rode primeiro:  python rag.py indexar")
        sys.exit(1)
    vetores = np.load(ARQUIVO_VETORES)
    trechos = json.loads(ARQUIVO_TRECHOS.read_text(encoding="utf-8"))
    return vetores, trechos


def buscar(pergunta: str, vetores: np.ndarray, trechos: list[dict], k: int = QTD_TRECHOS) -> list[dict]:
    vetor_pergunta = gerar_embeddings([pergunta])[0]
    similaridades = vetores @ vetor_pergunta  # similaridade de cosseno
    melhores = np.argsort(-similaridades)[:k]
    return [{**trechos[i], "score": float(similaridades[i])} for i in melhores]


# ---------------------------------------------------------------------------
# Passo 3: mandar os trechos + a pergunta para o modelo que escreve a resposta
# ---------------------------------------------------------------------------
INSTRUCOES = (
    "Você é um assistente que responde perguntas sobre documentos do usuário. "
    "Use apenas os trechos fornecidos entre as tags <trechos>. "
    "Se a resposta não estiver nos trechos, diga claramente que não encontrou "
    "essa informação nos documentos. Responda em português, de forma clara e direta, "
    "e cite as fontes no formato [arquivo, página X]."
)


def montar_mensagem(pergunta: str, encontrados: list[dict]) -> str:
    contexto = "\n\n".join(
        f'<trecho arquivo="{t["arquivo"]}" pagina="{t["pagina"]}">\n{t["texto"]}\n</trecho>'
        for t in encontrados
    )
    return f"<trechos>\n{contexto}\n</trechos>\n\nPergunta: {pergunta}"


class ErroResposta(Exception):
    """Erro com uma mensagem amigável para mostrar ao usuário."""


# --- Opção 1: Ollama (local e gratuito) ------------------------------------
def responder_ollama(pergunta: str, encontrados: list[dict]) -> str:
    import urllib.error
    import urllib.request

    corpo = json.dumps(
        {
            "model": MODELO_OLLAMA,
            "stream": False,
            "messages": [
                {"role": "system", "content": INSTRUCOES},
                {"role": "user", "content": montar_mensagem(pergunta, encontrados)},
            ],
        }
    ).encode("utf-8")
    pedido = urllib.request.Request(
        f"{URL_OLLAMA}/api/chat", data=corpo, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(pedido, timeout=600) as resposta:
            dados = json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode("utf-8", errors="replace")
        if erro.code == 404:
            raise ErroResposta(
                f"O modelo '{MODELO_OLLAMA}' não está instalado no Ollama. "
                f"Rode:  ollama pull {MODELO_OLLAMA}"
            )
        raise ErroResposta(f"Erro do Ollama ({erro.code}): {detalhe}")
    except urllib.error.URLError:
        raise ErroResposta(
            "Não consegui falar com o Ollama. Ele está instalado e aberto? "
            "(veja o passo 5 do README)"
        )
    return dados["message"]["content"].strip()


# --- Opção 2: Claude (pago, pela API da Anthropic) -------------------------
def responder_claude(pergunta: str, encontrados: list[dict]) -> str:
    import anthropic

    carregar_env()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise ErroResposta(
            "Falta a chave da API. Crie o arquivo .env (veja o README) ou defina ANTHROPIC_API_KEY."
        )
    cliente = anthropic.Anthropic()  # lê a chave de ANTHROPIC_API_KEY
    try:
        resposta = cliente.beta.messages.create(
            model=MODELO_CLAUDE,
            max_tokens=16000,
            system=INSTRUCOES,
            messages=[{"role": "user", "content": montar_mensagem(pergunta, encontrados)}],
            # Se o Claude recusar a pergunta por motivo de segurança,
            # a API tenta de novo automaticamente com outro modelo.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise ErroResposta("Chave da API inválida. Confira o valor de ANTHROPIC_API_KEY.")
    except anthropic.RateLimitError:
        raise ErroResposta("Muitas requisições ou sem créditos. Espere um pouco ou confira sua conta.")
    except anthropic.APIStatusError as erro:
        raise ErroResposta(f"Erro da API ({erro.status_code}): {erro.message}")
    except anthropic.APIConnectionError:
        raise ErroResposta("Não consegui conectar à API. Confira sua internet.")

    if resposta.stop_reason == "refusal":
        return "O Claude preferiu não responder a essa pergunta."
    return "".join(bloco.text for bloco in resposta.content if bloco.type == "text").strip()


RESPONDEDORES = {"ollama": responder_ollama, "claude": responder_claude}


def perguntar(pergunta: str | None, mostrar_trechos: bool, provedor: str) -> None:
    responder = RESPONDEDORES[provedor]
    vetores, trechos = carregar_indice()
    nome = f"Ollama ({MODELO_OLLAMA})" if provedor == "ollama" else f"Claude ({MODELO_CLAUDE})"

    def uma_pergunta(texto: str) -> None:
        encontrados = buscar(texto, vetores, trechos)
        if mostrar_trechos:
            print("\nTrechos usados:")
            for t in encontrados:
                print(f'  - {t["arquivo"]}, página {t["pagina"]} (similaridade {t["score"]:.2f})')
        print(f"\nPensando com {nome}...")
        try:
            print("\nResposta:\n" + responder(texto, encontrados) + "\n")
        except ErroResposta as erro:
            print(f"\n{erro}")

    if pergunta:
        uma_pergunta(pergunta)
        return

    print("Modo conversa. Digite sua pergunta (ou 'sair' para encerrar).")
    while True:
        try:
            texto = input("\nPergunta: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if texto.lower() in {"sair", "exit", "quit"}:
            break
        if texto:
            uma_pergunta(texto)


# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="RAG simples com PDFs (Ollama ou Claude)")
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("indexar", help="lê os PDFs de docs/ e cria o índice")
    p = sub.add_parser("perguntar", help="faz uma pergunta sobre os PDFs")
    p.add_argument("pergunta", nargs="?", help="a pergunta (sem ela, abre o modo conversa)")
    p.add_argument("--trechos", action="store_true", help="mostra quais trechos foram usados")
    p.add_argument(
        "--com",
        choices=sorted(RESPONDEDORES),
        default=PROVEDOR_PADRAO,
        help=f"quem escreve a resposta (padrão: {PROVEDOR_PADRAO})",
    )
    args = parser.parse_args()

    if args.comando == "indexar":
        indexar()
    else:
        perguntar(args.pergunta, args.trechos, args.com)


if __name__ == "__main__":
    # Evita erro de acentos no terminal do Windows
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
