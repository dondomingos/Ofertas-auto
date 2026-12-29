"""Configurações do bot de ofertas automotivas.

Ajuste aqui as palavras-chave, os filtros e os limites de postagem.
"""

# Palavras-chave buscadas na Shopee a cada execução (itens universais).
PALAVRAS_CHAVE = [
    # Carro - acessórios e gadgets
    "suporte celular carro",
    "carregador veicular",
    "aspirador automotivo",
    "compressor ar portatil pneu",
    "camera de re",
    "central multimidia",
    "lampada led farol",
    "organizador porta malas",
    "capa banco carro",
    # Limpeza e estética
    "shampoo automotivo",
    "pano microfibra automotivo",
    "cera automotiva",
    "kit lavagem carro",
    # Ferramentas
    "scanner obd2",
    "chave de impacto",
    "macaco hidraulico",
    "kit emergencia carro",
    # Moto
    "capa de chuva moto",
    "suporte celular moto",
    "bau moto",
    "luva motociclista",
    "capacete",
]

# Palavras que fazem o produto ser ignorado.
PALAVRAS_EXCLUIDAS = [
    "usado", "seminovo", "recondicionado", "peça original", "refil apenas",
]

# Quantos produtos buscar por palavra-chave (máx. 50 por página na API).
PRODUTOS_POR_BUSCA = 20

# Filtros mínimos para um produto ser considerado.
AVALIACAO_MINIMA = 4.5
VENDAS_MINIMAS = 30
PRECO_MINIMO = 15.0
PRECO_MAXIMO = 600.0

# Score (0 a 100): acima de SCORE_AUTO posta sozinho no canal;
# entre SCORE_REVISAO e SCORE_AUTO vai para o seu chat privado revisar.
SCORE_AUTO = 70
SCORE_REVISAO = 50

# Período de revisão total: até esta data (inclusive), NADA vai direto
# para o canal; tudo passa pelo seu chat privado. Apague a data ("")
# ou coloque uma data passada para liberar a postagem automática.
REVISAR_TUDO_ATE = "2027-01-05"

# Limites de postagem.
MAX_POSTS_POR_EXECUCAO = 3
MAX_REVISOES_POR_EXECUCAO = 3
MAX_REVISOES_POR_DIA = 15     # para não lotar o seu chat
DIAS_SEM_REPETIR = 7          # não reposta o mesmo produto antes disso...
QUEDA_PARA_REPOSTAR = 0.10    # ...a não ser que o preço caia mais 10%
HORA_INICIO_POSTS = 7         # horário de Brasília
HORA_FIM_POSTS = 23

# Histórico de preços guardado (dias).
DIAS_HISTORICO = 90
