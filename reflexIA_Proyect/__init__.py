"""
Conector de MySQL: PyMySQL en vez de mysqlclient (tarea B-2).

En Windows, mysqlclient cifra la conexión con Schannel (el TLS de Windows) y
falla contra TiDB Cloud con "SEC_E_DECRYPT_FAILURE". PyMySQL está escrito en
Python y usa el módulo ssl de Python, que sí conecta, en Windows y en Render.

Django busca el módulo "MySQLdb" (el de mysqlclient); install_as_MySQLdb()
hace que lo encuentre en PyMySQL. Django 6.1 exige mysqlclient 2.2.1 o
superior, así que PyMySQL se presenta con esa versión.
"""

import pymysql

pymysql.version_info = (2, 2, 1, 'final', 0)
pymysql.install_as_MySQLdb()
