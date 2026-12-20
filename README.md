# Literature Discord Bot

Bot em Python que consulta publicações do `r/Literature`, extrai menções explícitas a livros com expressões regulares, pesquisa edições disponíveis no Project Gutenberg por meio da Gutendex e publica links no Discord.

## Configuração

1. Crie uma aplicação/bot no Discord Developer Portal e convide-o ao servidor com permissões para visualizar o canal, enviar mensagens e incorporar links.
3. Crie credenciais de aplicação no Reddit para acesso de leitura (PRAW).
4. Copie `.env.example` para `.env` e preencha as credenciais reais.
5. Instale as dependências com `pip install -r requirements.txt`.
6. Execute `python -m bot`.

Use `/literature` no Discord para buscar livros recentes no `r/Literature` e publicar os resultados no canal configurado (ou no canal em que o comando foi usado).

O bot compartilha páginas e links de download disponibilizados pela Gutendex/Project Gutenberg; não redistribui arquivos protegidos por direitos autorais.

## Variáveis de ambiente

Consulte `.env.example`. Os valores do exemplo são fictícios e não autenticam em nenhum serviço.

## Limites e comportamento

- A busca é limitada por `MAX_REDDIT_POSTS` e `MAX_BOOKS_PER_RUN`.
- Apenas resultados retornados pela Gutendex são publicados.
- A aplicação não baixa nem armazena livros: publica links fornecidos pelo catálogo.
- A extração é determinística: reconhece títulos entre aspas, em itálico ou no padrão “título by autor”. Menções em linguagem natural sem esses formatos podem não ser identificadas.
