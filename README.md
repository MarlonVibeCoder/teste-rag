# teste-rag: perguntas sobre seus PDFs com Llama ou Claude

Este projeto é um **RAG** (Retrieval-Augmented Generation) bem simples em Python.
Você coloca PDFs numa pasta, o script cria um índice e depois você faz perguntas
em português. A resposta usa só o que está nos seus documentos e diz de qual
arquivo e página tirou a informação.

Quem escreve a resposta pode ser:

- **Llama, pelo Ollama** (padrão): grátis, roda no seu computador, sem chave.
- **Claude**, pela API da Anthropic: respostas melhores, mas precisa de créditos.

## Como funciona

1. **Ler**: o script lê o texto de cada PDF da pasta `docs/`.
2. **Dividir**: o texto é cortado em trechos de cerca de 1000 caracteres.
3. **Embeddings**: cada trecho vira um vetor de números que representa o
   significado dele. Isso é feito no seu computador, de graça, com um modelo que
   entende português.
4. **Índice**: os vetores e os trechos são salvos na pasta `indice/`.
5. **Perguntar**: sua pergunta também vira um vetor, o script acha os 5 trechos
   mais parecidos e envia esses trechos junto com a pergunta para o Llama
   (ou para o Claude).

## Passo a passo no Windows

### 1. Instale o Python

Baixe o Python 3.10 ou mais novo em <https://www.python.org/downloads/>.
Na instalação, **marque a opção "Add python.exe to PATH"**.

Para conferir, abra o **PowerShell** e digite:

```powershell
python --version
```

### 2. Baixe o projeto

Com o Git instalado:

```powershell
git clone https://github.com/MarlonVibeCoder/teste-rag.git
cd teste-rag
```

(Ou baixe o ZIP pelo GitHub, botão **Code > Download ZIP**, extraia e abra o
PowerShell dentro da pasta.)

### 3. Crie e ative o ambiente virtual (venv)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Quando der certo, aparece `(.venv)` no começo da linha.

> Se aparecer um erro dizendo que a execução de scripts está desabilitada, rode
> este comando uma vez e depois tente ativar de novo:
>
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
>
> Se você usa o **Prompt de Comando (cmd)** em vez do PowerShell, ative com
> `.venv\Scripts\activate.bat`.

### 4. Instale as dependências

```powershell
pip install -r requirements.txt
```

Isso pode levar alguns minutos (o pacote de embeddings é grande).

### 5. Instale o Ollama e baixe o Llama

O Ollama é um programa gratuito que roda modelos de IA no seu próprio computador.

1. Baixe o instalador para Windows em <https://ollama.com/download> e instale.
   Depois de instalado, ele fica aberto em segundo plano (ícone de lhama perto
   do relógio).
2. Abra um PowerShell e baixe o modelo Llama 3.2 (cerca de 2 GB, só na primeira vez):

   ```powershell
   ollama pull llama3.2
   ```

3. Para conferir que funcionou:

   ```powershell
   ollama run llama3.2 "Diga oi em português"
   ```

> Se o seu PC for mais fraco (pouca memória), use o modelo menor
> `llama3.2:1b` (`ollama pull llama3.2:1b`) e troque `MODELO_OLLAMA` no começo do
> `rag.py` para `"llama3.2:1b"`. As respostas ficam mais simples, mas mais rápidas.

### 6. Coloque seus PDFs

Copie seus arquivos `.pdf` para a pasta `docs\`.

> PDFs escaneados (que são só imagem) não têm texto para ler. O script avisa
> quando isso acontece.

### 7. Crie o índice

```powershell
python rag.py indexar
```

Na primeira vez, o modelo de embeddings (cerca de 470 MB) é baixado da internet.
**Sempre que adicionar, trocar ou apagar PDFs, rode este comando de novo.**

### 8. Faça perguntas

Uma pergunta só:

```powershell
python rag.py perguntar "Qual é o prazo de entrega?"
```

Modo conversa (várias perguntas seguidas, digite `sair` para encerrar):

```powershell
python rag.py perguntar
```

Para ver quais trechos foram usados na resposta, acrescente `--trechos`:

```powershell
python rag.py perguntar "Qual é o prazo de entrega?" --trechos
```

Da próxima vez que abrir o PowerShell, basta entrar na pasta e ativar o venv
(passo 3) antes de usar. O Ollama precisa estar aberto.

### 9. (Opcional) Usar o Claude no lugar do Llama

Quando tiver créditos na API da Anthropic, dá para usar o Claude, que costuma dar
respostas melhores.

1. Crie uma chave em <https://console.anthropic.com/settings/keys>.
2. Copie o arquivo de exemplo:

   ```powershell
   copy .env.example .env
   ```

3. Abra o `.env` no Bloco de Notas (`notepad .env`) e troque `sua-chave-aqui`
   pela sua chave:

   ```
   ANTHROPIC_API_KEY=sk-ant-...
   ```

   O arquivo `.env` está no `.gitignore`, então **ele não vai para o GitHub**.
   Nunca coloque a chave direto no código.

4. Pergunte com `--com claude`:

   ```powershell
   python rag.py perguntar "Qual é o prazo de entrega?" --com claude
   ```

Para usar o Claude sempre, troque `PROVEDOR_PADRAO` para `"claude"` no começo do `rag.py`.

## Ajustes

No começo do `rag.py` há algumas configurações que você pode mudar:

| Configuração | O que faz |
|---|---|
| `TAMANHO_TRECHO` | Tamanho de cada trecho em caracteres |
| `SOBREPOSICAO` | Quantos caracteres se repetem entre trechos vizinhos |
| `QTD_TRECHOS` | Quantos trechos são enviados ao modelo por pergunta |
| `PROVEDOR_PADRAO` | `"ollama"` (grátis, local) ou `"claude"` (pago) |
| `MODELO_OLLAMA` | Qual modelo do Ollama responde (ex.: `llama3.2`, `llama3.2:1b`) |
| `MODELO_CLAUDE` | Qual modelo do Claude responde |

Se mudar `TAMANHO_TRECHO` ou `SOBREPOSICAO`, rode `python rag.py indexar` de novo.

## Problemas comuns

- **`python` não é reconhecido**: reinstale o Python marcando "Add python.exe to PATH".
- **`Não consegui falar com o Ollama`**: abra o Ollama pelo menu Iniciar e tente de novo.
- **`O modelo ... não está instalado no Ollama`**: rode `ollama pull llama3.2`.
- **Resposta muito lenta**: normal na primeira pergunta (o modelo está carregando).
  Se continuar lento, use o `llama3.2:1b` (veja o passo 5).
- **`Falta a chave da API`** (só com `--com claude`): confira se o arquivo `.env` existe na pasta do projeto
  e tem a linha `ANTHROPIC_API_KEY=...`.
- **`Índice não encontrado`**: rode `python rag.py indexar` antes de perguntar.
- **Respostas dizendo que não achou a informação**: use `--trechos` para ver o que
  foi encontrado. Tente reformular a pergunta ou aumentar `QTD_TRECHOS`.

## Arquivos

```
rag.py            o script
requirements.txt  bibliotecas necessárias
.env.example      modelo do arquivo de chave (só para o Claude)
docs/             coloque seus PDFs aqui
indice/           criado pelo "indexar" (não vai para o GitHub)
```
