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
- **GoPro (vídeo MP4 original)** — fonte principal. HERO5 a HERO11 e HERO13 (a HERO12 não tem GPS).
  - A telemetria (GPS, acelerômetro, giroscópio) é lida **no navegador** (`ui/gopro_reader/gpmf.js`):
    o vídeo não é enviado, só alguns KB de dados. Funciona no site hospedado e no celular, com vídeos de qualquer tamanho.
  - Use o arquivo **original do cartão** (GX010123.MP4). Vídeo que passou por app (CapCut, Quik, galeria,
    WhatsApp) perde a telemetria. No iPhone, escolha o arquivo pelo app Arquivos (não pela Fototeca).
  - Ligue o GPS da câmera: Preferências › Regional › GPS. Espere o sinal antes de sair do box.
  - Capítulos (GX01…, GX02…) da mesma gravação: selecione todos juntos.
  - Sem arquivo ainda? Marque "exemplo GoPro (simulado)".
- **Vídeo com velocímetro na tela** — para vídeo que passou por rede social/WhatsApp (sem telemetria), mas mostra
  velocímetro e mapa desenhados (ex.: GoPro Quik). O servidor lê os números da imagem (`core/overlay.py`):
  valores aproximados. No Streamlit Cloud precisa do `packages.txt` (instala o Tesseract).
- **MyChron (CSV do Race Studio)** — análise completa (velocidade, RPM, GPS, frenagem).
- **Minhas sessões** — todo arquivo aberto fica guardado (`data/library/`) para reabrir e comparar.

## Contas e planos
- 2 análises grátis ao criar a conta; depois pacotes de 5, 10 ou 15 análises ou planos semanal, mensal e anual (`config/plans.py`).
- Reabrir uma sessão já analisada não gasta análise; os exemplos são livres.
- `ACCESS_MODE` em `config/settings.py` (ou nos Secrets): `off`, `local` (teste) ou `supabase` (produção, `infra/supabase/schema.sql`).

## Telas
- **Resumo** — melhor volta, volta ideal, meta da próxima sessão, nota de consistência (0–100),
  foco da sessão, "faça estas 3 coisas", mapa de foco (trabalhar / repetir igual / manter) e relatório de 1 página
- **Curvas** — cada curva: o que está acontecendo, como melhorar, frenagem, mínima, melhor passagem x típica
- **Voltas** — tempos, setores S1/S2/S3 volta a volta (melhor setor em verde), anotações
- **Comparar** — mesma sessão ou **outra sessão / coach** (MyChron x GoPro também): mapa da diferença,
  volta combinada, curvas ordenadas pela perda, **replay** das duas voltas no mapa
- **Extras** — Minhas sessões, relatório completo, DNA do piloto, frenagem, telemetria detalhada,
  canais (várias voltas sobrepostas), tabela de curvas, pista e replay, arquivo e validação

## Estrutura
- `app.py` — monta a tela (Streamlit)
- `ui/` — identidade visual (`theme.py`), componentes e páginas
- `core/` — lógica: importação, voltas, anotações (e as próximas etapas)
- `config/settings.py` — parâmetros (ex.: limite de 107% para volta lenta)
- `data/samples/` — coloque aqui seus CSVs
- `data/notes/` — anotações do piloto por sessão (criado automaticamente)
- `integrations/` — reservado para IA de coaching (fase futura)
