from __future__ import annotations

import pymysql

# Permite usar PyMySQL como driver MySQLdb compatible con Django 5.x sin compilar mysqlclient en Windows.
pymysql.version_info = (2, 2, 1, "final", 0)
pymysql.install_as_MySQLdb()
