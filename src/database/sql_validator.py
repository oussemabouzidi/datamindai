"""AST-based read-only SQL policy for the one active DuckDB table."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError
from sqlglot.optimizer.qualify import qualify

from src.database.duckdb_manager import DuckDBManager, SchemaColumn


class SQLValidationError(ValueError):
    """A query was rejected before it could reach DuckDB."""


@dataclass(frozen=True)
class ValidatedQuery:
    """A parsed, authorized read query bound to a specific dataset schema."""

    sql: str
    schema_fingerprint: str
    referenced_tables: tuple[str, ...]
    referenced_columns: tuple[str, ...]
    _validator_id: str = field(repr=False, compare=False)


_ALLOWED_FUNCTIONS = frozenset(
    {
        # sqlglot exposes some boolean AST nodes through the Func interface.
        "AND",
        "ABS",
        "AGE",
        "APPROX_COUNT_DISTINCT",
        "AVG",
        "BOOL_AND",
        "BOOL_OR",
        "CAST",
        "CEIL",
        "CEILING",
        "CHAR_LENGTH",
        "CONCAT",
        "CONCAT_WS",
        "CONTAINS",
        "COUNT",
        "COUNT_IF",
        "CURRENT_DATE",
        "CURRENT_TIMESTAMP",
        "CUME_DIST",
        "DATE_DIFF",
        "DATE_PART",
        "DATE_TRUNC",
        "DENSE_RANK",
        "ENDS_WITH",
        "EXP",
        "FIRST_VALUE",
        "FLOOR",
        "GREATEST",
        "IF",
        "IFNULL",
        "LAST_DAY",
        "LAST_VALUE",
        "LAG",
        "LEAD",
        "LEAST",
        "LENGTH",
        "LN",
        "LOCALTIME",
        "LOCALTIMESTAMP",
        "LOG",
        "LOWER",
        "LTRIM",
        "MAX",
        "MEAN",
        "MEDIAN",
        "MIN",
        "MODE",
        "NTH_VALUE",
        "NTILE",
        "NULLIF",
        "NVL",
        "NOT",
        "OR",
        "PERCENT_RANK",
        "PI",
        "POWER",
        "QUANTILE_CONT",
        "QUANTILE_DISC",
        "RANK",
        "REGEXP_MATCHES",
        "REGEXP_REPLACE",
        "REPLACE",
        "RIGHT",
        "ROUND",
        "ROW_NUMBER",
        "RTRIM",
        "SIGN",
        "SPLIT_PART",
        "SQRT",
        "STARTS_WITH",
        "STDDEV",
        "STDDEV_POP",
        "STDDEV_SAMP",
        "STRFTIME",
        "STRPTIME",
        "STRPOS",
        "SUBSTR",
        "SUBSTRING",
        "SUM",
        "TRIM",
        "TRY_CAST",
        "TRY_STRPTIME",
        "UPPER",
        "VARIANCE",
        "VAR_POP",
        "VAR_SAMP",
    }
)
_BLOCKED_EXPRESSIONS = tuple(
    expression_type
    for expression_type in (
        getattr(exp, "Into", None),
        getattr(exp, "Lock", None),
        getattr(exp, "Placeholder", None),
        getattr(exp, "Parameter", None),
    )
    if expression_type is not None
)
_SAFE_CTE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def schema_fingerprint(schema: tuple[SchemaColumn, ...]) -> str:
    material = [(column.name, column.data_type, column.nullable) for column in schema]
    encoded = json.dumps(material, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class SQLValidator:
    """Accept one SELECT/WITH SELECT over ``dataset`` and an explicit function allowlist."""

    def __init__(self, manager: DuckDBManager) -> None:
        self._manager = manager
        self._validator_id = uuid.uuid4().hex

    def validate(self, sql: str) -> ValidatedQuery:
        if not isinstance(sql, str) or not sql.strip():
            raise SQLValidationError("La requête SQL est vide.")
        if len(sql) > 20_000:
            raise SQLValidationError("La requête dépasse la taille maximale autorisée.")

        try:
            statements = sqlglot.parse(sql, read="duckdb")
        except ParseError as exc:
            raise SQLValidationError("La syntaxe SQL est invalide ou n’est pas comprise.") from exc
        if len(statements) != 1 or statements[0] is None:
            raise SQLValidationError("Une seule instruction SQL est autorisée par requête.")

        expression = statements[0]
        if not isinstance(expression, exp.Select):
            raise SQLValidationError("Seules les requêtes SELECT et WITH ... SELECT sont autorisées.")
        if _BLOCKED_EXPRESSIONS and any(expression.find(blocked) for blocked in _BLOCKED_EXPRESSIONS):
            raise SQLValidationError("La requête contient une clause ou un paramètre non autorisé.")

        schema = self._manager.get_schema()
        cte_names = self._validate_ctes(expression)
        referenced_tables = self._validate_tables(expression, cte_names)
        self._validate_functions(expression)
        self._validate_columns(expression, schema)

        canonical_sql = expression.sql(dialect="duckdb", pretty=False)
        return ValidatedQuery(
            sql=canonical_sql,
            schema_fingerprint=schema_fingerprint(schema),
            referenced_tables=referenced_tables,
            referenced_columns=tuple(
                sorted(
                    {
                        column.name
                        for column in expression.find_all(exp.Column)
                        if column.name and column.name != "*"
                    },
                    key=str.casefold,
                )
            ),
            _validator_id=self._validator_id,
        )

    def _validate_ctes(self, expression: exp.Expression) -> set[str]:
        names: set[str] = set()
        for cte in expression.find_all(exp.CTE):
            name = cte.alias_or_name
            if not name or not _SAFE_CTE_NAME.fullmatch(name):
                raise SQLValidationError("Un nom de CTE est vide ou invalide.")
            normalized = name.casefold()
            if normalized == DuckDBManager.TABLE_NAME.casefold():
                raise SQLValidationError("Un CTE ne peut pas masquer la table active dataset.")
            names.add(normalized)
        return names

    def _validate_tables(self, expression: exp.Expression, cte_names: set[str]) -> tuple[str, ...]:
        referenced_dataset = False
        for table in expression.find_all(exp.Table):
            if not isinstance(table.this, exp.Identifier):
                raise SQLValidationError("Les fonctions de table et les sources externes ne sont pas autorisées.")
            if table.db or table.catalog:
                raise SQLValidationError("Les schémas et catalogues autres que le dataset actif sont interdits.")
            name = table.name
            normalized = name.casefold()
            if normalized in cte_names:
                continue
            if normalized != DuckDBManager.TABLE_NAME.casefold():
                raise SQLValidationError(f"Table inconnue ou interdite : « {name} ».")
            referenced_dataset = True
        return (DuckDBManager.TABLE_NAME,) if referenced_dataset else ()

    @staticmethod
    def _validate_functions(expression: exp.Expression) -> None:
        for function in expression.find_all(exp.Func):
            try:
                name = function.sql_name().upper()
            except (AttributeError, ValueError):
                raise SQLValidationError("La requête contient une fonction non reconnue.") from None
            if name not in _ALLOWED_FUNCTIONS:
                raise SQLValidationError(f"Fonction SQL non autorisée : {name}.")

    @staticmethod
    def _validate_columns(expression: exp.Expression, schema: tuple[SchemaColumn, ...]) -> None:
        schema_dict = {
            DuckDBManager.TABLE_NAME: {column.name: column.data_type for column in schema}
        }
        try:
            # qualify() resolves aliases, CTE outputs and column ownership; it
            # raises when a referenced column is unknown or ambiguous.
            qualify(
                expression.copy(),
                dialect="duckdb",
                schema=schema_dict,
                validate_qualify_columns=True,
            )
        except Exception as exc:
            raise SQLValidationError("Une colonne est inconnue, ambiguë ou impossible à valider dans le schéma actif.") from exc
