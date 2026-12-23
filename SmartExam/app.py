import os, base64, re
from datetime import datetime, timedelta
from functools import wraps

import cv2
import numpy as np
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-key")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "smart_exam"),
}

def get_db():
    return mysql.connector.connect(**DB_CONFIG)

def query_db(sql, params=(), one=False, commit=False):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        result = cur.fetchone() if one else cur.fetchall()
        if commit:
            conn.commit()
        return result
    finally:
        cur.close()
        conn.close()

def login_required(role=None):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("index"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator

@app.route("/")
def index():
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))
    if session.get("role") == "student":
        return redirect(url_for("student_dashboard"))
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Enter your name, a valid email and a password of at least 6 characters.", "error")
            return redirect(url_for("register"))
        try:
            query_db(
                "INSERT INTO users (name,email,password_hash,role) VALUES (%s,%s,%s,'student')",
                (name, email, generate_password_hash(password)), commit=True
            )
            flash("Registration successful. Please log in.", "success")
            return redirect(url_for("login"))
        except Error:
            flash("That email may already be registered. Please try another.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = query_db("SELECT * FROM users WHERE email=%s", (email,), one=True)
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "student_dashboard"))
        flash("Incorrect email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/student")
@login_required("student")
def student_dashboard():
    exams = query_db("SELECT * FROM exams WHERE is_active=1 ORDER BY created_at DESC")
    return render_template("student_dashboard.html", exams=exams)

@app.route("/admin")
@login_required("admin")
def admin_dashboard():
    exams = query_db("""
        SELECT e.*, (SELECT COUNT(*) FROM exam_attempts a WHERE a.exam_id=e.id) AS attempts
        FROM exams e ORDER BY e.created_at DESC
    """)
    students = query_db("SELECT COUNT(*) AS total FROM users WHERE role='student'", one=True)["total"]
    return render_template("admin_dashboard.html", exams=exams, students=students)

@app.route("/admin/exams/create", methods=["GET", "POST"])
@login_required("admin")
def create_exam():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        duration = request.form.get("duration", "30")
        try:
            duration = max(1, min(240, int(duration)))
        except ValueError:
            duration = 30
        if not title:
            flash("Please enter an exam title.", "error")
            return redirect(url_for("create_exam"))
        query_db("INSERT INTO exams (title,duration_minutes,created_by) VALUES (%s,%s,%s)",
                 (title, duration, session["user_id"]), commit=True)
        flash("Exam created. Now add questions.", "success")
        exam = query_db("SELECT id FROM exams WHERE title=%s ORDER BY id DESC LIMIT 1", (title,), one=True)
        return redirect(url_for("manage_questions", exam_id=exam["id"]))
    return render_template("create_exam.html")

@app.route("/admin/exams/<int:exam_id>/questions", methods=["GET", "POST"])
@login_required("admin")
def manage_questions(exam_id):
    exam = query_db("SELECT * FROM exams WHERE id=%s", (exam_id,), one=True)
    if not exam:
        return "Exam not found", 404
    if request.method == "POST":
        question = request.form.get("question", "").strip()
        options = [request.form.get(f"option{i}", "").strip() for i in range(1, 5)]
        correct = request.form.get("correct", "")
        if not question or any(not x for x in options) or correct not in ["1", "2", "3", "4"]:
            flash("Fill in the question, all four options and correct answer.", "error")
        else:
            query_db("""INSERT INTO questions
                (exam_id,question_text,option1,option2,option3,option4,correct_option)
                VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (exam_id, question, *options, int(correct)), commit=True)
            flash("Question added.", "success")
    questions = query_db("SELECT id,question_text FROM questions WHERE exam_id=%s ORDER BY id", (exam_id,))
    return render_template("manage_questions.html", exam=exam, questions=questions)

@app.route("/admin/exams/<int:exam_id>/toggle", methods=["POST"])
@login_required("admin")
def toggle_exam(exam_id):
    query_db("UPDATE exams SET is_active=1-is_active WHERE id=%s", (exam_id,), commit=True)
    return redirect(url_for("admin_dashboard"))

@app.route("/exam/<int:exam_id>", methods=["GET", "POST"])
@login_required("student")
def take_exam(exam_id):
    exam = query_db("SELECT * FROM exams WHERE id=%s AND is_active=1", (exam_id,), one=True)
    if not exam:
        flash("This exam is unavailable.", "error")
        return redirect(url_for("student_dashboard"))
    if request.method == "POST":
        attempt = query_db("""SELECT * FROM exam_attempts WHERE exam_id=%s AND student_id=%s
                              AND submitted_at IS NULL ORDER BY id DESC LIMIT 1""",
                            (exam_id, session["user_id"]), one=True)
        if not attempt:
            flash("Your exam session was not found. Please start again.", "error")
            return redirect(url_for("student_dashboard"))
        questions = query_db("SELECT id,correct_option FROM questions WHERE exam_id=%s", (exam_id,))
        score = 0
        for q in questions:
            answer = request.form.get(f"q_{q['id']}")
            if answer:
                query_db("INSERT INTO student_answers (attempt_id,question_id,selected_option) VALUES (%s,%s,%s)",
                         (attempt["id"], q["id"], int(answer)), commit=True)
                if int(answer) == q["correct_option"]:
                    score += 1
        query_db("UPDATE exam_attempts SET score=%s,submitted_at=NOW() WHERE id=%s",
                 (score, attempt["id"]), commit=True)
        flash(f"Exam submitted. Your score: {score}/{len(questions)}", "success")
        return redirect(url_for("student_dashboard"))

    existing = query_db("""SELECT id FROM exam_attempts WHERE exam_id=%s AND student_id=%s
                           AND submitted_at IS NULL ORDER BY id DESC LIMIT 1""",
                        (exam_id, session["user_id"]), one=True)
    if existing:
        attempt_id = existing["id"]
    else:
        cur = get_db()
        try:
            c = cur.cursor()
            c.execute("INSERT INTO exam_attempts (exam_id,student_id) VALUES (%s,%s)", (exam_id, session["user_id"]))
            cur.commit()
            attempt_id = c.lastrowid
        finally:
            c.close()
            cur.close()
    questions = query_db("SELECT id,question_text,option1,option2,option3,option4 FROM questions WHERE exam_id=%s", (exam_id,))
    return render_template("exam.html", exam=exam, questions=questions, attempt_id=attempt_id)

@app.route("/face-log", methods=["POST"])
@login_required("student")
def face_log():
    data = request.get_json(silent=True) or {}
    attempt_id = data.get("attempt_id")
    status = data.get("status")
    if status not in ("one_face", "no_face", "multiple_faces"):
        return jsonify(ok=False, error="Invalid status"), 400
    attempt = query_db("SELECT id FROM exam_attempts WHERE id=%s AND student_id=%s AND submitted_at IS NULL",
                       (attempt_id, session["user_id"]), one=True)
    if not attempt:
        return jsonify(ok=False, error="Invalid attempt"), 403
    query_db("INSERT INTO face_detection_logs (attempt_id,status) VALUES (%s,%s)",
             (attempt_id, status), commit=True)
    return jsonify(ok=True)

@app.route("/detect-face", methods=["POST"])
@login_required("student")
def detect_face():
    """Receives a single webcam frame, detects face count, and stores only the count/status."""
    data = request.get_json(silent=True) or {}
    image_data = data.get("image", "")
    attempt_id = data.get("attempt_id")
    attempt = query_db("SELECT id FROM exam_attempts WHERE id=%s AND student_id=%s AND submitted_at IS NULL",
                       (attempt_id, session["user_id"]), one=True)
    if not attempt or "," not in image_data:
        return jsonify(ok=False, error="Invalid frame or attempt"), 400
    try:
        raw = base64.b64decode(image_data.split(",", 1)[1])
        arr = np.frombuffer(raw, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Invalid image")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(45, 45))
        count = len(faces)
        status = "no_face" if count == 0 else ("one_face" if count == 1 else "multiple_faces")
        query_db("INSERT INTO face_detection_logs (attempt_id,status) VALUES (%s,%s)",
                 (attempt_id, status), commit=True)
        return jsonify(ok=True, count=count, status=status)
    except Exception:
        return jsonify(ok=False, error="Could not process webcam frame"), 400

@app.route("/admin/results")
@login_required("admin")
def results():
    rows = query_db("""
        SELECT a.id, u.name AS student, e.title AS exam, a.score, a.submitted_at
        FROM exam_attempts a JOIN users u ON u.id=a.student_id
        JOIN exams e ON e.id=a.exam_id
        WHERE a.submitted_at IS NOT NULL ORDER BY a.submitted_at DESC
    """)
    return render_template("results.html", results=rows)

@app.route("/admin/results/<int:attempt_id>")
@login_required("admin")
def result_detail(attempt_id):
    attempt = query_db("""
        SELECT a.id, u.name AS student, e.title AS exam,
               a.score, a.submitted_at
        FROM exam_attempts a
        JOIN users u ON u.id = a.student_id
        JOIN exams e ON e.id = a.exam_id
        WHERE a.id = %s AND a.submitted_at IS NOT NULL
    """, (attempt_id,), one=True)

    if not attempt:
        return "Result not found", 404

    answers = query_db("""
        SELECT q.question_text, q.option1, q.option2,
               q.option3, q.option4, q.correct_option,
               sa.selected_option
        FROM student_answers sa
        JOIN questions q ON q.id = sa.question_id
        WHERE sa.attempt_id = %s
    """, (attempt_id,))

    return render_template(
        "result_detail.html",
        attempt=attempt,
        answers=answers
    )

if __name__ == "__main__":
    app.run(debug=True)
