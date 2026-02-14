from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_file, g, flash
import joblib
import io
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import sqlite3
from datetime import datetime
import os
import random

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, 'model/sleep_model.pkl')
DB_PATH = os.path.join(BASE_DIR, 'sleep.db')

app = Flask(__name__)
app.secret_key = 'secret123'

# ---------- Admin credentials ----------
ADMIN_EMAIL = 'admin@gmail.com'
ADMIN_PASSWORD = 'admin123'

# ---------- Load Model ----------
try:
    model = joblib.load(MODEL_PATH)
    print("Model loaded successfully")
except Exception as e:
    print("Error loading model, using dummy model:", e)
    class DummyModel:
        def predict(self, X):
            return [random.randint(0, 4) for _ in X]
    model = DummyModel()

# ---------- Prediction texts & advice ----------
prediction_statements = {
    0: "Great! 👍 You are not showing signs of sleep disorder 🌜.",
    1: "⚠️ Sleep Apnea 💤",
    2: "😴 Insomnia 🌙",
    3: "🚨 Narcolepsy 🛌",
    4: "⚡ Restless Leg Syndrome 🦵"
}

advice_points = {
    0: ["Maintain a regular sleep schedule.", "Avoid caffeine before bed.", "Keep bedroom dark and quiet.", "Exercise daily but not before bed."],
    1: ["Avoid alcohol and smoking.", "Sleep on your side.", "Maintain healthy weight.", "Consult a sleep specialist."],
    2: ["Avoid screens before sleep.", "Try relaxation techniques.", "Maintain fixed bedtime.", "Limit caffeine and heavy meals at night."],
    3: ["Get enough regular sleep.", "Avoid driving if drowsy.", "Consult a neurologist.", "Use scheduled naps carefully."],
    4: ["Stretch legs before bed.", "Avoid caffeine and nicotine.", "Regular exercise helps.", "Consult your doctor if symptoms persist."]
}

# ---------- Database setup ----------
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exc):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    db = get_db()
    db.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT, email TEXT UNIQUE, password TEXT)''')
    db.execute('''CREATE TABLE IF NOT EXISTS predictions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT, pred_code INTEGER, pred_text TEXT,
        sleep_quality REAL, stress_level REAL, created_at TEXT)''')
    db.commit()

    # Add admin if not exists
    cur = db.execute("SELECT * FROM users WHERE email=?", (ADMIN_EMAIL,))
    if not cur.fetchone():
        db.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)",
                   ('Admin', ADMIN_EMAIL, ADMIN_PASSWORD))
        db.commit()

with app.app_context():
    init_db()

# ---------- ROUTES ----------

@app.route('/')
def root():
    return redirect(url_for('login'))

# ---------- Register ----------
@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name','').strip()
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','').strip()
        if not name or not email or not password:
            return render_template('register.html', msg="Please fill all fields.")
        db = get_db()
        try:
            db.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)",(name,email,password))
            db.commit()
            flash("Registration successful. Please login.", "success")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            return render_template('register.html', msg="Email already exists.")
    return render_template('register.html')

# ---------- Login ----------
@app.route('/login', methods=['GET', 'POST'])
def login():

    # Only clear user-specific session, NOT flash messages
    session.pop('user_email', None)
    session.pop('user_name', None)
    session.pop('is_admin', None)
    session.pop('last_result', None)

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email=? AND password=?",
            (email, password)
        ).fetchone()

        if user is None:
            flash("Invalid email or password.", "danger")
            return redirect(url_for('login'))

        # Store session
        session['user_email'] = user['email']
        session['user_name'] = user['name']

        # Admin
        if user['email'] == ADMIN_EMAIL and user['password'] == ADMIN_PASSWORD:
            session['is_admin'] = True
            return redirect(url_for('dashboard'))

        # Normal User
        session['is_admin'] = False
        return redirect(url_for('predict_page'))

    return render_template('login.html')

# ---------- Logout ----------
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ---------- Profile ----------
@app.route('/profile', methods=['GET','POST'])
def profile():
    if not session.get('user_email'):
        return redirect(url_for('login'))
    db = get_db()
    email = session['user_email']
    if request.method == 'POST':
        name = request.form.get('name','').strip()
        current_pwd = request.form.get('current_password','')
        new_pwd = request.form.get('new_password','')
        confirm_pwd = request.form.get('confirm_password','')
        cur = db.execute("SELECT password FROM users WHERE email=?",(email,))
        row = cur.fetchone()
        if row and row['password'] != current_pwd:
            flash("Incorrect current password.", "danger")
            return redirect(url_for('profile'))
        if name:
            db.execute("UPDATE users SET name=? WHERE email=?",(name,email))
            session['user_name'] = name
        if new_pwd:
            if new_pwd != confirm_pwd:
                flash("Passwords do not match.", "danger")
                return redirect(url_for('profile'))
            db.execute("UPDATE users SET password=? WHERE email=?",(new_pwd,email))
        db.commit()
        flash("Profile updated successfully!", "success")
        return redirect(url_for('profile'))
    cur = db.execute("SELECT name,email FROM users WHERE email=?",(email,))
    user = cur.fetchone()
    return render_template('profile.html', user=user)

# ---------- Predict Page ----------
@app.route('/predict_page')
def predict_page():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    return render_template('predict.html', username=session.get('user_name'))

# ---------- Predict API ----------
@app.route('/predict', methods=['POST'])
def predict():
    if not session.get('user_email'):
        return redirect(url_for('login'))

    try:
        data = request.form
        inputs = [float(data.get(f'feature{i}', 0)) for i in range(1, 13)]
        print("DEBUG: Inputs to model:", inputs)

        pred = int(model.predict([inputs])[0])
        print("DEBUG: Predicted class:", pred)

        text = prediction_statements.get(pred, "Unknown")
        advice = advice_points.get(pred, [])

        db = get_db()
        db.execute(
            '''INSERT INTO predictions (email, pred_code, pred_text, sleep_quality, stress_level, created_at)
               VALUES (?, ?, ?, ?, ?, ?)''',
            (
                session['user_email'],
                pred,
                text,
                float(data.get('feature5', 0)),
                float(data.get('feature7', 0)),
                datetime.utcnow().isoformat()
            )
        )
        db.commit()

        session['last_result'] = {
            'prediction_text': text,
            'advice': advice,
            'sleep_quality': float(data.get('feature5', 0)),
            'stress_level': float(data.get('feature7', 0))
        }

        return redirect(url_for('result'))

    except Exception as e:
        flash(f"Error: {str(e)}", "danger")
        return redirect(url_for('predict_page'))

# ---------- Result Page ----------
@app.route('/result')
def result():
    if not session.get('user_email'):
        return redirect(url_for('login'))

    last = session.get('last_result')
    if not last:
        return redirect(url_for('predict_page'))

    return render_template('result.html',
                           last=last,
                           username=session.get('user_name'),
                           email=session.get('user_email'))

# ---------- Admin Dashboard ----------
@app.route('/dashboard')
def dashboard():
    if not session.get('is_admin'):
        return redirect(url_for('login'))
    db = get_db()
    total_users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]-1
    total_preds = db.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    rows = db.execute("SELECT pred_code,COUNT(*) cnt FROM predictions GROUP BY pred_code").fetchall()
    disorder_counts = [0]*5
    for r in rows:
        if 0<=r['pred_code']<5:
            disorder_counts[r['pred_code']] = r['cnt']
    recent = db.execute("SELECT * FROM predictions ORDER BY created_at DESC LIMIT 10").fetchall()
    return render_template('dashboard.html', total_users=total_users,total_predictions=total_preds,
                           disorder_counts=disorder_counts,recent=recent)

# ---------- Download PDF ----------
@app.route('/download_pdf')
def download_pdf():
    if not session.get('user_email'):
        return redirect(url_for('login'))
    last_result = request.args.get('last_result')
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    pdf.setTitle("Sleep Disorder Report")
    y=750
    pdf.drawString(60,y,"Sleep Disorder Prediction Report")
    pdf.drawString(60,y-20,f"Name: {session['user_name']}")
    pdf.drawString(60,y-40,f"Email: {session['user_email']}")
    pdf.drawString(60,y-70,f"Result: {last_result or 'N/A'}")
    pdf.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="sleep_report.pdf")

if __name__ == '__main__':
    app.run(debug=True)
