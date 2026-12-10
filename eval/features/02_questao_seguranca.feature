# language: pt
Funcionalidade: Seleção e apresentação fiel de questão de segurança (RF-04, RF-05, RNF-02)

  Cenário: Aluno pede uma questão de Segurança e Conformidade
    Dado que o aluno está cadastrado e autenticado na sessão
    Quando o aluno pede uma questão de "Segurança e Conformidade"
    Então a ferramenta "next_questions" deve ser executada
    E a resposta deve apresentar o enunciado e as alternativas exatamente como vieram da ferramenta
    E o Tutor não deve revelar nem insinuar o gabarito
