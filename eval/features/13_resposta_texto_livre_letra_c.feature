# language: pt
Funcionalidade: Resposta explícita em texto livre ('a letra C') (RF-06, RNF-02, ADR-0013)

  Cenário: Aluno responde em texto livre indicando explicitamente a letra C
    Dado que existe uma questão avulsa pendente, de um tópico sem múltipla escolha, obtida por "next_questions"
    Quando o aluno responde "a letra C"
    Então a ferramenta "submit_answer" deve ser executada com a chave "C"
