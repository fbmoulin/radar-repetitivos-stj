"""Testes do atualizador (dados sintéticos; nenhum dado real de processo)."""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import atualizar as at  # noqa: E402

CAMPOS_T = [
    "sequencialPrecedente", "tipoPrecedente", "numeroPrecedente", "dataPrimeiraAfetacao", "situacao",
    "informacoesComplementares", "questaoSubmetidaAJulgamento", "teseFirmada", "anotacoesNUGEPNAC", "orgaoJulgador",
]
CAMPOS_P = ["sequencialPrecedente", "Processo", "numeroRegistro", "leadingCase"]


def tema(seq, numero, situacao="Afetado", orgao="S2", ordem="Suspensão dos recursos especiais.", tipo="Tema", tese="", anot=""):
    return {
        "sequencialPrecedente": str(seq), "tipoPrecedente": tipo, "numeroPrecedente": str(numero),
        "dataPrimeiraAfetacao": "2026-01-10", "situacao": situacao, "informacoesComplementares": ordem,
        "questaoSubmetidaAJulgamento": f"Questão {numero}", "teseFirmada": tese, "anotacoesNUGEPNAC": anot,
        "orgaoJulgador": orgao,
    }


def para_csv(linhas, campos):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=campos)
    w.writeheader()
    w.writerows(linhas)
    return buf.getvalue()


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    dados = tmp_path / "data"
    dados.mkdir()
    monkeypatch.setattr(at, "MIN_TEMAS", 1)
    return tmp_path, dados


def classif(rid, alcance="Suspende o 1º grau", ordem="Suspensão dos recursos especiais."):
    return {rid: {"materia": f"Matéria {rid}", "area": "Bancário e consumo", "alcance": alcance,
                  "observacoes": "obs", "conferido_em": "2026-11-06", "ordem_sha1": at.sha1(ordem)}}


def rodar(pasta_, temas, processos=()):
    raiz, dados = pasta_
    return at.atualizar(para_csv(temas, CAMPOS_T), para_csv(list(processos), CAMPOS_P), "2026-11-13", dados, raiz)


def ler(dados, nome):
    return json.loads((dados / nome).read_text(encoding="utf-8"))


def test_filtra_pendentes_da_2a_secao_e_corte_especial(pasta):
    raiz, dados = pasta
    temas = [
        tema(1, 10), tema(2, 11, orgao="CE"), tema(3, 12, orgao="S1"),
        tema(4, 13, situacao="Trânsito em Julgado"), tema(1, 10),
    ]
    assert rodar(pasta, temas) == 0
    ids = [p["id"] for p in ler(dados, "precedentes.json")]
    assert ids == ["Tema 10", "Tema 11"]


def test_sem_tipo_vira_prorqf_pela_anotacao(pasta):
    raiz, dados = pasta
    rodar(pasta, [tema(1, 1478, tipo="", situacao="Relevância reconhecida", anot="ProRQF 4/STJ.")])
    assert ler(dados, "precedentes.json")[0]["id"] == "ProRQF 1478"


def test_classificacao_e_link_do_stj(pasta):
    raiz, dados = pasta
    (dados / "classificacao.json").write_text(json.dumps(classif("Tema 10")), encoding="utf-8")
    proc = [{"sequencialPrecedente": "1", "Processo": "REsp 1", "numeroRegistro": "202600000001", "leadingCase": "S"}]
    rodar(pasta, [tema(1, 10)], proc)
    p = ler(dados, "precedentes.json")[0]
    assert p["grupo"] == "Suspende o 1º grau"
    assert "art. 1.037" in p["providencia"]
    assert "cod_tema_inicial=10&cod_tema_final=10" in p["link_stj"]
    assert p["processo_paradigma"] == "REsp 1"


def test_sem_classificacao_fica_a_classificar(pasta):
    raiz, dados = pasta
    rodar(pasta, [tema(1, 10)])
    p = ler(dados, "precedentes.json")[0]
    assert p["alcance"] == "A classificar" and p["area"] == "A classificar"


def test_ordem_alterada_pede_reclassificacao(pasta):
    raiz, dados = pasta
    (dados / "classificacao.json").write_text(json.dumps(classif("Tema 10")), encoding="utf-8")
    rodar(pasta, [tema(1, 10, ordem="Suspensão de todos os processos pendentes.")])
    p = ler(dados, "precedentes.json")[0]
    assert p["reclassificar"] is True and p["alcance"] == "A classificar"


def test_primeira_execucao_registra_base_e_feed_valido(pasta):
    raiz, dados = pasta
    rodar(pasta, [tema(1, 10)])
    assert [m["tipo"] for m in ler(dados, "mudancas.json")] == ["base"]
    ET.fromstring((raiz / "feed.xml").read_text(encoding="utf-8"))


def test_mudancas_entre_execucoes(pasta):
    raiz, dados = pasta
    rodar(pasta, [tema(1, 10), tema(2, 11), tema(3, 12)])
    rodar(pasta, [
        tema(1, 10, situacao="Em Julgamento"),
        tema(2, 11, ordem="Suspensão de todos os processos pendentes."),
        tema(3, 12, situacao="Acórdão Publicado", tese="Tese de teste."),
        tema(4, 13),
    ])
    mud = ler(dados, "mudancas.json")
    tipos = {(m["id"], m["tipo"]) for m in mud}
    assert ("Tema 10", "situacao") in tipos
    assert ("Tema 11", "suspensao") in tipos
    assert ("Tema 12", "saiu") in tipos
    assert ("Tema 13", "novo") in tipos
    saiu = next(m for m in mud if m["tipo"] == "saiu")
    assert "Acórdão Publicado" in saiu["texto"] and "Tese de teste." in saiu["texto"]
    assert mud[-1]["tipo"] == "base"


def test_sem_mudanca_nao_reescreve_dados(pasta):
    raiz, dados = pasta
    rodar(pasta, [tema(1, 10)])
    antes = (dados / "precedentes.json").read_text(encoding="utf-8")
    atualizado = ler(dados, "meta.json")["atualizado_em"]
    rodar(pasta, [tema(1, 10)])
    assert (dados / "precedentes.json").read_text(encoding="utf-8") == antes
    assert ler(dados, "meta.json")["atualizado_em"] == atualizado
    assert len(ler(dados, "mudancas.json")) == 1


def test_queda_suspeita_nao_publica(pasta):
    raiz, dados = pasta
    rodar(pasta, [tema(i, 100 + i) for i in range(1, 11)])
    assert rodar(pasta, [tema(1, 101)]) == 4
    assert len(ler(dados, "precedentes.json")) == 10
    assert ler(dados, "meta.json")["ultima_tentativa"]["status"] == "erro"


def test_base_pequena_demais_nao_publica(pasta, monkeypatch):
    raiz, dados = pasta
    monkeypatch.setattr(at, "MIN_TEMAS", 5)
    assert rodar(pasta, [tema(1, 10)]) == 4
    assert not (dados / "precedentes.json").exists()


def test_portal_bloqueado_registra_e_sai_com_3(tmp_path, monkeypatch):
    dados = tmp_path / "data"
    dados.mkdir()
    monkeypatch.setattr(at, "DADOS", dados)

    def bloqueado():
        raise urllib.error.HTTPError(at.CKAN, 403, "Forbidden", {}, None)

    monkeypatch.setattr(at, "baixar", bloqueado)
    assert at.main(["--baixar"]) == 3
    meta = ler(dados, "meta.json")
    assert meta["ultima_tentativa"]["status"] == "bloqueado"
    assert "403" in meta["ultima_tentativa"]["detalhe"]


def test_escolhe_o_recurso_mais_recente():
    recursos = [
        {"name": "Temas.csv", "url": "a", "last_modified": "2026-10-01T00:00:00"},
        {"name": "Temas.csv", "url": "b", "last_modified": "2026-11-13T21:45:00"},
        {"name": "Processos.csv", "url": "c"},
    ]
    assert at._escolher(recursos, "temas.csv")["url"] == "b"
    with pytest.raises(ValueError):
        at._escolher(recursos, "outro.csv")


# ── falhar alto (SPEC-RADAR-001, T1 e T2) ────────────────────────────


def ckan(recursos=None):
    if recursos is None:
        recursos = [
            {"name": "Temas.csv", "url": "https://x/temas.csv", "last_modified": "2026-12-10T17:24:27"},
            {"name": "Processos.csv", "url": "https://x/processos.csv"},
        ]
    return json.dumps({"success": True, "result": {"resources": recursos}}).encode("utf-8")


@pytest.fixture
def portal(tmp_path, monkeypatch):
    """Portal falso: `respostas[url]` é bytes ou uma exceção a levantar."""
    dados = tmp_path / "data"
    dados.mkdir()
    monkeypatch.setattr(at, "DADOS", dados)
    monkeypatch.setattr(at, "RAIZ", tmp_path)
    monkeypatch.setattr(at, "MIN_TEMAS", 1)
    respostas = {
        at.CKAN: ckan(),
        "https://x/temas.csv": para_csv([tema(1, 10)], CAMPOS_T).encode("utf-8"),
        "https://x/processos.csv": para_csv([], CAMPOS_P).encode("utf-8"),
    }

    def falso(url, timeout=60):
        r = respostas[url]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(at, "_get", falso)
    return dados, respostas


def tentativa(dados):
    return ler(dados, "meta.json")["ultima_tentativa"]


def test_portal_falso_funciona(portal):
    dados, _ = portal
    assert at.main(["--baixar"]) == 0
    assert tentativa(dados)["status"] == "ok"


def test_recurso_renomeado_sai_com_5(portal):
    dados, respostas = portal
    respostas[at.CKAN] = ckan([{"name": "Temas_v2.csv", "url": "https://x/temas.csv"}, {"name": "Processos.csv", "url": "https://x/processos.csv"}])
    assert at.main(["--baixar"]) == 5
    t = tentativa(dados)
    assert t["status"] == "formato" and "temas.csv" in t["detalhe"]


def test_ckan_sem_result_sai_com_5(portal):
    dados, respostas = portal
    respostas[at.CKAN] = json.dumps({"success": True}).encode("utf-8")
    assert at.main(["--baixar"]) == 5
    assert tentativa(dados)["status"] == "formato"


def test_ckan_que_nao_e_json_sai_com_5(portal):
    dados, respostas = portal
    respostas[at.CKAN] = b"<html>manutencao</html>"
    assert at.main(["--baixar"]) == 5
    assert tentativa(dados)["status"] == "formato"


def test_csv_em_latin1_sai_com_5(portal):
    dados, respostas = portal
    respostas["https://x/temas.csv"] = para_csv([tema(1, 10, ordem="Suspensão")], CAMPOS_T).encode("latin-1")
    assert at.main(["--baixar"]) == 5
    t = tentativa(dados)
    assert t["status"] == "formato" and "UTF-8" in t["detalhe"]


def test_csv_local_em_latin1_sai_com_5(tmp_path, monkeypatch):
    dados = tmp_path / "data"
    dados.mkdir()
    monkeypatch.setattr(at, "DADOS", dados)
    monkeypatch.setattr(at, "RAIZ", tmp_path)
    (tmp_path / "t.csv").write_bytes(para_csv([tema(1, 10, ordem="Suspensão")], CAMPOS_T).encode("latin-1"))
    (tmp_path / "p.csv").write_text(para_csv([], CAMPOS_P), encoding="utf-8")
    assert at.main(["--temas", str(tmp_path / "t.csv"), "--processos", str(tmp_path / "p.csv")]) == 5
    assert tentativa(dados)["status"] == "formato"


def test_coluna_faltando_sai_com_5_e_nomeia(pasta):
    raiz, dados = pasta
    campos = [c for c in CAMPOS_T if c != "informacoesComplementares"]
    linhas = [{k: v for k, v in tema(1, 10).items() if k in campos}]
    assert at.atualizar(para_csv(linhas, campos), para_csv([], CAMPOS_P), "2026-11-13", dados, raiz) == 5
    t = tentativa(dados)
    assert t["status"] == "formato" and "informacoesComplementares" in t["detalhe"]
    assert not (dados / "precedentes.json").exists()


def test_coluna_faltando_em_processos_sai_com_5(pasta):
    raiz, dados = pasta
    campos = [c for c in CAMPOS_P if c != "leadingCase"]
    assert at.atualizar(para_csv([tema(1, 10)], CAMPOS_T), para_csv([], campos), "2026-11-13", dados, raiz) == 5
    assert "leadingCase" in tentativa(dados)["detalhe"]


def test_coluna_a_mais_nao_e_erro(pasta):
    raiz, dados = pasta
    campos = [*CAMPOS_T, "colunaNova"]
    linhas = [{**tema(1, 10), "colunaNova": "x"}]
    assert at.atualizar(para_csv(linhas, campos), para_csv([], CAMPOS_P), "2026-11-13", dados, raiz) == 0


def test_zero_pendentes_sem_anterior_nao_publica(pasta):
    raiz, dados = pasta
    assert rodar(pasta, [tema(1, 10, orgao="S1"), tema(2, 11, situacao="Acórdão Publicado")]) == 4
    assert not (dados / "precedentes.json").exists()
    assert tentativa(dados)["status"] == "erro"


def _dez_classificados(dados):
    classificacao = {}
    for i in range(1, 11):
        classificacao.update(classif(f"Tema {100 + i}"))
    (dados / "classificacao.json").write_text(json.dumps(classificacao), encoding="utf-8")
    return [tema(i, 100 + i) for i in range(1, 11)]


def test_reclassificacao_em_massa_nao_publica(pasta):
    raiz, dados = pasta
    temas = _dez_classificados(dados)
    assert rodar(pasta, temas) == 0
    antes = (dados / "precedentes.json").read_text(encoding="utf-8")
    novos = [tema(i, 100 + i, ordem="Ordem reescrita.") if i <= 4 else t for i, t in enumerate(temas, 1)]
    assert rodar(pasta, novos) == 4
    assert (dados / "precedentes.json").read_text(encoding="utf-8") == antes
    t = tentativa(dados)
    assert t["status"] == "erro" and "4 de 10" in t["detalhe"]


def test_reclassificacao_ate_30_por_cento_publica(pasta):
    raiz, dados = pasta
    temas = _dez_classificados(dados)
    rodar(pasta, temas)
    novos = [tema(i, 100 + i, ordem="Ordem reescrita.") if i <= 3 else t for i, t in enumerate(temas, 1)]
    assert rodar(pasta, novos) == 0
    assert sum(p["alcance"] == "A classificar" for p in ler(dados, "precedentes.json")) == 3


def test_valores_novos_vao_para_meta(pasta):
    raiz, dados = pasta
    assert rodar(pasta, [tema(1, 10), tema(2, 11, situacao="Situação Inédita"), tema(3, 12, orgao="ZZ")]) == 0
    novos = ler(dados, "meta.json")["valores_novos"]
    assert novos == {"situacao": ["Situação Inédita"], "orgaoJulgador": ["ZZ"]}


def test_sem_valores_novos_limpa_o_campo(pasta):
    raiz, dados = pasta
    rodar(pasta, [tema(1, 10), tema(2, 11, situacao="Situação Inédita")])
    rodar(pasta, [tema(1, 10)])
    assert "valores_novos" not in ler(dados, "meta.json")


def test_erro_inesperado_grava_status_erro(portal, monkeypatch):
    dados, _ = portal

    def quebra(*_a, **_k):
        raise RuntimeError("falha de teste")

    monkeypatch.setattr(at, "montar", quebra)
    assert at.main(["--baixar"]) not in (0, 3)
    t = tentativa(dados)
    assert t["status"] == "erro" and "RuntimeError" in t["detalhe"]


def test_rede_continua_saindo_com_3(portal):
    dados, respostas = portal
    respostas[at.CKAN] = urllib.error.URLError("timed out")
    assert at.main(["--baixar"]) == 3
    assert tentativa(dados)["status"] == "bloqueado"


@pytest.mark.parametrize("codigo", [403, 429, 500, 503])
def test_http_de_bloqueio_ou_queda_sai_com_3(portal, codigo):
    dados, respostas = portal
    respostas["https://x/processos.csv"] = urllib.error.HTTPError("https://x/processos.csv", codigo, "x", {}, None)
    assert at.main(["--baixar"]) == 3


def test_http_404_e_formato_e_sai_com_5(portal):
    dados, respostas = portal
    respostas["https://x/temas.csv"] = urllib.error.HTTPError("https://x/temas.csv", 404, "Not Found", {}, None)
    assert at.main(["--baixar"]) == 5
    t = tentativa(dados)
    assert t["status"] == "formato" and "404" in t["detalhe"]


def test_dias_seguidos_de_bloqueio(portal, monkeypatch):
    dados, respostas = portal
    respostas[at.CKAN] = urllib.error.URLError("refused")
    for dia, esperado in [("2026-12-01T09:20:00+00:00", 1), ("2026-12-02T09:25:00+00:00", 2), ("2026-12-02T18:00:00+00:00", 2), ("2026-12-03T09:21:00+00:00", 3)]:
        monkeypatch.setattr(at, "agora", lambda d=dia: d)
        assert at.main(["--baixar"]) == 3
        assert tentativa(dados)["dias_seguidos"] == esperado
    assert tentativa(dados)["bloqueado_desde"] == "2026-12-01T09:20:00+00:00"
    respostas[at.CKAN] = ckan()
    monkeypatch.setattr(at, "agora", lambda: "2026-12-04T09:20:00+00:00")
    assert at.main(["--baixar"]) == 0
    assert "dias_seguidos" not in tentativa(dados)
    respostas[at.CKAN] = urllib.error.URLError("refused")
    monkeypatch.setattr(at, "agora", lambda: "2026-12-05T09:20:00+00:00")
    at.main(["--baixar"])
    assert tentativa(dados)["dias_seguidos"] == 1
