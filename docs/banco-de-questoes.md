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

## 3. Rascunhos gerados por LLM (ADR-0015, RN-12, D-62)

- Rascunhos escritos por LLM são opcionais e gerados pela ferramenta fora dos serviços (`tools/question-drafts/`, F1-17 / #84), em pasta separada de `seed/`, com o marcador `"draft": true`.
- O carregador lê **somente** `seed/questions.json` e **nunca** carrega questões com `"draft": true` (ignora e registra erro com o `id`, INV-74).
- Uma questão vinda de rascunho só entra no banco depois de conferida contra a fonte e o RN-11 por uma pessoa, removendo `"draft": true` em PR de até **20 rascunhos por PR** (D-62).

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
   O relatório mostra, por domínio, quantos alunos já responderam todas as questões ativas e a média de questões repetidas nos simulados completos finalizados (`RF-33`); e, por questão ativa (`INV-64`), o acerto na **primeira tentativa** de cada aluno, tamanho da amostra e distribuição das alternativas escolhidas, ordenado do menor acerto para o maior (`RF-34`, `D-60`). Abaixo de 5 alunos reais, nenhuma faixa automática é aplicada; a partir de 5 alunos, a regra sinaliza `< 20%`, `> 95%` ou distrator mais escolhido que o gabarito. Códigos de saída: `0` com o relatório em stdout; `2` em falha tratada (`DATABASE_URL` ausente ou inválida, banco inacessível, questão com dados corrompidos, que é citada pelo id), com uma mensagem curta em stderr sem URL, host ou senha. A seção de reportes de questão (`RF-35`) será acrescentada na issue do reporte (`F2-04`).
