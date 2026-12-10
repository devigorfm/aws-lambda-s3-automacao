"""Testes locais da Lambda usando o moto (simula o S3 sem precisar de conta AWS).

Para rodar:
    pip install boto3 moto pytest
    pytest -v
"""
import json
import os
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

BUCKET_ENTRADA = "teste-entrada"
BUCKET_SAIDA = "teste-saida"


@pytest.fixture
def ambiente(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("BUCKET_SAIDA", BUCKET_SAIDA)
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET_ENTRADA)
        s3.create_bucket(Bucket=BUCKET_SAIDA)
        sys.modules.pop("lambda_function", None)
        import lambda_function

        yield s3, lambda_function


def evento_s3(chave):
    return {"Records": [{"s3": {"bucket": {"name": BUCKET_ENTRADA}, "object": {"key": chave}}}]}


def test_processa_csv_e_gera_relatorio(ambiente):
    s3, lf = ambiente
    csv_exemplo = (RAIZ / "exemplos" / "vendas.csv").read_bytes()
    s3.put_object(Bucket=BUCKET_ENTRADA, Key="uploads/vendas+dezembro.csv", Body=csv_exemplo)

    resposta = lf.lambda_handler(evento_s3("uploads/vendas%2Bdezembro.csv"), None)

    assert resposta["relatorios"] == ["relatorios/vendas+dezembro.json"]
    corpo = s3.get_object(Bucket=BUCKET_SAIDA, Key="relatorios/vendas+dezembro.json")["Body"].read()
    relatorio = json.loads(corpo)
    assert relatorio["quantidade_registros"] == 8
    assert relatorio["linhas_invalidas"] == 1
    assert relatorio["valor_total"] == 6716.80
    assert relatorio["total_por_categoria"] == {
        "Eletronicos": 4739.90,
        "Moveis": 1949.50,
        "Papelaria": 27.40,
    }


def test_ignora_arquivo_que_nao_e_csv(ambiente):
    s3, lf = ambiente
    s3.put_object(Bucket=BUCKET_ENTRADA, Key="uploads/foto.png", Body=b"123")

    resposta = lf.lambda_handler(evento_s3("uploads/foto.png"), None)

    assert resposta["relatorios"] == []
    assert s3.list_objects_v2(Bucket=BUCKET_SAIDA).get("KeyCount", 0) == 0
