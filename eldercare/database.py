import sqlite3, os
from flask import g
from dotenv import load_dotenv

load_dotenv()

DATABASE = os.environ.get('SQLITE_DB_PATH', os.path.join(os.path.dirname(__file__), 'eldercare.db'))

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
    return db

def init_db():
    db = get_db()
    db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'senior',
            dob TEXT,
            address TEXT,
            emergency_contact TEXT,
            blood_group TEXT,
            allergies TEXT,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS caregiver_patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            caregiver_id INTEGER REFERENCES users(id),
            patient_id INTEGER REFERENCES users(id),
            linked_at TEXT
        );

        CREATE TABLE IF NOT EXISTS doctor_patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doctor_id INTEGER REFERENCES users(id),
            patient_id INTEGER REFERENCES users(id),
            linked_at TEXT
        );

        CREATE TABLE IF NOT EXISTS medications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            name TEXT NOT NULL,
            dosage TEXT,
            schedule TEXT DEFAULT 'morning',
            notes TEXT,
            active INTEGER DEFAULT 1,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS medication_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            medication_id INTEGER REFERENCES medications(id),
            patient_id INTEGER REFERENCES users(id),
            taken_at TEXT,
            status TEXT DEFAULT 'taken'
        );

        CREATE TABLE IF NOT EXISTS mood_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            score INTEGER NOT NULL,
            voice_note TEXT,
            timestamp TEXT
        );

        CREATE TABLE IF NOT EXISTS vitals_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            heart_rate INTEGER,
            bp_systolic INTEGER,
            bp_diastolic INTEGER,
            spo2 INTEGER,
            temperature REAL,
            timestamp TEXT
        );

        CREATE TABLE IF NOT EXISTS sos_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            triggered_at TEXT,
            location_lat TEXT,
            location_lng TEXT,
            status TEXT DEFAULT 'triggered',
            acknowledged_at TEXT
        );

        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            doctor_id INTEGER REFERENCES users(id),
            title TEXT,
            appointment_date TEXT,
            notes TEXT,
            status TEXT DEFAULT 'scheduled'
        );

        CREATE TABLE IF NOT EXISTS cognitive_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            game_type TEXT,
            score INTEGER,
            reaction_time INTEGER,
            timestamp TEXT
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id),
            message TEXT,
            type TEXT DEFAULT 'info',
            read INTEGER DEFAULT 0,
            timestamp TEXT
        );

        CREATE TABLE IF NOT EXISTS sleep_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            bedtime TEXT,
            waketime TEXT,
            duration_hours REAL,
            quality INTEGER,
            notes TEXT,
            log_date TEXT
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            steps INTEGER DEFAULT 0,
            exercise_minutes INTEGER DEFAULT 0,
            notes TEXT,
            log_date TEXT
        );

        CREATE TABLE IF NOT EXISTS clinical_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER REFERENCES users(id),
            doctor_id INTEGER REFERENCES users(id),
            note TEXT,
            diagnosis TEXT,
            created_at TEXT
        );
    ''')
    db.commit()

    # Seed demo data if empty
    existing = db.execute('SELECT COUNT(*) as cnt FROM users').fetchone()['cnt']
    if existing == 0:
        import hashlib
        def hp(p): return hashlib.sha256(p.encode()).hexdigest()
        from datetime import datetime, timedelta
        now = datetime.now()

        db.execute("INSERT INTO users (name,phone,password_hash,role,dob,blood_group,allergies,created_at) VALUES (?,?,?,?,?,?,?,?)",
                   ('Rajesh Kumar','9876543210',hp('senior123'),'senior','1950-05-15','B+','Penicillin',now.isoformat()))
        db.execute("INSERT INTO users (name,phone,password_hash,role,created_at) VALUES (?,?,?,?,?)",
                   ('Priya Kumar','9876543211',hp('caregiver123'),'caregiver',now.isoformat()))
        db.execute("INSERT INTO users (name,phone,password_hash,role,created_at) VALUES (?,?,?,?,?)",
                   ('Dr. Anitha Sharma','9876543212',hp('doctor123'),'doctor',now.isoformat()))

        db.execute("INSERT INTO caregiver_patients (caregiver_id,patient_id,linked_at) VALUES (2,1,?)",(now.isoformat(),))
        db.execute("INSERT INTO doctor_patients (doctor_id,patient_id,linked_at) VALUES (3,1,?)",(now.isoformat(),))

        # Seed medications
        for name,dosage,sched in [('Amlodipine','5mg','morning'),('Metformin','500mg','morning'),
                                   ('Atorvastatin','10mg','evening'),('Aspirin','75mg','morning')]:
            db.execute("INSERT INTO medications (patient_id,name,dosage,schedule,active,created_at) VALUES (1,?,?,?,1,?)",
                       (name,dosage,sched,now.isoformat()))

        # Seed mood logs
        moods = [4,3,4,5,3,2,4,5,4,3,4,4,3,5]
        for i,s in enumerate(moods):
            d = (now - timedelta(days=len(moods)-i)).isoformat()
            db.execute("INSERT INTO mood_logs (patient_id,score,timestamp) VALUES (1,?,?)",(s,d))

        # Seed vitals
        import random
        random.seed(42)
        for i in range(14):
            d = (now - timedelta(days=14-i)).isoformat()
            db.execute("INSERT INTO vitals_logs (patient_id,heart_rate,bp_systolic,bp_diastolic,spo2,temperature,timestamp) VALUES (1,?,?,?,?,?,?)",
                       (random.randint(68,88), random.randint(118,138), random.randint(75,88),
                        random.randint(96,99), round(random.uniform(36.4,37.1),1), d))

        # Seed sleep logs
        for i in range(10):
            d = (now - timedelta(days=10-i)).strftime('%Y-%m-%d')
            db.execute("INSERT INTO sleep_logs (patient_id,bedtime,waketime,duration_hours,quality,log_date) VALUES (1,?,?,?,?,?)",
                       ('22:30','06:15',random.uniform(6.5,8.5),random.randint(3,5),d))

        # Seed activity logs
        for i in range(10):
            d = (now - timedelta(days=10-i)).strftime('%Y-%m-%d')
            db.execute("INSERT INTO activity_logs (patient_id,steps,exercise_minutes,log_date) VALUES (1,?,?,?)",
                       (random.randint(2000,6500),random.randint(15,45),d))

        # Seed medication logs
        for med_id in range(1, 5):
            for days_ago in range(7):
                d = (now - timedelta(days=days_ago)).isoformat()
                if random.random() > 0.15:
                    db.execute("INSERT INTO medication_logs (medication_id,patient_id,taken_at,status) VALUES (?,1,?,'taken')",
                               (med_id, d))

        # Seed appointment
        appt_date = (now + timedelta(days=3)).strftime('%Y-%m-%d %H:%M')
        db.execute("INSERT INTO appointments (patient_id,doctor_id,title,appointment_date,status) VALUES (1,3,'Monthly Check-up',?,'scheduled')",(appt_date,))

        # Seed notifications
        db.execute("INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (1,'💊 Time to take your morning medications!','info',0,?)",(now.isoformat(),))
        db.execute("INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (2,'✅ Rajesh Kumar took Amlodipine','info',0,?)",(now.isoformat(),))
        db.execute("INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (3,'📋 New patient data available for Rajesh Kumar','info',0,?)",(now.isoformat(),))

        db.commit()
