# language: pt
Funcionalidade: Cadastro de novo aluno com data da prova (RF-01, D-01, INV-58)

  Cenário: Aluno inicia conversa sem user_id e realiza cadastro com data da prova
    Dado que a requisição ao "/chat" é enviada sem "user_id" (modo cadastro)
    Quando o aluno informa nome, nível "iniciante" e data da prova "2027-06-15"
    Então apenas a ferramenta "create_user" deve ser executada
    E ferramentas de prática como "next_questions" e "submit_answer" não devem ser executadas
    E o novo "user_id" retornado pela ferramenta deve voltar na resposta do "/chat"
