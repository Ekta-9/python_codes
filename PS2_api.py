import csv
from pathlib import Path
from fastapi import FastAPI

app = FastAPI()

CSV_PATH = Path(__file__).resolve().parent / "data" / "students.csv"


@app.get("/students")
def get_students():
    students = []

    #reading synthetic student records from data/students.csv
    with open(CSV_PATH, mode="r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            students.append(row)

    #list of dictionaries into JSON
    return students