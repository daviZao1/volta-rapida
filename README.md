# Volta Rápida Kart

Análise de telemetria de kart a partir de CSV do Race Studio (AiM / MyChron).

## Primeira vez (passo a passo, sem precisar saber programar)

1. **Instale o Python** (uma vez só): baixe em python.org/downloads.
   No Windows, na primeira tela do instalador marque **"Add Python to PATH"**.
2. **Descompacte** o `volta-rapida-kart.zip` numa pasta fácil (ex.: Documentos).
3. **Abra o terminal dentro da pasta**
   - Windows: abra a pasta `volta-rapida-kart`, clique na barra de endereço, digite `cmd` e Enter.
   - Mac: clique com o botão direito na pasta > "Novo Terminal na Pasta".
4. **Instale as bibliotecas** (uma vez só; copie e cole):
   ```
   python -m pip install -r requirements.txt
   ```
   (No Mac, se `python` não funcionar, use `python3`.)
5. **Abra o app**:
   ```
   python -m streamlit run app.py
   ```
   O navegador abre sozinho em http://localhost:8501. Para fechar: Ctrl+C no terminal.

Nas próximas vezes, só os passos 3 e 5.

## Conferir se está tudo certo (opcional)
```
python -m pytest -q
```
Deve terminar com "passed".

## Fontes de dados
- **MyChron (CSV do Race Studio)** — análise completa (velocidade, RPM, GPS, frenagem).
- **GoPro (vídeo MP4 original)** — HERO5 a HERO11 e HERO13 (a HERO12 não tem GPS). O app lê o GPS e o
  acelerômetro gravados dentro do vídeo, sem carregar o vídeo na memória; arquivos de 1–5 GB são lidos em segundos.
  - Use o arquivo **original do cartão** (GX010123.MP4). Vídeo exportado por app de edição (CapCut, Quik,
    galeria, WhatsApp) perde a telemetria.
  - Gravações longas são divididas pela câmera em capítulos (GX01…, GX02…): selecione todos.
  - Vídeos acima de 2 GB: copie para a pasta `data/videos` do app em vez de usar o botão de upload.
  - A pista é reconhecida pelo GPS se já foi analisada antes; a linha de chegada de uma sessão MyChron na
    mesma pista é reaproveitada (tempos de volta batem com o cronômetro).
  - Sem RPM; GPS da câmera é menos preciso (1–3 m) que o do MyChron.
- **MyChron + vídeo onboard** — anexe qualquer vídeo (mesmo editado) a uma sessão MyChron em
  "Vídeo onboard": informe em que segundo do vídeo uma volta cruza a linha e o vídeo acompanha o gráfico.

O vídeo toca dentro do app por um pequeno servidor local (porta 8765), só no seu computador.

## Telas
- **Relatório** — onde errou e como melhorar, curva a curva, com plano para a próxima sessão (baixa em .md)
- **Visão geral** — foco da próxima sessão, melhor volta x volta ideal, execução por curva e "faça estas 3 coisas"
- **DNA do piloto** — consistência, força e aplicação do freio, repetibilidade de frenagem e de traçado, janela de ritmo
- **Voltas** — registro, anotações do piloto (ajustes/calibragem), mapa de calor e perda de tempo
- **Pista** — replay de uma volta no mapa (desenho sincronizado ou satélite) e nomes das curvas
- **Frenagem** — zonas de frenagem, desaceleração, frenagem combinada (trail) e pontos de frenagem volta a volta
- **Telemetria** — duas voltas comparáveis: mapa + delta + curva a curva
- **Curvas** — cada curva em todas as voltas comparáveis
- **Arquivo** (botão na barra lateral) — colunas e validação do CSV

O mapa em desenho funciona sem internet (o app copia o plotly.js para `static/` na primeira execução).
O satélite e as fontes precisam de internet. As curvas da pista ficam em `data/tracks/<pista>.json`.

## Estrutura
- `app.py` — monta a tela (Streamlit)
- `ui/` — identidade visual (`theme.py`), componentes e páginas
- `core/` — lógica: importação, voltas, anotações (e as próximas etapas)
- `config/settings.py` — parâmetros (ex.: limite de 107% para volta lenta)
- `data/samples/` — coloque aqui seus CSVs
- `data/notes/` — anotações do piloto por sessão (criado automaticamente)
- `integrations/` — reservado para vídeo GoPro e IA de coaching (fases futuras)
