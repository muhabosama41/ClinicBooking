"""Creates clinic.db with schema + sample data. Run: python init_db.py"""
import sqlite3
from datetime import date, timedelta
from werkzeug.security import generate_password_hash as h
con = sqlite3.connect("clinic.db"); con.execute("PRAGMA foreign_keys=ON")
con.executescript(open("schema.sql").read())
U = [("Admin","admin@clinic.com","admin123","admin"),
     ("Dr. Ahmed Hassan","ahmed@clinic.com","doctor123","doctor"),
     ("Dr. Sara Ali","sara@clinic.com","doctor123","doctor"),
     ("Dr. Omar Khaled","omar@clinic.com","doctor123","doctor"),
     ("Mona Samir","mona@patient.com","patient123","patient"),
     ("Youssef Adel","youssef@patient.com","patient123","patient")]
for n,e,p,r in U: con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",(n,e,h(p),r))
for s in ["Cardiology","Dermatology","Pediatrics","Dentistry"]: con.execute("INSERT INTO specialties(name) VALUES(?)",(s,))
con.executemany("INSERT INTO doctors(user_id,specialty_id,bio) VALUES(?,?,?)",
  [(2,1,"Consultant cardiologist, 12 years of experience."),(3,2,"Skin and hair specialist."),(4,3,"Child healthcare and vaccinations.")])
days=["Sunday","Monday","Tuesday","Wednesday","Thursday"]
for d in (1,2,3):
    for day in days: con.execute("INSERT INTO schedules(doctor_id,day,start_time,end_time) VALUES(?,?,?,?)",(d,day,"10:00","14:00"))
t=date.today()
while t.strftime("%A") not in days: t+=timedelta(days=1)
t=t+timedelta(days=1)
while t.strftime("%A") not in days: t+=timedelta(days=1)
ds=t.isoformat()
con.executemany("INSERT INTO appointments(patient_id,doctor_id,date,time,status) VALUES(?,?,?,?,?)",
  [(5,1,ds,"10:00","pending"),(6,1,ds,"11:00","accepted"),(5,2,ds,"12:00","pending")])
con.commit(); print("clinic.db created")
