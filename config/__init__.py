"""
Use PyMySQL (pure Python) as Django's MySQL driver.

Django's MySQL backend imports the C-based "MySQLdb" module (mysqlclient).
PyMySQL can stand in for it, which keeps the Docker image free of compilers
and OS packages. Django 5.2 checks for mysqlclient >= 2.2.1, so the version
PyMySQL reports is set to match.
"""
try:
    import pymysql

    pymysql.version_info = (2, 2, 1, "final", 0)
    pymysql.install_as_MySQLdb()
except ImportError:  # pragma: no cover - only needed when using MySQL
    pass
