from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50))
    email = db.Column(db.String(50), unique=True)
    role = db.Column(db.String(50))
    experience_level = db.Column(db.String(20))
    resume_path = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class InterviewSession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    score = db.Column(db.Float)
    question_answers = db.Column(db.Text)  # JSON string


# ---------------- 🔥 NEW: USER PROGRESS ----------------
class UserProgress(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)

    # Chatbot
    chatbot_score = db.Column(db.Integer)

    # Mock Test
    mock_score = db.Column(db.Integer)

    # Video Interview
    confidence = db.Column(db.Integer)
    tone = db.Column(db.String(100))
    volume = db.Column(db.String(100))
    eye_contact = db.Column(db.String(100))

    created_at = db.Column(db.DateTime, default=datetime.utcnow)