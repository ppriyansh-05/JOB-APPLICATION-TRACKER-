import os

import mysql.connector

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASS = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "JobApplicationDB")

mydb = None

try:
    # Connect to MySQL. Set DB_PASSWORD in your environment before running.
    mydb = mysql.connector.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASS,
        database=DB_NAME,
    )

    if mydb.is_connected():
        print(f"Successfully connected to the {DB_NAME} database.")
        cursor = mydb.cursor()
        cursor.execute("SHOW TABLES;")
        print("Tables in the database:")
        for tbl in cursor:
            print("  -", tbl[0])

except mysql.connector.Error as e:
    print("Connection failed! Error:", e)
