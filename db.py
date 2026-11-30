"""db.py - connection settings for the XAMPP MySQL (MariaDB) server.

Install the connector once:   pip install mysql-connector-python
XAMPP defaults: user "root", empty password, port 3306.
Change DB_CONFIG only if you set a root password in phpMyAdmin.
"""
import mysql.connector
from mysql.connector import Error

from exceptions import DatabaseOperationError

DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "",          # XAMPP default is empty
    "database": "campusbadge",
    "autocommit": True,      # every INSERT/UPDATE/DELETE is saved immediately
}


def get_connection():
    """Open and return a connection, or raise DatabaseOperationError."""
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except Error as err:
        raise DatabaseOperationError(
            "Could not connect to MySQL. Is MySQL started in the XAMPP "
            f"Control Panel, and was campusbadge.sql imported? ({err})"
        ) from err


if __name__ == "__main__":
    conn = get_connection()
    print("Connected! Server version:", conn.get_server_info())
    conn.close()
