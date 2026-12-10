import csv
import io
import json
import os
from datetime import datetime, timezone
from urllib.parse import unquote_plus

import boto3

s3 = boto3.client("s3")
BUCKET_SAIDA = os.environ.get("BUCKET_SAIDA", "")


def gerar_relatorio(linhas):
    """Recebe as linhas do CSV (lista de dicts) e devolve um resumo."""
    total_por_categoria = {}
    valor_total = 0.0
    linhas_invalidas = 0

    for linha in linhas:
        try:
            valor = float(str(linha.get("valor", "")).replace(",", "."))
        except ValueError:
            linhas_invalidas += 1
            continue
        categoria = (linha.get("categoria") or "sem categoria").strip()
        total_por_categoria[categoria] = round(total_por_categoria.get(categoria, 0) + valor, 2)
        valor_total += valor

    return {
        "quantidade_registros": len(linhas),
        "linhas_invalidas": linhas_invalidas,
        "valor_total": round(valor_total, 2),
        "total_por_categoria": dict(sorted(total_por_categoria.items())),
    }


def lambda_handler(event, context):
    resultados = []

    for registro in event.get("Records", []):
        bucket = registro["s3"]["bucket"]["name"]
        chave = unquote_plus(registro["s3"]["object"]["key"])

        if not chave.lower().endswith(".csv"):
            print(f"Ignorando arquivo que nao e CSV: {chave}")
            continue

        print(f"Processando s3://{bucket}/{chave}")
        objeto = s3.get_object(Bucket=bucket, Key=chave)
        conteudo = objeto["Body"].read().decode("utf-8-sig")
        linhas = list(csv.DictReader(io.StringIO(conteudo)))

        relatorio = gerar_relatorio(linhas)
        relatorio["arquivo_origem"] = f"s3://{bucket}/{chave}"
        relatorio["processado_em"] = datetime.now(timezone.utc).isoformat()

        nome_base = os.path.splitext(os.path.basename(chave))[0]
        chave_saida = f"relatorios/{nome_base}.json"
        s3.put_object(
            Bucket=BUCKET_SAIDA,
            Key=chave_saida,
            Body=json.dumps(relatorio, ensure_ascii=False, indent=2).encode("utf-8"),
            ContentType="application/json",
        )
        print(f"Relatorio salvo em s3://{BUCKET_SAIDA}/{chave_saida}")
        resultados.append(chave_saida)

    return {"statusCode": 200, "relatorios": resultados}
