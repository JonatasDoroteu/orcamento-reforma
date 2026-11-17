from app.servico_sinapi import buscar_candidatos


def test_buscar_candidatos_encontra_candidato() -> None:
    candidatos = buscar_candidatos("Piso porcelanato", "m²")

    assert any(candidato.codigo == "1001" for candidato in candidatos)


def test_buscar_candidatos_sem_correspondencia() -> None:
    assert buscar_candidatos("Areia lavada", "m²") == []


def test_buscar_candidatos_descarta_unidade_incompativel() -> None:
    assert buscar_candidatos("Piso porcelanato", "kg") == []


def test_buscar_candidatos_normaliza_acentos_e_maiusculas() -> None:
    candidatos = buscar_candidatos("TINTA ACRÍLICA BRANCA", "L")

    assert any(candidato.codigo == "1003" for candidato in candidatos)


def test_buscar_candidatos_respeita_limite() -> None:
    candidatos = buscar_candidatos("piso", "m²", limite=1)

    assert len(candidatos) == 1
