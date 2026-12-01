# Histórico climático — teste prático GnTech

API em Python para consultar observações climáticas armazenadas em PostgreSQL. A coleta usa o endpoint **Current Weather Data** da OpenWeather, com coordenadas dinâmicas e autenticação por chave de API. O histórico começa nas coletas realizadas pela aplicação; não é uma importação do histórico anterior do provedor.

## Arquitetura

```text
CLI de coleta -> OpenWeather -> validação -> PostgreSQL
                                              ^
                                              |
                                     FastAPI / Swagger
```

Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2 async, asyncpg, Alembic e HTTPX. Docker Compose executa a API, o banco e uma tarefa de migração. As dependências são fixadas em `uv.lock`.

A organização segue o projeto de referência `car_app`: configuração e sessão em `app/core`, entidades em `app/models`, contratos em `app/schemas` e rotas em `app/routers`. O cliente HTTP e o serviço de coleta têm módulos próprios porque também são usados pela CLI. Os nomes de domínio estão em português; os caminhos REST seguem o contrato definido para o teste.

## Executar com Docker

Pré-requisitos: Git, Docker Engine com Docker Compose v2 (ou Docker Desktop iniciado) e uma chave da OpenWeather para coletar dados reais.

```bash
git clone https://github.com/joaoguilherme23/teste-pratico-GnTech.git
cd teste-pratico-GnTech
```

Copie `.env.example` para `.env`:

```powershell
# PowerShell
Copy-Item .env.example .env
```

```bash
# Linux/macOS
cp .env.example .env
```

Edite o arquivo local: defina uma senha para `POSTGRES_PASSWORD` e preencha `OPENWEATHER_API_KEY`. O `.env` não deve ser enviado ao Git. Para evitar problemas de codificação na URL de conexão, use uma senha aleatória com letras e números neste ambiente de demonstração.

Crie sua chave na [OpenWeather](https://home.openweathermap.org/api_keys) e verifique se ela tem acesso ao [Current Weather Data](https://openweathermap.org/api/current). Uma chave recém-criada pode não funcionar imediatamente. A chave é necessária somente para a coleta; a API pode consultar dados já armazenados sem ela.

```bash
docker compose up --build -d
docker compose ps -a
```

O banco precisa ficar saudável e a tarefa de migração precisa terminar com sucesso antes de a API iniciar. A tarefa `migration` encerrada com código zero é esperada.

- Swagger: <http://localhost:8000/docs>
- OpenAPI: <http://localhost:8000/openapi.json>
- Aplicação ativa: <http://localhost:8000/health>
- Aplicação com acesso ao banco: <http://localhost:8000/ready>

## Coletar e consultar

Colete Florianópolis e São Paulo, por exemplo:

```bash
docker compose exec api python -m app.cli --latitude -27.5954 --longitude -48.5480
docker compose exec api python -m app.cli --latitude -23.5505 --longitude -46.6333
```

Os parâmetros são enviados ao provedor com `units=metric` e `lang=pt_br`. A resposta informa a localidade resolvida pela OpenWeather; as coordenadas armazenadas são as retornadas pelo provedor.

No Swagger, abra `GET /api/v1/weather-observations`, clique em **Try it out** e depois em **Execute**. Também é possível consultar por HTTP:

```bash
curl "http://localhost:8000/api/v1/weather-observations?limit=10&offset=0"
curl "http://localhost:8000/api/v1/weather-observations?cidade=Florian%C3%B3polis"
```

Use um ID retornado pela listagem para consultar `/api/v1/weather-observations/{id}`. Um ID inexistente retorna `404`.

| Rota | Comportamento |
| --- | --- |
| `GET /api/v1/weather-observations` | Lista paginada, filtros `cidade`, `cidade_id`, `inicio` e `fim` |
| `GET /api/v1/weather-observations/{id}` | Uma observação armazenada |
| `GET /health` | Verifica se a aplicação está ativa |
| `GET /ready` | Verifica acesso ao PostgreSQL |

As consultas não fazem chamadas à OpenWeather. A listagem usa `offset` e `limit` (máximo 100), ordenada por instante da observação decrescente e ID decrescente. Filtros de período exigem fuso horário, por exemplo `2026-12-01T00:00:00Z`. Se usar deslocamento positivo na query string, codifique `+` como `%2B` ou use o Swagger.

## Dados e consistência

Há uma tabela de domínio, `observacoes`; o Alembic mantém sua própria tabela de controle de versão.

| Campo | Significado |
| --- | --- |
| `id` | Identificador interno |
| `cidade_id`, `cidade`, `pais` | Identificação retornada pelo provedor |
| `provedor` | Origem dos dados: `openweather` |
| `latitude`, `longitude` | Coordenadas retornadas pelo provedor |
| `temperatura` | Graus Celsius |
| `umidade` | Percentual |
| `descricao` | Condição climática |
| `velocidade_vento` | Metros por segundo |
| `observado_em` | Instante da medição fornecido pela OpenWeather |
| `coletado_em` | Instante da primeira persistência na aplicação |

Datas são armazenadas com fuso horário e normalizadas em UTC. A restrição única `(cidade_id, observado_em)` impede duplicação da mesma observação. A inserção usa `ON CONFLICT DO NOTHING` e retorna o registro existente quando necessário, inclusive em coletas concorrentes. Repetir a coleta não altera a primeira observação salva; uma nova medição do provedor gera outro registro.

Timeout e tentativas limitadas protegem a coleta contra falhas de rede, respostas `429` e erros transitórios do provedor. Erros de credencial e payload inválido não são corrigidos com tentativas repetidas. Chaves, URLs autenticadas e mensagens internas do banco não são devolvidas ao cliente.

## Acesso a partir de outra máquina

Por padrão, a porta é publicada apenas em `127.0.0.1`. Para demonstrar acesso pela rede local, configure `API_HOST=0.0.0.0` no `.env` e recrie a API:

```bash
docker compose up -d api
```

Na outra máquina, acesse `http://IP-DA-MAQUINA:8000/docs`; permita a porta 8000 no firewall apenas para a rede de demonstração. O PostgreSQL não publica portas no host. Não é necessário hospedar a API na internet para esta entrega.

Os endpoints expõem somente dados climáticos públicos e não implementam contas de usuário. A operação que consome a cota da OpenWeather existe apenas na CLI. Uma implantação pública precisaria de HTTPS, limites de acesso e configuração operacional próprios.

## Operação

```bash
docker compose logs api migration
docker compose restart api db
docker compose down
```

O volume do PostgreSQL mantém os dados após reinício e `docker compose down`. Não use `docker compose down -v` se quiser preservar o histórico: essa opção remove o volume.

Problemas comuns:

- **Docker não conecta:** inicie o Docker Desktop ou o serviço Docker e confirme `docker version`.
- **Porta ocupada:** configure outra `API_PORT` no `.env` e ajuste a URL no navegador.
- **Coleta rejeitada:** confira a chave e o acesso ao produto Current Weather Data; não publique a chave em issues ou logs.
- **Listagem vazia:** execute uma coleta; o banco começa sem observações.
- **Migração falhou:** consulte `docker compose logs migration`. A API não deve iniciar antes da migração.
- **Senha alterada depois do primeiro uso:** alterar `.env` não troca a senha de um banco já inicializado no volume. Preserve a senha original ou faça a alteração administrada no PostgreSQL.

## Decisões de escopo

Coleta sob demanda e consulta são suficientes para os requisitos. Agendamento, frontend, cache e filas não fazem parte desta entrega. O projeto usa um banco relacional real também nos testes de persistência; testes unitários simulam o provedor externo para não consumir cota nem depender de sua disponibilidade.

## Desenvolvimento e testes

Instale [uv](https://docs.astral.sh/uv/getting-started/installation/) e execute:

```bash
uv sync --frozen
uv run ruff check .
uv run pytest -m "not integration"
```

Os testes de integração exigem um PostgreSQL descartável e dedicado cujo nome termine em `_test`. Para criar um com Docker:

```bash
docker run --rm -d --name gntech-test-db -e POSTGRES_USER=weather_test -e POSTGRES_PASSWORD=weather_test -e POSTGRES_DB=weather_test -p 127.0.0.1:55440:5432 postgres:16-alpine
docker exec gntech-test-db pg_isready -U weather_test -d weather_test
```

Aguarde o banco aceitar conexões. As credenciais acima são sintéticas e exclusivas do teste local. Configure as duas URLs na sessão do terminal:

```powershell
# PowerShell
$env:DATABASE_URL = 'postgresql+asyncpg://weather_test:weather_test@127.0.0.1:55440/weather_test'
$env:TEST_DATABASE_URL = $env:DATABASE_URL
```

```bash
# Linux/macOS
export DATABASE_URL='postgresql+asyncpg://weather_test:weather_test@127.0.0.1:55440/weather_test'
export TEST_DATABASE_URL="$DATABASE_URL"
```

```bash
uv run alembic upgrade head
uv run alembic check
uv run pytest
docker stop gntech-test-db
```

Ao parar esse container descartável, seus dados de teste são removidos. Não aponte `TEST_DATABASE_URL` para um banco de aplicação. Sem essa variável, os testes de integração são ignorados explicitamente. O GitHub Actions fornece PostgreSQL 16 dedicado e executa lint, migrações e a suíte completa a cada push e pull request.

Para executar a API fora do Docker, configure `DATABASE_URL` com um PostgreSQL acessível pelo host, aplique as migrações e use `uv run uvicorn app.main:app --reload`. O host `db` pertence à rede do Compose e não funciona diretamente no terminal do host. A chave de coleta continua sendo lida de `OPENWEATHER_API_KEY`.

## Roteiro de demonstração

1. Subir o Compose e mostrar `/health`, `/ready` e `/docs`.
2. Executar a CLI com duas localidades e consultar os registros pelo Swagger.
3. Repetir uma coleta e mostrar a reutilização do registro quando o provedor devolver a mesma observação.
4. Demonstrar os filtros e a paginação.
5. Reiniciar os serviços e confirmar que o histórico permanece.
6. Executar os testes e explicar a restrição de unicidade, a separação entre coleta e consulta e o tratamento de erros externos.

Uma chave ativa da OpenWeather é necessária para o passo 2. Os testes com respostas simuladas não comprovam autenticação nem disponibilidade do serviço externo real.

## Validação realizada

- 29 testes automatizados aprovados, incluindo integração com PostgreSQL 17 e concorrência entre primeiras inserções.
- Ruff aprovado; Alembic sem diferenças entre models e schema aplicado.
- Compose validado com PostgreSQL 16, migração concluída e API saudável.
- Swagger acessível, observação sintética preservada após reinício e removida após a verificação.
- Banco interrompido temporariamente: consultas e readiness retornaram `503`; a API se recuperou após o banco reiniciar.
- Imagem executada sem root e sem os arquivos locais `.env`, `.local` e `.venv`.

A coleta real foi tentada em 1º de dezembro de 2026, mas a OpenWeather retornou HTTP `401` (`Invalid API key`). Foi confirmado que o container carregou a mesma chave configurada no `.env`, sem espaços extras. A validação ponta a ponta com dados reais permanece pendente até o provedor aceitar uma credencial válida; os testes automatizados usam respostas simuladas da OpenWeather e PostgreSQL real para persistência. Nenhuma observação foi gravada nas tentativas recusadas. O ambiente é entregue sem observações sintéticas no banco da aplicação.

Referências: [OpenWeather](https://openweathermap.org/api/current), [FastAPI](https://fastapi.tiangolo.com/), [SQLAlchemy — ON CONFLICT](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#insert-on-conflict-upsert), [ordem de inicialização no Compose](https://docs.docker.com/compose/how-tos/startup-order/).
