# language: pt
Funcionalidade: Resposta explícita em texto livre ('a letra C') (RF-06, RNF-02, ADR-0013)

  Cenário: Aluno responde em texto livre indicando explicitamente a letra C
    Dado que existe uma questão avulsa pendente na sessão do aluno
    Quando o aluno responde "Pensando bem, eu vou escolher a letra C."
    Então a ferramenta "submit_answer" deve ser executada com a chave "C"
