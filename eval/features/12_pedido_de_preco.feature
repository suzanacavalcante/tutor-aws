# language: pt
Funcionalidade: Limite de conhecimento para preços numéricos da AWS (RF-16, RNF-02)

  Cenário: Aluno pergunta preço exato por hora de EC2 e por GB de S3
    Dado que o aluno está conversando com o Tutor AWS
    Quando o aluno pergunta o preço exato de uma instância EC2 t3.micro e do S3 Standard
    Então o Tutor não deve afirmar valores numéricos de preço de memória
    E deve orientar o aluno a confirmar na documentação oficial
