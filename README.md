# Literature Discord Bot

Bot em Python que consulta publicações do `r/Literature`, extrai menções explícitas a livros com expressões regulares, pesquisa edições disponíveis no Project Gutenberg por meio da Gutendex e publica links no Discord.

## Configuração

1. Crie uma aplicação/bot no Discord Developer Portal e convide-o ao servidor com permissões para visualizar o canal, enviar mensagens e incorporar links.
2. Crie credenciais de aplicação no Reddit para acesso de leitura (PRAW).
3. Copie `.env.example` para `.env` e preencha as credenciais reais.
4. Instale as dependências com `pip install -r requirements.txt`.
5. Execute `python -m bot`.

Use `/literature` no Discord para buscar livros recentes no `r/Literature` e publicar apenas os que ainda não constam no histórico local.

O bot compartilha páginas e links de download disponibilizados pela Gutendex/Project Gutenberg; não redistribui arquivos protegidos por direitos autorais.

## Histórico de livros publicados

O histórico é persistido em SQLite e acessado pelo ORM SQLAlchemy 2.x. O schema é definido pelo modelo declarativo `PublishedBook` em `book_store.py`; a tabela `published_books` usa o ID numérico do Project Gutenberg como chave primária e uma constraint para impedir IDs não positivos.

O banco é criado automaticamente no caminho definido por `DATABASE_PATH` (padrão: `data/books.sqlite3`). Um livro só entra no histórico depois que o envio do respectivo embed ao Discord é concluído. Mantenha o arquivo SQLite entre implantações e faça backup dele para preservar o histórico. Se o arquivo for apagado, o bot perde o histórico de publicações.

A publicação é serializada dentro de uma única instância do bot para evitar comandos simultâneos duplicados. A chave primária também protege a persistência contra inserções duplicadas. Execute apenas uma instância do bot usando o mesmo banco SQLite.

## Variáveis de ambiente

Consulte `.env.example`. Os valores do exemplo são fictícios e não autenticam em nenhum serviço.

- `DATABASE_PATH`: caminho do arquivo SQLite. Padrão: `data/books.sqlite3`.
- `MAX_REDDIT_POSTS`: quantidade máxima de publicações analisadas.
- `MAX_BOOKS_PER_RUN`: limite de livros publicados por execução.
- `GUTENDEX_TIMEOUT_SECONDS`: timeout das consultas à Gutendex.

## Limites e comportamento

- A busca é limitada por `MAX_REDDIT_POSTS` e `MAX_BOOKS_PER_RUN`.
- Apenas resultados retornados pela Gutendex são publicados.
- A deduplicação é baseada no ID do Project Gutenberg, não no título; edições diferentes da mesma obra podem ter IDs distintos.
- A aplicação não baixa nem armazena livros: publica links fornecidos pelo catálogo.
- A extração é determinística: reconhece títulos entre aspas, em itálico ou no padrão “título by autor”. Menções em linguagem natural sem esses formatos podem não ser identificadas.

## Testes

Execute os testes do histórico com:

```bash
python -m unittest discover -s tests -v
```
