import sqlite3 as sq

# connect to sqlite3

connection = sq.connect('Database/students.db')

# create a cursor object

cursor = connection.cursor()

# create a table (if not exists)

table_info = """
CREATE TABLE IF NOT EXISTS  student(
    name VARCHAR(25),
    class VARCHAR(25),
    section VARCHAR(25),
    marks INTEGER
)
"""

cursor.execute(table_info)

# Insert Sample Records

# Insert multiple student records
students = [
    ('Sarah', 'Machine Learning', 'B', 88),
    ('John', 'Data Science', 'A', 92),
    ('Emma', 'AI', 'C', 75),
    ('Michael', 'Machine Learning', 'A', 95),
    ('Lisa', 'Data Science', 'B', 85)
]

cursor.executemany('INSERT INTO student VALUES(?,?,?,?)',students)

connection.commit()
print('Inserted Records')

cursor.execute('SELECT * FROM student')
data = cursor.fetchall()

print(line for line in data)
# close the connection
connection.close()

