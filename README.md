# Portal capixaba de notícias escrito por IA (Expresso ES / 027 em Pauta)

Um portal de notícias completo que funciona sozinho. A cada hora, um robô:

1. **Coleta** as manchetes de cerca de 25 feeds RSS (g1, Folha, BBC Brasil, ge, Tecmundo, Agência Brasil, Agência Câmara…).
2. **Escreve** as matérias com o Claude, em três formatos:
   - **Resumo**: nota curta própria, com crédito e botão "Ler a matéria completa" no veículo original.
   - **Fonte pública**: matéria completa reescrita a partir de agências que permitem reprodução com crédito (Agência Brasil, Agência Câmara).
   - **Explicador original**: a IA escolhe um assunto coberto por vários veículos e escreve um texto que cruza as versões.
3. **Publica** um site estático rápido com home, 9 editorias, páginas de matéria, busca, RSS e sitemap.

O foco é o Espírito Santo: as fontes capixabas (A Gazeta, Tribuna Online, Folha Vitória) têm prioridade, a IA distribui cada notícia entre Grande Vitória, Interior, Política ES, Economia ES e Esporte capixaba, e esse bloco abre a home. O nome do portal se troca em `config.yaml` → `portal.nome`.

**Publicidade:** o site tem 6 espaços de banner (topo, 2 laterais, meio da home, dentro das matérias e rodapé) e uma página "Anuncie". Em `config.yaml` → `publicidade`, cada espaço pode ficar como reserva "Anuncie aqui", receber um banner próprio (imagem + link) ou o código do Google AdSense.

Tudo roda de graça no GitHub (Actions + Pages). Você só paga o uso da API do Claude.

---

## Colocar no ar (cerca de 15 minutos)

1. **Crie a chave da IA** em https://console.anthropic.com → *API Keys*. Coloque um limite de gasto mensal em *Billing → Limits*.
2. **Crie um repositório** no GitHub (pode ser público ou privado) e envie esta pasta para ele.
3. No repositório, vá em **Settings → Secrets and variables → Actions → New repository secret**:
   nome `ANTHROPIC_API_KEY`, valor = sua chave.
4. **Fotos (gratuito):** em https://unsplash.com/oauth/applications crie um aplicativo, copie a "Access Key" e
   cadastre outro secret com o nome `UNSPLASH_ACCESS_KEY`. Sem ela, o site usa só as capas desenhadas.
5. Em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions** e salve
   (o robô precisa disso para guardar as matérias novas no repositório).
6. Em **Settings → Pages → Build and deployment → Source**, escolha **GitHub Actions**.
7. Em **Actions → Robô do Expresso ES → Run workflow**, rode a primeira vez. Depois ele roda sozinho a cada hora.
8. Domínio: em **Settings → Pages → Custom domain**, digite `esexpresso.com.br`, salve e depois marque **Enforce HTTPS**. Edite `config.yaml` → `portal.url` com o endereço que o GitHub Pages mostrar (ex.: `https://seuusuario.github.io/pulso`).

Para usar um domínio próprio (ex.: `pulso.com.br`), configure em **Settings → Pages → Custom domain**.

## Rodar no seu computador

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sua-chave       # no Windows: set ANTHROPIC_API_KEY=sua-chave
python -m pulso.robo                     # coleta e escreve
python -m pulso.gerar_site               # gera a pasta publico/
python -m http.server -d publico 8000    # abra http://localhost:8000
```

Para testar sem gastar: `python -m pulso.robo --simular` (gera textos de teste sem IA).
Para ver só o visual: `python -m pulso.gerar_site --dados data/exemplo.json`.

## Personalizar

Tudo fica em `config.yaml`:

- **Nome e slogan** do portal (`portal.nome`, `portal.slogan`).
- **Editorias e cores**: adicione ou remova à vontade.
- **Fontes**: inclua qualquer feed RSS, indicando a editoria e o tipo (`resumo` ou `oficial`).
  Use `oficial` **apenas** para fontes cuja licença permite reprodução (confira no site de cada uma).
- **Custo**: `max_resumos_por_execucao`, `max_oficiais_por_execucao`, `max_originais_por_execucao`.

O visual está em `pulso/estatico/estilo.css` e `pulso/templates/`.

## Quanto custa

Com os limites padrão (até 12 resumos, 6 matérias de fonte pública e 2 explicadores por hora), o portal publica
algumas centenas de matérias por dia. O custo depende do preço atual dos modelos. Confira em
https://www.anthropic.com/pricing e comece com um limite baixo no Console. Para gastar menos, reduza os limites
acima ou mude o `cron` do workflow para rodar a cada 2 ou 3 horas (`17 */2 * * *`).

## Cuidados importantes

- **Direitos autorais**: o robô não copia matérias de outros veículos. Ele publica só resumos curtos com
  link para o original, e reescreve na íntegra apenas fontes públicas que permitem reprodução com crédito.
  Não use fotos de outros veículos; as capas são ondas geradas pelo próprio site.
- **Erros da IA**: a IA é instruída a usar só fatos das fontes e a pular material insuficiente, mas pode errar.
  Cada matéria mostra suas fontes, e a página "Como o Pulso funciona" deixa claro que o conteúdo é escrito por IA.
- **Feeds**: endereços de RSS mudam. Se uma fonte parar, o robô só a ignora e registra um aviso no log da Action.

## Estrutura

```
config.yaml              configurações (nome, editorias, fontes, limites)
pulso/coleta.py          lê os feeds RSS
pulso/redator.py         prompts e chamadas ao Claude
pulso/robo.py            orquestra coleta → redação → data/artigos.json
pulso/gerar_site.py      gera o site estático em publico/
pulso/templates/         HTML das páginas
pulso/estatico/          CSS
.github/workflows/       automação de hora em hora
data/                    matérias publicadas e memória do robô
```
