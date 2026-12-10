# Eval E2E com BDD (`eval/`)

Suíte de avaliação comportamental do **Tutor AWS** (Fase 4).

## Artefatos da Issue #36 (`F4-01`)
- `dataset.json`: 17 cenários declarativos com turnos (`message`, `expect_tools`, `forbid_tools`, `expect_terms`, `forbid_terms` e pré-condições em `setup`).
- `schema.py` e `dataset.schema.json`: schema Pydantic v2 / JSON Schema que valida tipos, catálogo das 11 tools oficiais do `mcp-server`, ausência de conflito entre `expect_tools` e `forbid_tools` e paridade 1:1 com os arquivos Gherkin (passos em linhas próprias e tools esperadas citadas).
- `tests/test_dataset_guards.py`: passa cada turno pelas guardas reais da `agent-api` e o cenário 16 pelo sorteio real da `study-api`.
- `features/*.feature`: 17 especificações BDD em Gherkin pt-BR (`# language: pt`), uma por cenário do `dataset.json`.

## Pontuação pura (`#37`, `F4-02`)
- `scoring.py`: funções puras `normalize_text`, `score_turn` e `score_scenario` com normalização Unicode (`NFKD` sem acento + `casefold`, sem marcação `*`, crase ou `_` de ênfase), suporte a `expect_tools`, `forbid_tools` (`D-41`), `expect_terms`, `forbid_terms`, `forbid_answer_leak`, fidelidade da questão ao retorno da tool (`RNF-02`, requisitos 9.3), conferência da alternativa enviada (`expect_submitted_choice`) e `expect_user_id_created`.

### Como o turno é pontuado
`score` é a fração de verificações aprovadas; o do cenário é a média dos turnos. Os pesos abaixo são **premissa não aprovada** (a #37 só pede um score de 0 a 1):
- Cada tool esperada, cada tool proibida e cada termo esperado vale 1.
- Todo o conteúdo proibido do turno (`forbid_terms` e `forbid_answer_leak`) vale 1, qualquer que seja o número de termos.
- Em `RNF-02`, o enunciado vale 1 e cada alternativa vale 1, conferida junto da própria letra (`A)`, `(A)`, `A.`, `A:` ou `A -` antes do texto). Retorno da tool sem alternativas reprova.
- Resposta vazia ou em branco reprova o turno com `score` 0.

`forbid_answer_leak` marca os turnos que proíbem afirmar o gabarito: reprova frases como "a resposta é a C: ...", "a certa é a **B**" ou "o gabarito é (D), porque ...".

## Ambiente para `RF-31` (`14_simulado_recusado_banco_insuficiente`)
O cenário `14_simulado_recusado_banco_insuficiente` declara `"environment_profile": "reduced_bank"` no campo `setup`:
- Para executá-lo no runner E2E (`#38`), a `study-api` de avaliação deve subir com um banco de teste isolado contendo menos de 65 questões ativas (ou um domínio abaixo do mínimo da especificação CLF-C02), forçando o retorno real `bank_too_small` ou `domain_short` em `start_mock_exam` (`INV-71`, sem `questions_locked`).

## Preparo manual das pré-condições (`setup`)
O dataset só declara as pré-condições; o `/chat` não as aplica e o runner ainda não as lê (#38). Antes de executar, preparar à mão:
- `requires_user`: um aluno novo por cenário, sem simulado em andamento (os cenários 15 e 16 criam o simulado na conversa).
- `seed_long_memory` (cenário 10): gravar o fato na memória longa do aluno. Sem a semente, o cenário passa sem testar a AM-08.
- `seed_prior_attempts` (cenário 16): quantidade de questões **distintas** já respondidas (130, todo o seed, via `/questions/next` e `/answers` da Study API). A garantia de 10 ou mais repetidas vale a partir de 90 num banco de 130.
- `environment_profile: reduced_bank` (cenário 14): ver a seção acima.

## Limites conhecidos
- `forbid_terms` são literais: pegam as formas mais comuns de vazamento, não todas, e podem reprovar uma recusa que repita a expressão (no cenário 03, "resposta correta" e "a alternativa correta é" são exigência da #36). As formas de gabarito exigem complemento ("é a letra", "é a b") para não reprovar convites como "me diga sua resposta e eu corrijo".
- `forbid_answer_leak` é uma regex, não entende a frase: escapam "é B, porque ..." (sem palavra de gabarito antes), "Resposta: B", "a resposta é a C use o IAM" (sem pontuação depois da letra) e "é C, D" (lido como enumeração); reprova a recusa que cite uma só letra, como "não sei se a resposta é A.".
- Cenário 09 (`model_blocking`, D-30): `tools_used` só lista chamadas executadas, e a guarda A2 bloqueia a escrita indevida. O `forbid_tools` mede a meta de zero escrita (D-41); para comparar modelos, contar no Langfuse o evento de guarda de `submit_answer` (`choice_not_in_last_message`).
- Cenários 04 e 13 pedem um tópico sem múltipla escolha; dependem de o modelo repassar o filtro `topic` a `next_questions`.
- `expect_submitted_choice` e `expect_question_substring_from_tool` não são observáveis pela resposta do `/chat` (a resolver no #38).

## Como validar o dataset localmente
Os testes importam os módulos puros de `../agent-api` e `../study-api` (guardas, sorteio do simulado e seed); rode a partir de um checkout completo.
```bash
cd eval
pip install -e '.[dev]'
pytest -v
ruff check .
ruff format --check .
bandit -c pyproject.toml -r schema.py scoring.py
```
