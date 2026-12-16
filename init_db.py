import sqlite3
from pathlib import Path

#creating a db file
db_path = Path(__file__).resolve().parent / "data" / "books.db"
conn = sqlite3.connect(db_path)

#cursor object to run SQL commands
cursor = conn.cursor()

#creating the table
cursor.execute("""
CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    author TEXT,
    publication_year INTEGER
)
""")

#commit and close connection 
conn.commit()
conn.close()

print("Database and books table created.")