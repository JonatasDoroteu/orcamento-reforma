import argparse
import csv
import sys
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.servico_sinapi import CandidatoSinapi, buscar_candidatos


CAMINHO_CASOS = Path(__file__).with_name("casos.csv")
CABECALHOS = ["item", "unidade", "codigo_correto"]


class CasoAvaliacao(BaseModel):
    item: str = Field(min_length=1)
    unidade: str = Field(min_length=1)
    codigo_correto: str = Field(min_length=1)

    @field_validator("item", "unidade", "codigo_correto")
    @classmethod
    def remover_espacos(cls, valor: str) -> str:
        texto = valor.strip()
        if not texto:
            raise ValueError("O campo não pode ficar vazio.")
        return texto

    @field_validator("codigo_correto")
    @classmethod
    def validar_codigos(cls, valor: str) -> str:
        if valor.upper() == "NENHUM":
            return "NENHUM"
        codigos = [codigo.strip() for codigo in valor.split("|")]
        if any(not codigo.isdigit() for codigo in codigos):
            raise ValueError("Use códigos numéricos separados por '|' ou NENHUM.")
        return "|".join(codigos)


def ler_casos(caminho: Path = CAMINHO_CASOS) -> list[CasoAvaliacao]:
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        if leitor.fieldnames != CABECALHOS:
            raise ValueError(
                "O casos.csv deve ter as colunas item;unidade;codigo_correto."
            )

        casos: list[CasoAvaliacao] = []
        for numero_linha, linha in enumerate(leitor, start=2):
            if not any(
                isinstance(valor, str) and valor.strip()
                for valor in linha.values()
            ):
                continue
            try:
                casos.append(CasoAvaliacao.model_validate(linha))
            except ValidationError as erro:
                raise ValueError(f"Linha {numero_linha} inválida: {erro}") from erro
    return casos


def busca_acertou(
    caso: CasoAvaliacao, candidatos: list[CandidatoSinapi]
) -> bool:
    if caso.codigo_correto == "NENHUM":
        return not candidatos
    codigos_corretos = set(caso.codigo_correto.split("|"))
    return any(candidato.codigo in codigos_corretos for candidato in candidatos)


def imprimir_taxa(titulo: str, acertos: int, total: int) -> None:
    if total == 0:
        print(f"{titulo}: sem casos aplicáveis (0 casos).")
        return
    taxa = 100 * acertos / total
    print(f"{titulo}: {acertos}/{total} ({taxa:.1f}%).")


def imprimir_falha_busca(
    caso: CasoAvaliacao, candidatos: list[CandidatoSinapi]
) -> None:
    print(f"- {caso.item} [{caso.unidade}], correto: {caso.codigo_correto}")
    if not candidatos:
        print("  Candidatos recebidos: nenhum")
        return
    print("  Candidatos recebidos:")
    for candidato in candidatos:
        print(
            f"  - {candidato.codigo} | {candidato.unidade} | "
            f"{candidato.descricao}"
        )


def medir_escolha(
    casos_e_candidatos: list[tuple[CasoAvaliacao, list[CandidatoSinapi]]],
) -> int:
    from app.servico_ia import (
        CandidatoEnviado,
        ErroExtracaoIA,
        ItemComCandidatos,
        escolher_codigos,
    )

    itens: list[ItemComCandidatos] = []
    casos_escolha: list[CasoAvaliacao] = []
    for caso, candidatos in casos_e_candidatos:
        if not candidatos or not busca_acertou(caso, candidatos):
            continue
        indice = len(itens)
        itens.append(
            ItemComCandidatos(
                indice=indice,
                descricao=caso.item,
                quantidade=1,
                unidade=caso.unidade,
                candidatos=[
                    CandidatoEnviado(
                        codigo=candidato.codigo,
                        descricao=candidato.descricao,
                        unidade=candidato.unidade,
                    )
                    for candidato in candidatos
                ],
            )
        )
        casos_escolha.append(caso)

    if not itens:
        imprimir_taxa("Escolha (buscas corretas com candidatos)", 0, 0)
        return 0

    try:
        escolhas = escolher_codigos(itens)
    except ErroExtracaoIA as erro:
        print(f"Falha ao escolher códigos com IA: {erro}", file=sys.stderr)
        return 2

    acertos = 0
    falhas: list[tuple[CasoAvaliacao, str | None]] = []
    for item, caso in zip(itens, casos_escolha):
        escolhido = escolhas.get(item.indice)
        codigos_corretos = set(caso.codigo_correto.split("|"))
        if escolhido in codigos_corretos:
            acertos += 1
        else:
            falhas.append((caso, escolhido))

    imprimir_taxa(
        "Escolha (buscas corretas com candidatos)",
        acertos,
        len(casos_escolha),
    )
    if falhas:
        print("Erros de escolha:")
        for caso, escolhido in falhas:
            print(
                f"- {caso.item} [{caso.unidade}], correto: "
                f"{caso.codigo_correto}, escolhido: {escolhido or 'null'}"
            )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mede a busca e a escolha SINAPI.")
    parser.add_argument(
        "--com-ia",
        action="store_true",
        help="mede também a escolha dos códigos com o modelo configurado",
    )
    argumentos = parser.parse_args(argv)

    try:
        casos = ler_casos()
    except (OSError, ValueError) as erro:
        print(f"Erro ao ler {CAMINHO_CASOS}: {erro}", file=sys.stderr)
        return 2

    if not casos:
        print("Nenhum caso preenchido em avaliacao/casos.csv; nada a medir.")
        return 0

    resultados = [
        (caso, buscar_candidatos(caso.item, caso.unidade)) for caso in casos
    ]
    falhas_busca = [
        (caso, candidatos)
        for caso, candidatos in resultados
        if not busca_acertou(caso, candidatos)
    ]
    imprimir_taxa("Busca", len(casos) - len(falhas_busca), len(casos))
    if falhas_busca:
        print("Falhas de busca:")
        for caso, candidatos in falhas_busca:
            imprimir_falha_busca(caso, candidatos)

    if argumentos.com_ia:
        return medir_escolha(resultados)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
