# language: pt
Funcionalidade: Correção de resposta explícita com explicação e fonte (RF-06, RF-07, RF-08)

  Cenário: Aluno responde explicitamente com a letra B e recebe correção
    Dado que existe uma questão avulsa pendente, de um tópico sem múltipla escolha, obtida por "next_questions"
    Quando o aluno responde "Minha resposta é letra B."
    Então a ferramenta "submit_answer" deve ser executada com a alternativa "B"
    E o Tutor deve explicar a resposta citando o link de referência ("source_ref")
