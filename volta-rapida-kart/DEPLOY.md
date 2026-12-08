# Colocar o Volta Rápida no ar

O app precisa de um servidor Python ligado. Vercel e Netlify não servem para Streamlit.

## Opção 1 — Streamlit Community Cloud (grátis, recomendada para começar)

1. Crie uma conta em https://github.com e um repositório novo (ex.: `volta-rapida`).
2. No repositório: **Add file › Upload files** e arraste todo o conteúdo desta pasta
   (app.py, core, ui, viz, config, data, .streamlit, requirements.txt…). Clique em **Commit**.
3. Entre em https://share.streamlit.io com a conta do GitHub.
4. **Create app › Deploy a public app from GitHub**: escolha o repositório, branch `main`,
   arquivo `app.py`. Em **Advanced settings**, Python **3.13**. Clique em **Deploy**.
5. Em 2–3 minutos sai um link `https://<nome>.streamlit.app`, que abre no celular.

Para atualizar: envie os arquivos novos no GitHub; o app se atualiza sozinho.

## Opção 2 — Render (grátis no início; bom para quando houver assinantes)

1. Mesmo repositório do GitHub.
2. https://render.com › **New › Blueprint** › escolha o repositório (ele lê o `render.yaml`).
3. Sai um link `https://volta-rapida.onrender.com`. No plano grátis o app "dorme" depois de
   15 min sem uso e leva ~1 min para acordar.

## No celular (iPhone e Android)

Abra o link no Safari (iPhone) ou Chrome (Android) › **Compartilhar / ⋮ › Adicionar à Tela de Início**.
Fica com ícone, como um app. O arquivo do MyChron é enviado pelo botão **»** no canto superior esquerdo.

## Limites atuais (antes de vender)

- Anotações e nomes de curvas ficam salvos no servidor e são **compartilhados por todos** os usuários;
  no Streamlit Cloud eles **somem** quando o app reinicia. Para assinantes: login + banco de dados.
- Sem login nem pagamento ainda (próxima etapa do plano de negócio).
