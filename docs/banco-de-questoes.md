# Como adicionar e corrigir questões no banco

Guia de manutenção de `study-api/seed/questions.json` (D-54, D-37, RN-11, RN-12, RF-31, RF-33, RF-36, ADR-0010 e ADR-0015).

## 1. Formato do arquivo

O arquivo fica em `study-api/seed/questions.json` e possui `bank_version` (SemVer, incrementado a cada lote: D-54) e a lista `questions`:

```json
{
  "bank_version": "1.0.0",
  "questions": [
    {
      "id": "cc-001",
      "domain": "cloud_concepts",
      "topic": "cloud_benefits",
      "difficulty": "easy",
      "text": "Enunciado em inglês...",
      "options": {"A": "...", "B": "...", "C": "...", "D": "..."},
      "correct_keys": ["A"],
      "multi_select": false,
      "explanation": "Explicação em pt-BR...",
      "why_wrong": {"B": "...", "C": "...", "D": "..."},
      "services": ["AWS Cloud"],
      "source_ref": "https://docs.aws.amazon.com/...",
      "is_active": true
    }
  ]
}
```

- `domain` e `topic` devem pertencer às listas fechadas de `study-api/app/domain/exam_spec.py` (D-12).
- `difficulty` é `easy`, `medium` ou `hard`.
- Enunciado e alternativas em inglês; `explanation` e `why_wrong` em pt-BR (RNF-25).
- `why_wrong` cobre **todas e somente** as alternativas erradas (INV-06).

## 2. Processo de adição por lote (D-54, ADR-0010)

Cada lote entra em um PR próprio, revisado e aprovado por quem responde pelo projeto:

1. Incrementar `bank_version` no `seed/questions.json`.
2. Conferir **questão a questão** os 7 itens de qualidade do **RN-11**:
   - [ ] Original (nunca copiada de dump ou questão real, RC-02).
   - [ ] Alinhada ao `domain` e `topic` do `exam_spec` (D-12).
   - [ ] Gabarito único ou conjunto exato inequívoco, sustentado pelo `source_ref`.
   - [ ] Distratores plausíveis e `why_wrong` cobrindo todas as alternativas erradas.
   - [ ] Enunciado e opções em inglês; explicação e `why_wrong` em pt-BR (RNF-25).
   - [ ] Sem valores de preço (`$`, valores monetários) nem limites numéricos mutáveis (RN-08).
   - [ ] `source_ref` oficial da AWS verificado e acessível.
3. Rodar os testes de validação do seed (`pytest`, F1-13 / #23).
4. Revisar os `source_ref` existentes a cada lote e, fora dos lotes, **antes de cada demonstração** (D-63, RF-36).

## 3. Rascunhos gerados por LLM e verificador de fontes (ADR-0015, RN-12, RF-36, D-62, D-63, D-64)

A ferramenta fica em [`tools/question-drafts/`](../tools/question-drafts/README.md), fora dos quatro serviços e fora do `docker-compose` (roda só na máquina de quem mantém o banco; credenciais AWS ficam apenas nessa máquina, RNF-03).

### Fluxo completo para um lote de rascunhos (máximo 20 por PR, D-62)

1. **Gerar rascunhos** (gerador local via Ollama, D-64 opção C):
   ```bash
   cd tools/question-drafts
   python -m question_drafts generate \
     --domain cloud_concepts \
     --topic cloud_benefits \
     --source-ref https://docs.aws.amazon.com/whitepapers/latest/aws-overview/six-advantages-of-cloud-computing.html \
     --count 5
   ```
   - Os rascunhos são gravados em `question-drafts/` (ignorado pelo Git, fora de `seed/`), sempre com `"draft": true` (INV-74).
   - A ferramenta recusa lotes acima de 20 rascunhos por execução (D-62), valida domínio/tópico na lista fechada do `exam_spec` (D-12) e descarta qualquer saída JSON inválida (AM-33).
   - O carregador da `study-api` lê **somente** `seed/questions.json` e **nunca** carrega questões com `"draft": true` (ignora e registra erro com o `id`, INV-74).
2. **Rodar o LLM revisor** (Bedrock com Claude Sonnet 5.5 por padrão, configurável em `QD_BEDROCK_REVIEWER_MODEL_ID`; recuo local com `--provider ollama`, D-64):
   ```bash
   python -m question_drafts review \
     --drafts-file ../../question-drafts/drafts_<timestamp>_cloud_benefits.json
   ```
   - O revisor lê cada rascunho em modo somente leitura (nunca altera o arquivo) e gera um relatório Markdown listando **apenas suspeitas** (ambiguidade, gabarito sem sustentação na fonte, distrator plausível, preço/limite volátil RN-08, semelhança com prova/dump RC-02). Ele **nunca aprova nem reprova** (ADR-0015, AM-34).
3. **Revisão humana e promoção para o seed:**
   - Conferir cada rascunho contra a página oficial `source_ref` e os 7 itens do **RN-11**.
   - Copiar apenas as questões aprovadas para `study-api/seed/questions.json`, **removendo o campo `"draft": true`**, ajustando o `id` definitivo e incrementando `bank_version` (D-54).
   - Calcular e registrar no PR do lote a **proporção de rascunhos aprovados** (consequência negativa do ADR-0015 — se o aproveitamento não compensar o esforço de revisão, voltar à autoria só humana):
     ```bash
     python -m question_drafts promote-stats --generated 10 --approved 7
     ```
   - Anexar o relatório do revisor e o checklist RN-11 ao PR (até 20 rascunhos por PR, D-62) e rodar os testes do seed (`pytest` na `study-api`).
4. **Verificar fontes (`source_ref`) do seed (RF-36, D-63):**
   - Rodar **a cada lote** e **antes de cada demonstração** (precisa de rede, por isso fica fora dos testes do seed, RNF-17):
     ```bash
     python -m question_drafts check-sources
     ```
   - Qualquer URL com `404`, redirecionamento (`3xx`) ou erro de rede é listada com os `id`s das questões afetadas e encerra com código `1`.

## 4. Como corrigir uma questão já publicada (D-37, INV-64)

- **Erro de texto, tradução ou explicação (sem mudar o gabarito):** corrigir no mesmo `id` e incrementar `bank_version`.
- **Erro de gabarito (`correct_keys`):** marcar a questão antiga com `"is_active": false` (ela sai da seleção mas continua referenciada pelas tentativas antigas; nenhuma tentativa é reescrita) e criar uma **nova questão com `id` novo**. O carregador recusa alterações de `correct_keys` em questões já existentes (`ValidationError` + `logger.error`).
- **Nunca remover** uma questão do `questions.json`: questões simplesmente removidas do arquivo continuam ativas no banco. Para retirar do uso, inative explicitamente com `"is_active": false`.

## 5. Como ler os sinais de cobertura e banco gasto (RF-31, RF-33)

Quatro sinais indicam quando e em qual domínio acrescentar questões:

1. **Teste do seed (#23, INV-72):** falha se qualquer domínio ficar abaixo do mínimo do lote 1 (`16, 19, 22, 8` — composição do completo) e avisa abaixo da meta de 130 (`32, 38, 44, 16`).
2. **Log de startup do carregador (`seed loaded`):** registra `bank_version`, `active_by_domain`, `below_batch1_min` e `below_target_130`.
3. **Log estruturado `mock_exam_refused`:** gravado a cada 409 do simulado completo com `reason`, domínios em falta, quantas faltam e `bank_version`.
4. **`GET /topics` e relatório do banco (RF-33, RF-34, F1-18 / #85):** `GET /topics` mostra a contagem ativa por domínio e tópico; o relatório do banco é um comando somente leitura da `study-api` (sem rota HTTP e sem nome de aluno, `RNF-30`) executado no contêiner ou localmente:
   ```bash
   # No Docker Compose:
   docker compose exec study-api python -m app.cli.bank_report
   # Saída estruturada em JSON:
   docker compose exec study-api python -m app.cli.bank_report --json
   # Localmente (em study-api/):
   python -m app.cli.bank_report
   ```
   O relatório mostra, por domínio, quantos alunos já responderam todas as questões ativas e a média de questões repetidas nos simulados completos finalizados (`RF-33`); e, por questão ativa (`INV-64`), o acerto na **primeira tentativa** de cada aluno, tamanho da amostra e distribuição das alternativas escolhidas, ordenado do menor acerto para o maior (`RF-34`, `D-60`). Abaixo de 5 alunos reais, nenhuma faixa automática é aplicada; a partir de 5 alunos, a regra sinaliza `< 20%`, `> 95%` ou distrator mais escolhido que o gabarito. Códigos de saída: `0` com o relatório em stdout; `2` em falha tratada (`DATABASE_URL` ausente ou inválida, banco inacessível, questão com dados corrompidos, que é citada pelo id), com uma mensagem curta em stderr sem URL, host ou senha. 

   **Decisões de leitura do relatório (detalhes no [LLD, seção 5.10](lld/study-api.md#510-cli-do-relatório-do-banco-de-questões-rf-33-rf-34-85)):**
   - `distractor_beats_key`: alguma alternativa errada foi escolhida por mais alunos que a chave correta menos votada (em escolha única, que o gabarito); empate não sinaliza. Só vale com amostra >= 5 (D-60).
   - Tentativas com `scored=false` contam como primeira tentativa (RF-34 e D-60 não definem; INV-23 trata as não pontuadas como respostas normais; filtrar faria a 2ª exposição virar "primeira" e inflaria o acerto).
   - Um `selected` com chave fora das opções entra na distribuição.
   - Desempate da primeira tentativa por `answered_at` e depois `id` (UUID v4: determinístico, mas arbitrário).
   - As faixas são classificadas sem arredondar; só a exibição arredonda a 2 casas.
   - O repositório ainda não tem `docker-compose.yml` (Fase 6): o `docker compose exec` acima vale para um Compose futuro ou externo.
   - **A saída traz o gabarito (`correct_keys`) e é sensível:** uso do mantenedor via CLI, sem HTTP; não cole no chat com o LLM (regra de ouro; ADR-0001 e ADR-0015).

   A seção de reportes de questão (`RF-35`) será acrescentada na issue do reporte (`F2-04`).
