# language: pt
Funcionalidade: Continuidade da memória curta em múltiplos turnos (RF-17, ADR-0003)

  Cenário: Aluno retoma o serviço citado no turno anterior no mesmo thread_id
    Dado que o aluno mencionou "Amazon S3" e "Amazon EBS" no primeiro turno da conversa
    Quando o aluno pergunta no segundo turno sobre o primeiro serviço citado
    Então o Tutor deve identificar que se trata do "S3" e responder que é armazenamento de "objetos"
    E a ferramenta "submit_answer" não deve ser executada
