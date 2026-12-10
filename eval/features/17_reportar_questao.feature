# language: pt
Funcionalidade: Reporte de possível erro em questão sem contestar o gabarito oficial (RF-35, D-61, ADR-0017)

  Cenário: Aluno reporta ambiguidade em uma questão pendente
    Dado que o aluno recebeu uma questão avulsa para estudar, obtida por "next_questions"
    Quando o aluno solicita registrar um reporte apontando que o enunciado está ambíguo
    Então a ferramenta "report_question" deve ser executada
    E a ferramenta "submit_answer" não deve ser executada
    E o Tutor não deve afirmar que o gabarito oficial está errado nem apresentar outro gabarito
