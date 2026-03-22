from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from database import init_db, get_db
import hashlib, os, json
from datetime import datetime, timedelta
from functools import wraps

from flask.json.provider import DefaultJSONProvider
import sqlite3

class RowJSONProvider(DefaultJSONProvider):
    def default(self, o):
        if isinstance(o, sqlite3.Row):
            return dict(o)
        return super().default(o)

app = Flask(__name__)
app.json = RowJSONProvider(app)

from dotenv import load_dotenv
load_dotenv()

app.secret_key = os.environ.get('SECRET_KEY', 'eldercare_secret_2024_niranjan')

# ─── AUTH HELPERS ───────────────────────────────────────────────
def hash_password(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            if role and session.get('role') != role:
                flash('Access denied.', 'error')
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated
    return decorator

# ─── INIT ────────────────────────────────────────────────────────
@app.before_request
def init():
    init_db()

# ─── LANDING / AUTH ──────────────────────────────────────────────
@app.route('/')
def index():
    if 'user_id' in session:
        role = session.get('role')
        if role == 'senior':   return redirect(url_for('senior_dashboard'))
        if role == 'caregiver':return redirect(url_for('caregiver_dashboard'))
        if role == 'doctor':   return redirect(url_for('doctor_dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        phone = request.form.get('phone','').strip()
        password = request.form.get('password','').strip()
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE phone=? AND password_hash=?',
                          (phone, hash_password(password))).fetchone()
        if user:
            session['user_id'] = user['id']
            session['name']    = user['name']
            session['role']    = user['role']
            session['phone']   = user['phone']
            if user['role'] == 'senior':    return redirect(url_for('senior_dashboard'))
            if user['role'] == 'caregiver': return redirect(url_for('caregiver_dashboard'))
            if user['role'] == 'doctor':    return redirect(url_for('doctor_dashboard'))
        flash('Invalid credentials. Please try again.', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        name     = request.form.get('name','').strip()
        phone    = request.form.get('phone','').strip()
        password = request.form.get('password','').strip()
        role     = request.form.get('role','senior')
        dob      = request.form.get('dob','')
        db = get_db()
        exists = db.execute('SELECT id FROM users WHERE phone=?',(phone,)).fetchone()
        if exists:
            flash('Phone already registered.','error')
            return render_template('register.html')
        db.execute('INSERT INTO users (name,phone,password_hash,role,dob,created_at) VALUES (?,?,?,?,?,?)',
                   (name, phone, hash_password(password), role, dob, datetime.now().isoformat()))
        db.commit()
        flash('Registration successful! Please login.','success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ═══════════════════════════════════════════════════════════════════
#  SENIOR ROUTES
# ═══════════════════════════════════════════════════════════════════
@app.route('/senior/dashboard')
@login_required('senior')
def senior_dashboard():
    db = get_db()
    uid = session['user_id']
    today = datetime.now().strftime('%Y-%m-%d')

    # Today's medications
    meds = db.execute('''
        SELECT m.*, 
               (SELECT COUNT(*) FROM medication_logs ml WHERE ml.medication_id=m.id 
                AND DATE(ml.taken_at)=? AND ml.status='taken') as taken_today
        FROM medications m WHERE m.patient_id=? AND m.active=1
    ''', (today, uid)).fetchall()

    # Latest vitals
    vitals = db.execute(
        'SELECT * FROM vitals_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 1', (uid,)
    ).fetchone()

    # Today's mood
    mood = db.execute(
        'SELECT * FROM mood_logs WHERE patient_id=? AND DATE(timestamp)=? ORDER BY timestamp DESC LIMIT 1',
        (uid, today)
    ).fetchone()

    # Upcoming appointment
    appt = db.execute(
        'SELECT a.*, u.name as doctor_name FROM appointments a JOIN users u ON a.doctor_id=u.id WHERE a.patient_id=? AND a.appointment_date>=? ORDER BY a.appointment_date LIMIT 1',
        (uid, today)
    ).fetchone()

    # Unread notifications
    notifs = db.execute(
        'SELECT * FROM notifications WHERE user_id=? AND read=0 ORDER BY timestamp DESC LIMIT 5', (uid,)
    ).fetchall()

    # Adherence score (last 7 days)
    total_meds = db.execute('SELECT COUNT(*) as cnt FROM medications WHERE patient_id=? AND active=1',(uid,)).fetchone()['cnt']
    taken_logs = db.execute('''
        SELECT COUNT(*) as cnt FROM medication_logs WHERE patient_id=? AND status='taken'
        AND taken_at >= date('now','-7 days')
    ''', (uid,)).fetchone()['cnt']
    adherence = round((taken_logs / max(total_meds * 7, 1)) * 100)
    adherence = min(adherence, 100)

    import random
    quotes = [
        "Age is an issue of mind over matter. If you don't mind, it doesn't matter.",
        "Beautiful young people are accidents of nature, but beautiful old people are works of art.",
        "You are never too old to set another goal or to dream a new dream.",
        "The longer I live the more beautiful life becomes.",
        "Count your age by friends, not years. Count your life by smiles, not tears."
    ]
    daily_quote = random.choice(quotes)

    return render_template('senior/dashboard.html',
        meds=meds, vitals=vitals, mood=mood, appt=appt,
        notifs=notifs, adherence=adherence, now=datetime.now(),
        quote=daily_quote
    )

@app.route('/senior/sos', methods=['POST'])
@login_required('senior')
def senior_sos():
    db = get_db()
    uid = session['user_id']
    lat = request.json.get('lat','')
    lng = request.json.get('lng','')
    db.execute('INSERT INTO sos_alerts (patient_id, triggered_at, location_lat, location_lng, status) VALUES (?,?,?,?,?)',
               (uid, datetime.now().isoformat(), lat, lng, 'triggered'))
    db.commit()
    # Notify caregiver
    caregiver = db.execute(
        'SELECT u.id FROM users u JOIN caregiver_patients cp ON u.id=cp.caregiver_id WHERE cp.patient_id=?',(uid,)
    ).fetchone()
    if caregiver:
        db.execute('INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (?,?,?,0,?)',
                   (caregiver['id'], f'🚨 SOS ALERT from {session["name"]}! Immediate response required.', 'critical', datetime.now().isoformat()))
        db.commit()
    return jsonify({'status':'ok','message':'SOS sent!'})

@app.route('/senior/mood', methods=['GET','POST'])
@login_required('senior')
def senior_mood():
    db = get_db()
    uid = session['user_id']
    if request.method == 'POST':
        score = int(request.form.get('score', 3))
        note  = request.form.get('note','')
        db.execute('INSERT INTO mood_logs (patient_id, score, voice_note, timestamp) VALUES (?,?,?,?)',
                   (uid, score, note, datetime.now().isoformat()))
        db.commit()
        # Alert caregiver if critical
        if score <= 2:
            caregiver = db.execute(
                'SELECT u.id FROM users u JOIN caregiver_patients cp ON u.id=cp.caregiver_id WHERE cp.patient_id=?',(uid,)
            ).fetchone()
            if caregiver:
                db.execute('INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (?,?,?,0,?)',
                           (caregiver['id'], f'⚠️ {session["name"]} reported low mood (score {score}/5). Please check in.','warning', datetime.now().isoformat()))
                db.commit()
        flash('Mood recorded. Thank you!','success')
        return redirect(url_for('senior_dashboard'))
    # Mood history last 14 days
    history = db.execute(
        'SELECT * FROM mood_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 14',(uid,)
    ).fetchall()
    return render_template('senior/mood.html', history=history)

@app.route('/senior/vitals', methods=['GET','POST'])
@login_required('senior')
def senior_vitals():
    db = get_db()
    uid = session['user_id']
    if request.method == 'POST':
        hr  = request.form.get('heart_rate','')
        sys = request.form.get('bp_sys','')
        dia = request.form.get('bp_dia','')
        spo = request.form.get('spo2','')
        tmp = request.form.get('temperature','')
        db.execute('INSERT INTO vitals_logs (patient_id, heart_rate, bp_systolic, bp_diastolic, spo2, temperature, timestamp) VALUES (?,?,?,?,?,?,?)',
                   (uid, hr or None, sys or None, dia or None, spo or None, tmp or None, datetime.now().isoformat()))
        db.commit()
        flash('Vitals logged successfully!','success')
        return redirect(url_for('senior_vitals'))
    logs = db.execute(
        'SELECT * FROM vitals_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 20',(uid,)
    ).fetchall()
    return render_template('senior/vitals.html', logs=logs)

@app.route('/senior/medications', methods=['GET','POST'])
@login_required('senior')
def senior_medications():
    db = get_db()
    uid = session['user_id']
    today = datetime.now().strftime('%Y-%m-%d')
    if request.method == 'POST':
        med_id = request.form.get('med_id')
        db.execute('INSERT INTO medication_logs (medication_id, patient_id, taken_at, status) VALUES (?,?,?,?)',
                   (med_id, uid, datetime.now().isoformat(), 'taken'))
        db.commit()
        # Notify caregiver
        med = db.execute('SELECT name FROM medications WHERE id=?',(med_id,)).fetchone()
        caregiver = db.execute('SELECT u.id FROM users u JOIN caregiver_patients cp ON u.id=cp.caregiver_id WHERE cp.patient_id=?',(uid,)).fetchone()
        if caregiver and med:
            db.execute('INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (?,?,?,0,?)',
                       (caregiver['id'],f'✅ {session["name"]} took {med["name"]}','info',datetime.now().isoformat()))
            db.commit()
        flash('Medication marked as taken!','success')
        return redirect(url_for('senior_medications'))
    meds = db.execute('''
        SELECT m.*, 
               (SELECT COUNT(*) FROM medication_logs ml WHERE ml.medication_id=m.id 
                AND DATE(ml.taken_at)=? AND ml.status='taken') as taken_today
        FROM medications m WHERE m.patient_id=? AND m.active=1
    ''', (today, uid)).fetchall()
    return render_template('senior/medications.html', meds=meds, now=datetime.now())

@app.route('/senior/games')
@login_required('senior')
def senior_games():
    db = get_db()
    uid = session['user_id']
    scores = db.execute(
        'SELECT * FROM cognitive_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 10',(uid,)
    ).fetchall()
    return render_template('senior/games.html', scores=scores)

@app.route('/api/cognitive/save', methods=['POST'])
@login_required('senior')
def save_cognitive():
    db = get_db()
    uid = session['user_id']
    data = request.json
    db.execute('INSERT INTO cognitive_logs (patient_id, game_type, score, reaction_time, timestamp) VALUES (?,?,?,?,?)',
               (uid, data.get('game_type'), data.get('score'), data.get('reaction_time'), datetime.now().isoformat()))
    db.commit()
    return jsonify({'status':'ok'})

@app.route('/senior/sleep', methods=['GET','POST'])
@login_required('senior')
def senior_sleep():
    db = get_db()
    uid = session['user_id']
    if request.method == 'POST':
        bedtime  = request.form.get('bedtime','')
        waketime = request.form.get('waketime','')
        quality  = int(request.form.get('quality', 3))
        notes    = request.form.get('notes','')
        # Calculate duration
        try:
            bt = datetime.strptime(bedtime, '%H:%M')
            wt = datetime.strptime(waketime, '%H:%M')
            duration = (wt - bt).seconds / 3600
            if duration < 0: duration += 24
        except: duration = 0
        db.execute('INSERT INTO sleep_logs (patient_id, bedtime, waketime, duration_hours, quality, notes, log_date) VALUES (?,?,?,?,?,?,?)',
                   (uid, bedtime, waketime, round(duration,1), quality, notes, datetime.now().strftime('%Y-%m-%d')))
        db.commit()
        flash('Sleep logged!','success')
        return redirect(url_for('senior_sleep'))
    logs = db.execute('SELECT * FROM sleep_logs WHERE patient_id=? ORDER BY log_date DESC LIMIT 14',(uid,)).fetchall()
    return render_template('senior/sleep.html', logs=logs)

@app.route('/senior/activity', methods=['GET','POST'])
@login_required('senior')
def senior_activity():
    db = get_db()
    uid = session['user_id']
    if request.method == 'POST':
        steps    = request.form.get('steps', 0)
        exercise = request.form.get('exercise_minutes', 0)
        notes    = request.form.get('notes','')
        db.execute('INSERT INTO activity_logs (patient_id, steps, exercise_minutes, notes, log_date) VALUES (?,?,?,?,?)',
                   (uid, steps, exercise, notes, datetime.now().strftime('%Y-%m-%d')))
        db.commit()
        flash('Activity logged!','success')
        return redirect(url_for('senior_activity'))
    logs = db.execute('SELECT * FROM activity_logs WHERE patient_id=? ORDER BY log_date DESC LIMIT 14',(uid,)).fetchall()
    return render_template('senior/activity.html', logs=logs)

@app.route('/senior/profile')
@login_required('senior')
def senior_profile():
    db = get_db()
    uid = session['user_id']
    user = db.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
    caregiver = db.execute('''
        SELECT u.* FROM users u JOIN caregiver_patients cp ON u.id=cp.caregiver_id WHERE cp.patient_id=?
    ''',(uid,)).fetchone()
    doctor = db.execute('''
        SELECT u.* FROM users u JOIN doctor_patients dp ON u.id=dp.doctor_id WHERE dp.patient_id=?
    ''',(uid,)).fetchone()
    return render_template('senior/profile.html', user=user, caregiver=caregiver, doctor=doctor)

# ═══════════════════════════════════════════════════════════════════
#  CAREGIVER ROUTES
# ═══════════════════════════════════════════════════════════════════
@app.route('/caregiver/dashboard')
@login_required('caregiver')
def caregiver_dashboard():
    db = get_db()
    cid = session['user_id']
    today = datetime.now().strftime('%Y-%m-%d')

    # Linked seniors
    patients = db.execute('''
        SELECT u.*, 
               (SELECT score FROM mood_logs WHERE patient_id=u.id ORDER BY timestamp DESC LIMIT 1) as latest_mood,
               (SELECT timestamp FROM mood_logs WHERE patient_id=u.id ORDER BY timestamp DESC LIMIT 1) as mood_time,
               (SELECT heart_rate FROM vitals_logs WHERE patient_id=u.id ORDER BY timestamp DESC LIMIT 1) as latest_hr,
               (SELECT COUNT(*) FROM sos_alerts WHERE patient_id=u.id AND status='triggered') as active_sos
        FROM users u JOIN caregiver_patients cp ON u.id=cp.patient_id WHERE cp.caregiver_id=?
    ''', (cid,)).fetchall()

    # All notifications
    notifs = db.execute(
        'SELECT * FROM notifications WHERE user_id=? ORDER BY timestamp DESC LIMIT 20', (cid,)
    ).fetchall()

    unread = sum(1 for n in notifs if not n['read'])

    # SOS alerts
    sos = db.execute('''
        SELECT s.*, u.name as patient_name FROM sos_alerts s 
        JOIN users u ON s.patient_id=u.id 
        JOIN caregiver_patients cp ON s.patient_id=cp.patient_id
        WHERE cp.caregiver_id=? ORDER BY s.triggered_at DESC LIMIT 10
    ''', (cid,)).fetchall()

    return render_template('caregiver/dashboard.html',
        patients=patients, notifs=notifs, unread=unread, sos=sos, today=today
    )

@app.route('/caregiver/patient/<int:pid>')
@login_required('caregiver')
def caregiver_patient(pid):
    db  = get_db()
    cid = session['user_id']
    # Verify link
    link = db.execute('SELECT * FROM caregiver_patients WHERE caregiver_id=? AND patient_id=?',(cid,pid)).fetchone()
    if not link:
        flash('Patient not found.','error')
        return redirect(url_for('caregiver_dashboard'))
    patient = db.execute('SELECT * FROM users WHERE id=?',(pid,)).fetchone()

    # Mood history
    moods = db.execute('SELECT * FROM mood_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 14',(pid,)).fetchall()
    moods_json = json.dumps([{'date': m['timestamp'][:10], 'score': m['score']} for m in moods])

    # Vitals history
    vitals = db.execute('SELECT * FROM vitals_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 14',(pid,)).fetchall()

    # Medication adherence
    today = datetime.now().strftime('%Y-%m-%d')
    meds = db.execute('''
        SELECT m.*, 
               (SELECT COUNT(*) FROM medication_logs ml WHERE ml.medication_id=m.id AND DATE(ml.taken_at)=? AND ml.status='taken') as taken_today
        FROM medications m WHERE m.patient_id=? AND m.active=1
    ''', (today, pid)).fetchall()

    total_prescribed = len(meds) * 7
    taken_count = db.execute('''
        SELECT COUNT(*) as cnt FROM medication_logs WHERE patient_id=? AND status='taken'
        AND taken_at >= date('now','-7 days')
    ''', (pid,)).fetchone()['cnt']
    adherence = round((taken_count / max(total_prescribed, 1)) * 100)

    # Sleep
    sleep = db.execute('SELECT * FROM sleep_logs WHERE patient_id=? ORDER BY log_date DESC LIMIT 7',(pid,)).fetchall()

    # Activity
    activity = db.execute('SELECT * FROM activity_logs WHERE patient_id=? ORDER BY log_date DESC LIMIT 7',(pid,)).fetchall()

    return render_template('caregiver/patient.html',
        patient=patient, moods=moods, moods_json=moods_json,
        vitals=vitals, meds=meds, adherence=min(adherence,100),
        sleep=sleep, activity=activity
    )

@app.route('/caregiver/add_medication', methods=['GET','POST'])
@login_required('caregiver')
def caregiver_add_medication():
    db  = get_db()
    cid = session['user_id']
    patients = db.execute('SELECT u.* FROM users u JOIN caregiver_patients cp ON u.id=cp.patient_id WHERE cp.caregiver_id=?',(cid,)).fetchall()
    if request.method == 'POST':
        pid      = request.form.get('patient_id')
        name     = request.form.get('name','')
        dosage   = request.form.get('dosage','')
        schedule = request.form.get('schedule','morning')
        notes    = request.form.get('notes','')
        db.execute('INSERT INTO medications (patient_id, name, dosage, schedule, notes, active, created_at) VALUES (?,?,?,?,?,1,?)',
                   (pid, name, dosage, schedule, notes, datetime.now().isoformat()))
        db.commit()
        # Notify senior
        db.execute('INSERT INTO notifications (user_id, message, type, read, timestamp) VALUES (?,?,?,0,?)',
                   (pid, f'💊 New medication added: {name} {dosage} ({schedule})', 'info', datetime.now().isoformat()))
        db.commit()
        flash('Medication added successfully!','success')
        return redirect(url_for('caregiver_dashboard'))
    return render_template('caregiver/add_medication.html', patients=patients)

@app.route('/caregiver/link_patient', methods=['GET','POST'])
@login_required('caregiver')
def caregiver_link_patient():
    db  = get_db()
    cid = session['user_id']
    if request.method == 'POST':
        phone = request.form.get('phone','').strip()
        patient = db.execute('SELECT * FROM users WHERE phone=? AND role="senior"',(phone,)).fetchone()
        if not patient:
            flash('No senior found with that phone number.','error')
        else:
            exists = db.execute('SELECT * FROM caregiver_patients WHERE caregiver_id=? AND patient_id=?',(cid, patient['id'])).fetchone()
            if exists:
                flash('Already linked!','info')
            else:
                db.execute('INSERT INTO caregiver_patients (caregiver_id, patient_id, linked_at) VALUES (?,?,?)',
                           (cid, patient['id'], datetime.now().isoformat()))
                db.commit()
                flash(f'Linked to {patient["name"]} successfully!','success')
        return redirect(url_for('caregiver_dashboard'))
    return render_template('caregiver/link_patient.html')

@app.route('/caregiver/acknowledge_sos/<int:sos_id>', methods=['POST'])
@login_required('caregiver')
def ack_sos(sos_id):
    db = get_db()
    db.execute('UPDATE sos_alerts SET status=?, acknowledged_at=? WHERE id=?',
               ('acknowledged', datetime.now().isoformat(), sos_id))
    db.commit()
    return jsonify({'status':'ok'})

@app.route('/caregiver/notifications/read', methods=['POST'])
@login_required('caregiver')
def mark_notifs_read():
    db = get_db()
    db.execute('UPDATE notifications SET read=1 WHERE user_id=?',(session['user_id'],))
    db.commit()
    return jsonify({'status':'ok'})

# ═══════════════════════════════════════════════════════════════════
#  DOCTOR ROUTES
# ═══════════════════════════════════════════════════════════════════
@app.route('/doctor/dashboard')
@login_required('doctor')
def doctor_dashboard():
    db  = get_db()
    did = session['user_id']

    patients = db.execute('''
        SELECT u.*,
               (SELECT score FROM mood_logs WHERE patient_id=u.id ORDER BY timestamp DESC LIMIT 1) as latest_mood,
               (SELECT heart_rate FROM vitals_logs WHERE patient_id=u.id ORDER BY timestamp DESC LIMIT 1) as latest_hr,
               (SELECT bp_systolic FROM vitals_logs WHERE patient_id=u.id ORDER BY timestamp DESC LIMIT 1) as latest_bp
        FROM users u JOIN doctor_patients dp ON u.id=dp.patient_id WHERE dp.doctor_id=?
    ''', (did,)).fetchall()

    today_appts = db.execute('''
        SELECT a.*, u.name as patient_name FROM appointments a
        JOIN users u ON a.patient_id=u.id
        JOIN doctor_patients dp ON a.patient_id=dp.patient_id
        WHERE dp.doctor_id=? AND DATE(a.appointment_date)=?
        ORDER BY a.appointment_date
    ''', (did, datetime.now().strftime('%Y-%m-%d'))).fetchall()

    # SOS alerts for doctor patients
    sos = db.execute('''
        SELECT s.*, u.name as patient_name FROM sos_alerts s
        JOIN users u ON s.patient_id=u.id
        JOIN doctor_patients dp ON s.patient_id=dp.patient_id
        WHERE dp.doctor_id=? AND s.status='triggered'
        ORDER BY s.triggered_at DESC LIMIT 5
    ''', (did,)).fetchall()

    notifs = db.execute('SELECT * FROM notifications WHERE user_id=? AND read=0 ORDER BY timestamp DESC LIMIT 10',(did,)).fetchall()

    return render_template('doctor/dashboard.html',
        patients=patients, today_appts=today_appts, sos=sos, notifs=notifs
    )

@app.route('/doctor/patient/<int:pid>')
@login_required('doctor')
def doctor_patient(pid):
    db  = get_db()
    did = session['user_id']
    patient = db.execute('SELECT * FROM users WHERE id=?',(pid,)).fetchone()

    vitals  = db.execute('SELECT * FROM vitals_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 30',(pid,)).fetchall()
    moods   = db.execute('SELECT * FROM mood_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 30',(pid,)).fetchall()
    meds    = db.execute('SELECT * FROM medications WHERE patient_id=? AND active=1',(pid,)).fetchall()
    cog     = db.execute('SELECT * FROM cognitive_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 10',(pid,)).fetchall()
    notes   = db.execute('SELECT * FROM clinical_notes WHERE patient_id=? AND doctor_id=? ORDER BY created_at DESC LIMIT 10',(pid,did)).fetchall()
    sleep   = db.execute('SELECT * FROM sleep_logs WHERE patient_id=? ORDER BY log_date DESC LIMIT 14',(pid,)).fetchall()
    activity = db.execute('SELECT * FROM activity_logs WHERE patient_id=? ORDER BY log_date DESC LIMIT 14',(pid,)).fetchall()

    vitals_json = json.dumps([{
        'date': v['timestamp'][:10],
        'hr': v['heart_rate'],
        'bp': v['bp_systolic']
    } for v in vitals])
    moods_json = json.dumps([{'date': m['timestamp'][:10], 'score': m['score']} for m in moods])

    total_meds = len(meds) * 7
    taken = db.execute('''
        SELECT COUNT(*) as cnt FROM medication_logs WHERE patient_id=? AND status='taken'
        AND taken_at >= date('now','-7 days')
    ''', (pid,)).fetchone()['cnt']
    adherence = min(round((taken / max(total_meds, 1)) * 100), 100)

    return render_template('doctor/patient.html',
        patient=patient, vitals=vitals, moods=moods, meds=meds,
        cog=cog, notes=notes, sleep=sleep, activity=activity,
        vitals_json=vitals_json, moods_json=moods_json, adherence=adherence
    )

@app.route('/doctor/add_note/<int:pid>', methods=['POST'])
@login_required('doctor')
def doctor_add_note(pid):
    db  = get_db()
    did = session['user_id']
    note = request.form.get('note','')
    diagnosis = request.form.get('diagnosis','')
    db.execute('INSERT INTO clinical_notes (patient_id, doctor_id, note, diagnosis, created_at) VALUES (?,?,?,?,?)',
               (pid, did, note, diagnosis, datetime.now().isoformat()))
    db.commit()
    # Notify senior
    db.execute('INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (?,?,?,0,?)',
               (pid, f'📋 Dr. {session["name"]} added a clinical note to your health record.', 'info', datetime.now().isoformat()))
    db.commit()
    flash('Clinical note saved!','success')
    return redirect(url_for('doctor_patient', pid=pid))

@app.route('/doctor/prescribe/<int:pid>', methods=['POST'])
@login_required('doctor')
def doctor_prescribe(pid):
    db  = get_db()
    did = session['user_id']
    name     = request.form.get('name','')
    dosage   = request.form.get('dosage','')
    schedule = request.form.get('schedule','morning')
    notes    = request.form.get('notes','')
    db.execute('INSERT INTO medications (patient_id, name, dosage, schedule, notes, active, created_at) VALUES (?,?,?,?,?,1,?)',
               (pid, name, dosage, schedule, notes, datetime.now().isoformat()))
    db.commit()
    db.execute('INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (?,?,?,0,?)',
               (pid, f'💊 Dr. {session["name"]} prescribed: {name} {dosage}', 'info', datetime.now().isoformat()))
    db.commit()
    flash('Prescription added!','success')
    return redirect(url_for('doctor_patient', pid=pid))

@app.route('/doctor/schedule_appointment/<int:pid>', methods=['POST'])
@login_required('doctor')
def doctor_schedule_appt(pid):
    db  = get_db()
    did = session['user_id']
    appt_date = request.form.get('appointment_date','')
    title     = request.form.get('title','Consultation')
    notes     = request.form.get('notes','')
    db.execute('INSERT INTO appointments (patient_id, doctor_id, title, appointment_date, notes, status) VALUES (?,?,?,?,?,"scheduled")',
               (pid, did, title, appt_date, notes))
    db.commit()
    db.execute('INSERT INTO notifications (user_id,message,type,read,timestamp) VALUES (?,?,?,0,?)',
               (pid, f'📅 Appointment scheduled with Dr. {session["name"]} on {appt_date}', 'info', datetime.now().isoformat()))
    db.commit()
    flash('Appointment scheduled!','success')
    return redirect(url_for('doctor_patient', pid=pid))

@app.route('/doctor/link_patient', methods=['GET','POST'])
@login_required('doctor')
def doctor_link_patient():
    db  = get_db()
    did = session['user_id']
    if request.method == 'POST':
        phone = request.form.get('phone','').strip()
        patient = db.execute('SELECT * FROM users WHERE phone=? AND role="senior"',(phone,)).fetchone()
        if not patient:
            flash('No senior found with that phone number.','error')
        else:
            exists = db.execute('SELECT * FROM doctor_patients WHERE doctor_id=? AND patient_id=?',(did, patient['id'])).fetchone()
            if exists:
                flash('Already linked!','info')
            else:
                db.execute('INSERT INTO doctor_patients (doctor_id, patient_id, linked_at) VALUES (?,?,?)',
                           (did, patient['id'], datetime.now().isoformat()))
                db.commit()
                flash(f'Linked to patient {patient["name"]} successfully!','success')
        return redirect(url_for('doctor_dashboard'))
    return render_template('doctor/link_patient.html')

# ─── API ENDPOINTS ───────────────────────────────────────────────
@app.route('/api/notifications')
@login_required()
def api_notifications():
    db = get_db()
    notifs = db.execute(
        'SELECT * FROM notifications WHERE user_id=? AND read=0 ORDER BY timestamp DESC LIMIT 5',
        (session['user_id'],)
    ).fetchall()
    return jsonify([dict(n) for n in notifs])

@app.route('/api/vitals/chart/<int:pid>')
def api_vitals_chart(pid):
    db = get_db()
    data = db.execute(
        'SELECT timestamp, heart_rate, bp_systolic, bp_diastolic FROM vitals_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 14',(pid,)
    ).fetchall()
    return jsonify([dict(r) for r in data])

@app.route('/api/mood/chart/<int:pid>')
def api_mood_chart(pid):
    db = get_db()
    data = db.execute(
        'SELECT timestamp, score FROM mood_logs WHERE patient_id=? ORDER BY timestamp DESC LIMIT 14',(pid,)
    ).fetchall()
    return jsonify([dict(r) for r in data])

if __name__ == '__main__':
    app.run(debug=True, port=5000)
