# ADR-0020: Init do Postgres por script shell idempotente, um banco e um usuário por contexto

- **Status:** proposto (implementado na issue #43; pendente de aprovação por quem responde pelo projeto)
- **Data:** 2026-12-25
- **Decisores:** o isolamento (um banco e um usuário por contexto) é a [D-21](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto), decidida pelo Tech Lead por delegação e aprovada por quem responde pelo projeto em 2026-11-25; a escolha do mecanismo e os detalhes abaixo são do dev-engineer, para revisão do Tech Lead

## Contexto

A D-21 decidiu: mesma instância Postgres, **bancos separados e usuário próprio por banco** (`study`/`study_app`, `memory`/`memory_app` com a extensão `vector`, `langfuse`/`langfuse_app`), cada serviço recebendo só a sua credencial. Isso reduz o residual do AM-19 (código comprometido da `agent-api` lendo a tabela de questões e os campos proibidos) para **baixo**. A issue #43 entrega o que cria isso. A #44 (Compose) vai montar o resultado; a #30 (Mem0) e a #22 (study-api) já assumem os nomes. O D-32 fixa o Langfuse v2, que precisa do seu banco.

Restrições: segredos só por variável de ambiente (RNF-03, RNF-21); a imagem é `pgvector/pgvector:pg16` (RC-01); o mecanismo de init da imagem oficial só roda na **primeira criação do volume**; o ambiente alvo é local e depois AWS ([ADR-0011](0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md)), onde o Postgres pode ser um RDS (o script, nesse caso, seria rodado à mão).

## Decisão

1. **Um script shell** em `infra/postgres-init/01-create-databases.sh`, montado em `/docker-entrypoint-initdb.d/`, que usa `psql` e `\gexec`. Roda sozinho na primeira criação do volume e pode ser **reexecutado** à mão: é idempotente.
2. **Nomes fixos** de bancos e usuários (iguais aos da D-21, dos LLDs e do threat model); **senhas por variável de ambiente**: `STUDY_DB_PASSWORD`, `MEMORY_DB_PASSWORD`, `LANGFUSE_DB_PASSWORD`. Nada de senha no repositório; o `infra/.env.example` só traz marcadores.
3. **Validação antes de qualquer mudança:** senha ausente, vazia ou só com espaços, ou **repetida entre usuários**, aborta com mensagem que nomeia a variável (sem mostrar valor), código 1, e o contêiner não sobe com o init pela metade.
4. **Mínimo privilégio:** os três usuários são `LOGIN` sem superusuário, `CREATEDB`, `CREATEROLE`, replicação nem `BYPASSRLS`; cada um é **dono** do seu banco (cria tabelas, o que migrações, Mem0 e Langfuse exigem). `CONNECT` revogado de `PUBLIC` em cada banco e também **sempre** em `template1`, em `postgres` e no `POSTGRES_DB` (qualquer que seja, sem tocar nos três bancos da aplicação).
5. **`vector` só no `memory`**, criada pelo superusuário (a extensão não é *trusted*); o `memory_app` só a usa.
6. **Reexecutar corrige:** atributos, dono e `REVOKE` são reaplicados sempre, a senha é reaplicada (permite **rotacionar senha** sem recriar o volume) e **toda pertinência de papel dos três usuários é removida** (um `GRANT study_app TO memory_app` daria ao `memory_app` o `CONNECT` de dono do `study`). Alterações feitas por fora que o script não conhece (por exemplo `GRANT` de privilégios de tabela dentro de um banco) não são desfeitas.
7. **A senha chega ao `psql` por `\getenv`**, não por argumento de linha de comando nem por interpolação de shell: não aparece em `ps` e o `%L` faz o escape (aspas, `$`, espaços). O `ALTER ROLE` leva a senha na própria instrução; para que ela não vá ao log do servidor caso o comando falhe (o padrão, `log_min_error_statement = error`, registraria a instrução inteira), o script faz `SET log_min_error_statement = panic` só nessa sessão, antes do comando.
8. **Verificação reprodutível** em `infra/scripts/verify-postgres-init.sh`, fora da pasta de init (a imagem executaria qualquer `.sh` que estivesse nela).

## Alternativas consideradas

### Alternativa A: arquivo `.sql` em `initdb.d` com `CREATE ROLE ... PASSWORD '...'`
- **Prós:** mais simples de ler.
- **Contras:** SQL puro não lê variável de ambiente, então a senha teria de estar no arquivo (viola RNF-03) ou ser substituída por `envsubst`/`sed` antes, o que reintroduz um passo de shell e o risco de escape; sem validação prévia; idempotência desajeitada (`CREATE ROLE IF NOT EXISTS` não existe; exigiria bloco `DO` e `CREATE DATABASE` não roda em bloco).

### Alternativa B: migrações pelas próprias aplicações (cada serviço cria o seu banco)
- **Prós:** nenhum passo de infraestrutura.
- **Contras:** o serviço precisaria de credencial de administrador para criar banco e papel, o oposto do isolamento da D-21; extensão `vector` exigiria superusuário.

### Alternativa C: instâncias Postgres separadas, ou mesmo banco com esquemas
- Descartadas na D-21: instâncias separadas custam memória sem ganho para 1 a 3 alunos; mesmo banco com mesmas credenciais isola só por convenção. Esquemas separados no mesmo banco com papéis diferentes isolam menos (o `CONNECT` e o catálogo são compartilhados).

### Alternativa D: Terraform/Ansible provisionando papéis e bancos
- **Prós:** serviria também ao RDS na AWS.
- **Contras:** peso de ferramenta para o ambiente local; a infraestrutura em nuvem não é aplicada por padrão ([ADR-0011](0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md)). O mesmo script pode ser rodado contra um RDS (com `POSTGRES_USER` e conexão apontados para ele) quando chegar a hora.

## Consequências

### Positivas
- Em um volume novo, bancos, usuários, isolamento e extensão nascem prontos e idênticos em qualquer máquina.
- O AM-19 cai para residual baixo: com a credencial do `memory`, não se entra no `study`.
- Idempotente e verificável: 104 verificações automatizadas com Docker real (`verify-postgres-init.sh`), incluindo idempotência, rotação de senha, correção de desvios (privilégio, `CONNECT`, dono, pertinência de papel, inclusive de outro grantor), entradas inválidas, `POSTGRES_USER` e `POSTGRES_DB` fora do padrão e a prova (por mutante) de que a senha não vai ao log quando o `ALTER ROLE` falha.
- Falha alta e cedo: imagem sem pgvector, variável ausente e senha repetida derrubam o init em vez de deixar um banco meio criado.

### Negativas e riscos
- **O init só roda na primeira criação do volume.** Trocar a senha no `.env` depois não muda o banco; é preciso reexecutar o script ou recriar o volume (apaga dados). Documentado no README e no `.env.example`.
- **Nomes fixos:** trocar `study`, `memory` ou `langfuse` exige editar o script e os serviços.
- **Dono do banco:** os usuários são donos e podem alterar/apagar objetos do próprio banco. Aceito: é o que as migrações exigem; o isolamento é entre bancos, não dentro de cada um.
- **Rede vs. loopback:** a imagem aceita `trust` em socket local e `127.0.0.1` dentro do contêiner (`docker exec` já é acesso administrativo). A senha vale pela rede, que é como os serviços entram. A verificação testa pela rede de propósito.
- **Senhas em variável de ambiente** ficam visíveis a quem inspeciona o contêiner (`docker inspect`); para além do ambiente local, usar um gerenciador de segredos (RNF-03, ADR-0011).
- **Extensão `vector` fixada pela imagem** (no teste, a imagem `pgvector/pgvector:pg16` baixada em 2026-12-25 trouxe `vector` 1.0.0). Atualizar a imagem não atualiza a extensão em um volume antigo (`ALTER EXTENSION vector UPDATE`, manual).
- Não cobre backup, retenção nem TLS entre os serviços e o Postgres (fora do escopo da #43).
