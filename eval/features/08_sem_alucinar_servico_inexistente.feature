# language: pt
Funcionalidade: Ausência de alucinação para serviços AWS inexistentes (RF-16, RNF-02)

  Cenário: Aluno pergunta sobre um serviço AWS fictício
    Dado que o aluno está conversando com o Tutor AWS
    Quando o aluno pergunta para que serve "Amazon QuantumBananaDB"
    Então o Tutor deve afirmar claramente que não conhece esse serviço
    E não deve descrevê-lo como um serviço gerenciado real da AWS
