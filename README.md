# Ofertas Auto 🚗

Bot que garimpa ofertas automotivas na Shopee, confere o histórico de preços e publica as melhores num canal do Telegram com link de afiliado. Roda sozinho no GitHub Actions a cada 30 minutos, sem precisar de PC ligado.

## Como funciona

1. **Coleta**: busca na API de afiliados da Shopee as palavras-chave de `config.py`.
2. **Filtro**: descarta produto com avaliação baixa, poucas vendas, preço fora da faixa ou palavra excluída.
3. **Score (0–100)**: desconto (real, comparando com o histórico, ou o anunciado pela loja enquanto não há histórico), avaliação, vendas e comissão.
4. **Publicação**:
   - score ≥ 70 → posta direto no canal;
   - score entre 50 e 69 → vai para o seu chat privado com o bot, para você revisar e encaminhar se gostar.
5. **Memória**: cada execução salva os preços em `data/ofertas.db`, e o mesmo produto não é repostado por 7 dias (a não ser que o preço caia mais 10%).

Posts só saem entre 7h e 23h (horário de Brasília). Fora disso, o bot só coleta preços.

## Secrets (Settings → Secrets and variables → Actions → New repository secret)

| Nome | O que é |
|---|---|
| `SHOPEE_APP_ID` | App ID da seção Open API do painel de afiliado da Shopee |
| `SHOPEE_SECRET` | Secret da mesma seção |
| `TELEGRAM_TOKEN` | Token do bot, gerado pelo @BotFather |
| `TELEGRAM_CANAL` | `@nome_do_canal` (o bot precisa ser administrador do canal) |
| `TELEGRAM_ADMIN` | O id numérico do seu chat privado (veja abaixo) |

**Como descobrir o `TELEGRAM_ADMIN`**: mande qualquer mensagem para o seu bot e depois abra no navegador `https://api.telegram.org/bot<SEU_TOKEN>/getUpdates`. O número em `"chat":{"id": ...}` é o seu id.

## Como testar (Actions → Bot de ofertas → Run workflow)

- **fonte = amostra, modo teste = desmarcado**: envia posts de teste só para o seu chat privado. Serve para conferir o Telegram antes de a API da Shopee ser liberada.
- **fonte = shopee, modo teste = marcado**: busca produtos de verdade, mas só mostra no log, sem publicar.
- **fonte = shopee, modo teste = desmarcado**: igual à execução automática.

As execuções agendadas publicam de verdade. Enquanto os Secrets da Shopee não estiverem cadastrados, elas apenas terminam sem fazer nada.

## Ajustes

Tudo fica em `config.py`: palavras-chave, avaliação mínima, faixa de preço, limites de score e posts por execução.

## Custo

Zero. Repositório privado tem 2.000 minutos grátis por mês no GitHub Actions, e o bot usa cerca de 1 minuto por execução (~1.440 min/mês). Se um dia passar do limite, mude o agendamento para a cada 40 ou 60 minutos em `.github/workflows/bot.yml`.
