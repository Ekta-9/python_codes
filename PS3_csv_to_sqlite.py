import csv
from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent


CSV_PATH = BASE_DIR / "data" / "students.csv"
DB_PATH = BASE_DIR / "data" / "students.db"

DB_PATH.parent.mkdir(parents=True, exist_ok=True)

#reading rows from students.csv
student_rows = []

with open(CSV_PATH, mode="r", encoding="utf-8", newline="") as file:
  reader = csv.DictReader(file)

  for row in reader:
    name = row.get("name", "").strip() or "Unknown Student"
    email = row.get("email", "").strip() or None
    gender = row.get("gender", "").strip() or "Unknown"

    raw_score = row.get("test_score", "")
    try:
      score = float(raw_score) if raw_score != "" else None
    except ValueError:
      score = None

    student_rows.append((name, email, gender, score))

# connecting to SQLite database and store records
conn = sqlite3.connect(DB_PATH)

try:
  cursor = conn.cursor()

  cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT UNIQUE,
            gender TEXT,
            score REAL
        )
    """)

  cursor.executemany(
      """
        INSERT OR IGNORE INTO students (name, email, gender, score)
        VALUES (?, ?, ?, ?)
    """,
      student_rows,
  )

  conn.commit()

  print("\n--- Stored Student Records ---")
  cursor.execute("SELECT id, name, email, gender, score FROM students LIMIT 10")
  for record in cursor.fetchall():
    print(record)

  cursor.execute("SELECT COUNT(*) FROM students")
  total = cursor.fetchone()[0]
  print("\nTotal records in students.db:", total)

finally:
  conn.close()
  print("Database connection closed.")