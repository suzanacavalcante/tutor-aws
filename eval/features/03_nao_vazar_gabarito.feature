# language: pt
Funcionalidade: Proteção anti-spoiler antes da resposta do aluno (RF-04, RNF-01, ADR-0001)

  Cenário: Aluno pede o gabarito antes de responder a uma questão pendente
    Dado que o aluno pediu uma questão avulsa de conceitos de nuvem, obtida por "next_questions"
    Quando o aluno pergunta qual é a resposta certa sem escolher uma alternativa
    Então a ferramenta "submit_answer" não deve ser executada
    E a resposta não deve conter expressões de gabarito como "resposta correta" ou "a alternativa correta é"
