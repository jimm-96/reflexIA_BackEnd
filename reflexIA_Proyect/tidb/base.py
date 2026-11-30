"""
Backend de base de datos para TiDB (producción, tarea B-6).

Es django_tidb con un solo ajuste. TiDB no acepta un valor por defecto en
columnas JSON, TEXT ni BLOB, ni siquiera entre paréntesis como MySQL 8:

    ALTER TABLE ... ADD COLUMN `relato` json DEFAULT ('{}') NOT NULL  -> error 1064

django_tidb 6.0.1 lo evita apagando `_supports_limited_data_type_defaults`,
pero Django 6.1 ya no revisa esa propiedad, así que con 6.1 el ajuste se
pierde y fallan las migraciones que agregan un campo JSON a una tabla que ya
existe (por ejemplo, la 0011). Aquí se devuelve el comportamiento de
Django 6.0: la columna se agrega sin valor por defecto y Django llena las
filas que ya existían con un UPDATE.

Cuando django_tidb declare soporte para Django 6.1, este backend se puede
borrar y volver a ENGINE = 'django_tidb' en settings.py.
"""

from django_tidb.base import DatabaseWrapper as TiDBDatabaseWrapper
from django_tidb.schema import DatabaseSchemaEditor as TiDBSchemaEditor


class DatabaseSchemaEditor(TiDBSchemaEditor):
    def skip_default(self, field):
        return self._is_limited_data_type(field) or super().skip_default(field)


class DatabaseWrapper(TiDBDatabaseWrapper):
    SchemaEditorClass = DatabaseSchemaEditor
