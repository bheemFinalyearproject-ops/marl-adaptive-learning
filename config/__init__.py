"""Enable PyMySQL as drop-in MySQLdb driver when DB_ENGINE=mysql."""
import os

if os.environ.get("DB_ENGINE", "sqlite").lower() == "mysql":
    try:
        import pymysql
        pymysql.install_as_MySQLdb()
    except ImportError:
        pass
