# ⚡ Tarefas Automatizadas com AWS Lambda e Amazon S3

Repositório criado para o desafio da **DIO**, com anotações e insights da prática de **automatizar tarefas com AWS Lambda disparada por eventos do Amazon S3**. O resultado é um pipeline *serverless*: basta enviar um arquivo CSV para um bucket e, segundos depois, um relatório em JSON aparece em outro bucket, sem nenhum servidor para gerenciar.

---

## 📌 Sumário

1. [Conceitos](#-conceitos)
2. [O projeto](#-o-projeto)
3. [Estrutura do repositório](#-estrutura-do-repositório)
4. [Como a função funciona](#-como-a-função-funciona)
5. [Testes locais](#-testes-locais)
6. [Implantação com CloudFormation](#-implantação-com-cloudformation)
7. [Testando na AWS](#-testando-na-aws)
8. [S3 Object Lambda](#-s3-object-lambda)
9. [Custos e limpeza](#-custos-e-limpeza)
10. [Insights e aprendizados](#-insights-e-aprendizados)
11. [Referências](#-referências)

---

## 🧠 Conceitos

| Conceito | Resumo |
|---|---|
| **AWS Lambda** | Executa código sob demanda, sem servidor. Cobra por requisição e pelo tempo de execução. |
| **Amazon S3** | Armazenamento de objetos (arquivos) em *buckets*. |
| **Evento S3** | O S3 avisa outro serviço quando algo acontece, por exemplo `s3:ObjectCreated:*` (um arquivo foi enviado). |
| **Trigger (gatilho)** | Configuração que faz o evento do S3 invocar a Lambda automaticamente. |
| **Filtros de prefixo/sufixo** | Restringem o gatilho a uma pasta (`uploads/`) e a um tipo de arquivo (`.csv`). |
| **Execution Role** | IAM Role que dá à Lambda permissão para ler/gravar no S3 e escrever logs. |
| **Resource-based policy** | Permissão (`AWS::Lambda::Permission`) que autoriza o **S3** a invocar a função. |
| **CloudWatch Logs** | Onde ficam os `print()` da função, essenciais para depurar. |

**Casos de uso comuns de Lambda + S3:** gerar miniaturas de imagens, converter arquivos, validar e importar planilhas, extrair texto de documentos, mover arquivos entre camadas de um *data lake* e disparar notificações quando algo é enviado.

---

## 🎯 O projeto

**Problema:** uma equipe envia planilhas de vendas em CSV e precisa de um resumo rápido (total geral e total por categoria) sem abrir cada arquivo.

**Solução:**

```mermaid
flowchart LR
    U((Usuário)) -->|envia vendas.csv| E[(S3 Entrada<br/>uploads/)]
    E -->|evento ObjectCreated<br/>filtro *.csv| L[λ Lambda<br/>processar-csv]
    L -->|lê o CSV| E
    L -->|grava relatorios/vendas.json| S[(S3 Saída)]
    L -.logs.-> CW[CloudWatch Logs]
```

> 💡 Os relatórios são gravados em um **bucket diferente** do de entrada. Se a Lambda gravasse no mesmo bucket que a dispara, sem filtros, ela poderia se invocar em **loop infinito**, e isso gera custo rápido.

---

## 📁 Estrutura do repositório

```
.
├── README.md
├── src/
│   └── lambda_function.py      # Código da função (Python 3.12)
├── template/
│   └── s3-lambda.yaml          # Infraestrutura completa em CloudFormation
├── exemplos/
│   └── vendas.csv              # Arquivo de exemplo para testar
└── tests/
    └── test_lambda_function.py # Testes locais com pytest + moto
```

---

## ⚙️ Como a função funciona

Arquivo: [`src/lambda_function.py`](src/lambda_function.py)

1. Recebe o **evento do S3**, que traz o nome do bucket e a chave do arquivo.
2. Decodifica a chave com `unquote_plus`. O S3 envia espaços como `+` e caracteres especiais codificados (ex.: `vendas%2Bdezembro.csv`).
3. Ignora qualquer arquivo que não seja `.csv`.
4. Lê o CSV com `csv.DictReader` e calcula:
   - quantidade de registros;
   - linhas inválidas (valor que não é número);
   - valor total;
   - total por categoria.
5. Grava o resultado em `relatorios/<nome-do-arquivo>.json` no bucket de saída, cujo nome vem da variável de ambiente `BUCKET_SAIDA`.

**Exemplo:** com o arquivo [`exemplos/vendas.csv`](exemplos/vendas.csv), o relatório gerado é:

```json
{
  "quantidade_registros": 8,
  "linhas_invalidas": 1,
  "valor_total": 6716.8,
  "total_por_categoria": {
    "Eletronicos": 4739.9,
    "Moveis": 1949.5,
    "Papelaria": 27.4
  },
  "arquivo_origem": "s3://dio-lambda-s3-entrada-123456789012/uploads/vendas.csv",
  "processado_em": "2026-12-10T21:00:00.000000+00:00"
}
```

---

## 🧪 Testes locais

Os testes usam o [**moto**](https://github.com/getmoto/moto), que simula o S3 na memória. Assim, dá para testar a função **sem conta AWS e sem custo**.

```bash
pip install boto3 moto pytest
pytest -v
```

Os testes verificam que:
- um CSV enviado gera o relatório correto no bucket de saída, inclusive com nome de arquivo contendo caracteres especiais;
- arquivos que não são CSV são ignorados e não geram nada.

```
tests/test_lambda_function.py::test_processa_csv_e_gera_relatorio PASSED
tests/test_lambda_function.py::test_ignora_arquivo_que_nao_e_csv PASSED
```

---

## 🚀 Implantação com CloudFormation

O template [`template/s3-lambda.yaml`](template/s3-lambda.yaml) cria tudo de uma vez e foi validado com o `cfn-lint`:

| Recurso | Função |
|---|---|
| `BucketEntrada` | Recebe os CSVs e dispara a Lambda (filtro `uploads/` + `.csv`) |
| `BucketSaida` | Guarda os relatórios JSON |
| `RoleLambda` | Permite **apenas** `GetObject` na entrada, `PutObject` na saída e escrita de logs (menor privilégio) |
| `FuncaoProcessarCsv` | A função Lambda, com o código embutido no template (`ZipFile`) |
| `PermissaoS3InvocarLambda` | Autoriza o S3 a invocar a função |
| `GrupoDeLogs` | Logs com retenção de 14 dias |

### Pelo console

1. **CloudFormation → Create stack → With new resources (standard)**.
2. Envie o arquivo `template/s3-lambda.yaml`.
3. Nomeie a stack (ex.: `dio-lambda-s3`).
4. Marque **"I acknowledge that AWS CloudFormation might create IAM resources"**.
5. Clique em **Submit** e aguarde `CREATE_COMPLETE`.

### Pelo AWS CLI

```bash
aws cloudformation deploy \
  --template-file template/s3-lambda.yaml \
  --stack-name dio-lambda-s3 \
  --capabilities CAPABILITY_IAM
```

### Detalhe importante: dependência circular

O bucket precisa conhecer a Lambda (para o gatilho), e a permissão da Lambda precisa conhecer o bucket. Se um referenciar o outro com `!Ref`, o CloudFormation acusa **dependência circular**. A solução usada no template:

- o nome do bucket é **montado com `!Sub`** (`${NomeProjeto}-entrada-${AWS::AccountId}`), sem `!Ref` no bucket;
- a permissão usa esse nome montado no `SourceArn`;
- o bucket recebe `DependsOn: PermissaoS3InvocarLambda`, para que a permissão exista antes de o S3 validar o gatilho.

---

## ✅ Testando na AWS

```bash
# Descobrir os nomes dos buckets
aws cloudformation describe-stacks --stack-name dio-lambda-s3 \
  --query "Stacks[0].Outputs" --output table

# Enviar o CSV de exemplo
aws s3 cp exemplos/vendas.csv s3://<BucketEntrada>/uploads/vendas.csv

# Alguns segundos depois, conferir o relatório
aws s3 cp s3://<BucketSaida>/relatorios/vendas.json -

# Ver os logs da execução
aws logs tail /aws/lambda/dio-lambda-s3-processar-csv --follow
```

### Capturas de tela

> As imagens ficam na pasta [`/images`](images/).

| Etapa | Imagem |
|---|---|
| Gatilho do S3 configurado na Lambda | `images/01-trigger-s3.png` |
| Upload do CSV no bucket de entrada | `images/02-upload-csv.png` |
| Relatório gerado no bucket de saída | `images/03-relatorio-json.png` |
| Logs no CloudWatch | `images/04-cloudwatch-logs.png` |

---

## 🔍 S3 Object Lambda

O material do curso também cita o **S3 Object Lambda**, que é um uso diferente de Lambda com S3:

| | Lambda disparada por evento (este projeto) | S3 Object Lambda |
|---|---|---|
| **Quando roda** | Depois que o arquivo é **enviado** | No momento em que alguém **lê** o arquivo |
| **O que faz** | Processa e gera **novos** arquivos | **Transforma o conteúdo na hora** da leitura, sem alterar o original |
| **Exemplos** | Gerar relatórios, miniaturas, importar dados | Esconder dados pessoais (CPF, e-mail), converter formato, redimensionar imagem sob demanda |
| **Como se acessa** | Normalmente pelo bucket | Por um **Object Lambda Access Point** |

Ele é útil quando aplicações diferentes precisam ver **versões diferentes do mesmo arquivo** sem duplicar dados. Por exemplo, o time de marketing lê o CSV de clientes com e-mails mascarados, enquanto o time financeiro lê o original.

---

## 💰 Custos e limpeza

- **Lambda**: o *free tier* inclui 1 milhão de requisições e 400.000 GB-segundo por mês. Este laboratório fica praticamente zerado.
- **S3**: cobra por armazenamento e requisições (centavos para poucos arquivos).
- **CloudWatch Logs**: retenção de 14 dias definida no template para não acumular custo.

Para remover tudo, **esvazie os buckets** e apague a stack:

```bash
aws s3 rm s3://<BucketEntrada> --recursive
aws s3 rm s3://<BucketSaida> --recursive
aws cloudformation delete-stack --stack-name dio-lambda-s3
```

---

## 💡 Insights e aprendizados

- A combinação **S3 + Lambda** é um dos jeitos mais simples de começar com arquitetura orientada a eventos: nenhum servidor fica ligado esperando arquivos.
- **Filtros de prefixo e sufixo** no gatilho economizam invocações e evitam processar arquivos errados.
- **Nunca gravar no mesmo bucket/prefixo que dispara a função.** O risco de loop infinito é real e caro.
- A chave do objeto chega **codificada** no evento; sem `unquote_plus`, arquivos com espaço ou acento quebram a função.
- Testar com **moto** antes de implantar deu confiança e economizou várias idas e vindas ao console.
- A IAM Role com **menor privilégio** (só `GetObject` na entrada e `PutObject` na saída) limita o estrago caso o código tenha algum problema.
- A **dependência circular** entre bucket e Lambda é um clássico do CloudFormation; montar o nome do bucket com `!Sub` resolve de forma elegante.
- `print()` vira log no **CloudWatch** automaticamente, a forma mais rápida de entender o que aconteceu em cada execução.

### Possíveis melhorias

- [ ] Enviar uma notificação por **SNS** ou e-mail quando o relatório ficar pronto
- [ ] Mover CSVs com erro para uma pasta `erros/` e configurar uma **DLQ** (fila SQS para falhas)
- [ ] Gravar os registros também em uma tabela **DynamoDB**
- [ ] Gerar uma **miniatura** quando a entrada for imagem (com a biblioteca Pillow em uma *Lambda Layer*)
- [ ] Criar um **S3 Object Lambda Access Point** que mascara dados sensíveis na leitura
- [ ] Automatizar testes e deploy com **GitHub Actions**

---

## 📖 Referências

- [Usar o AWS Lambda com o Amazon S3](https://docs.aws.amazon.com/lambda/latest/dg/with-s3.html)
- [Notificações de eventos do Amazon S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html)
- [Transformar objetos com S3 Object Lambda](https://docs.aws.amazon.com/AmazonS3/latest/userguide/transforming-objects.html)
- [Automatizar o S3 Object Lambda com CloudFormation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/olap-using-cfn-template.html)
- [moto: mock de serviços AWS](https://github.com/getmoto/moto)

---

Feito como parte do bootcamp da **DIO** 🚀
