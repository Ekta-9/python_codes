import sqlite3
import requests

from pathlib import Path

db_name = Path(__file__).resolve().parent / "data" / "books.db"
url = "https://openlibrary.org/search.json?q=python+programming"

# handle when the API is unavailable (network error, timeout, or bad status)
try:
    response = requests.get(url, timeout=10)
except requests.exceptions.RequestException as error:
    print("API is unavailable or failed to connect:", error)
    exit()

if response.status_code != 200:
    print("API returned an error status code:", response.status_code)
    exit()

data = response.json()
docs = data.get("docs", [])

#extracting fields and handling missing author names or publication years
prepared_books = []

for book in docs:
    #title
    title = book.get("title")
    if not title:
        title = "Unknown Title"

    #author
    authors = book.get("author_name")
    if isinstance(authors, list) and len(authors) > 0:
        author = ", ".join(authors)
    elif authors:
        author = str(authors)
    else:
        author = "Unknown Author"

    #publication
    year = book.get("first_publish_year")
    if isinstance(year, int):
        publication_year = year
    else:
        publication_year = None

    prepared_books.append((title, author, publication_year))

#connecting to SQLite, detect duplicates
conn = sqlite3.connect(db_name)

try:
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            author TEXT,
            publication_year INTEGER
        )
    """)

    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_books_unique
        ON books (title, author, publication_year)
    """)

    cursor.execute("SELECT COUNT(*) FROM books")
    rows_before = cursor.fetchone()[0]

    cursor.executemany("""
        INSERT OR IGNORE INTO books (title, author, publication_year)
        VALUES (?, ?, ?)
    """, prepared_books)

    conn.commit()

    cursor.execute("SELECT COUNT(*) FROM books")
    rows_after = cursor.fetchone()[0]
    new_rows = rows_after - rows_before
    
    #checking table structure
    print("\n--- Table Columns ---")
    cursor.execute("PRAGMA table_info(books)")
    for column in cursor.fetchall():
        col_name = column[1]
        col_type = column[2]
        print("Column:", col_name, "| Type:", col_type)

    print("\n--- Summary ---")
    print("Rows before:", rows_before)
    print("New rows added (duplicates skipped):", new_rows)
    print("Total rows in database:", rows_after)

finally:
    conn.close()
    print("\nDatabase connection closed.")