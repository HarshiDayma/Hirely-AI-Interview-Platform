from flask import Flask, render_template, request, redirect, url_for, session
from models import db, User, InterviewSession
from ai_utils import generate_question, evaluate_answer
import json
from models import UserProgress
import random , os

app = Flask(__name__)
app.secret_key = os.urandom(24)

# Database config
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///chatbot.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

with app.app_context():
    db.create_all()


# ------------------ HOME REDIRECT ------------------
@app.route('/')
def index():
    return redirect(url_for('profile'))


# ------------------ PROFILE ------------------
@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        role = request.form['role']
        experience = request.form['experience']

        # ✅ FIX: check if user already exists
        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            # Update user instead of creating duplicate
            existing_user.name = name
            existing_user.role = role
            existing_user.experience_level = experience
            db.session.commit()
            user = existing_user
        else:
            user = User(
                name=name,
                email=email,
                role=role,
                experience_level=experience
            )
            db.session.add(user)
            db.session.commit()

        session['user_id'] = user.id
        return redirect(url_for('home'))

    return render_template('profile.html')


# ------------------ HOME PAGE ------------------
@app.route('/home')
def home():
    if 'user_id' not in session:
        return redirect(url_for('profile'))

    user = User.query.get(session['user_id'])

    # 🔔 Example Notifications (dynamic logic)
    notifications = []

    # Example 1: First login
   
    # Example 2: Low score alert
    if hasattr(user, 'last_score') and user.last_score is not None:
        if user.last_score < 50:
            notifications.append("📉 Your last test score was low. Try practicing more!")

    # Example 3: General tips
    notifications.append("🚀 New mock tests available!")
    notifications.append("💡 Tip: Practice daily to improve your skills.")

    # Optional: Save last login
    from datetime import datetime
    user.last_login = datetime.utcnow()
    db.session.commit()

    return render_template(
        'home.html',
        user=user,
        notifications=notifications
    )

@app.route('/chat', methods=['GET', 'POST'])
def chat():
    if 'user_id' not in session:
        return redirect(url_for('profile'))

    # 🔥 Sidebar sessions
    sessions = InterviewSession.query.filter_by(user_id=session['user_id']).all()

    # ---------------- POST ----------------
    if request.method == 'POST':
        user_answer = request.form['answer']
        question_text = session.get('current_question')

        # ✅ Evaluate answer
        try:
            score, feedback = evaluate_answer(user_answer, question_text)
        except Exception as e:
            print("ERROR IN AI:", e)
            feedback = "AI error occurred"
            score = 5

        # ✅ Get/Create session
        session_id = session.get('session_id')

        if not session_id:
            interview_session = InterviewSession(
                user_id=session['user_id'],
                question_answers='[]',
                score=0
            )
            db.session.add(interview_session)
            db.session.commit()
            session['session_id'] = interview_session.id
        else:
            interview_session = InterviewSession.query.get(session_id)

        # ✅ Load history
        qas = json.loads(interview_session.question_answers or '[]')

        # ✅ Save Q&A
        qas.append({
            'question': question_text,
            'answer': user_answer,
            'score': score,
            'feedback': feedback
        })

        interview_session.question_answers = json.dumps(qas)

        # ✅ Update score
        interview_session.score = sum([q['score'] for q in qas]) / len(qas)

        db.session.commit()

        # ✅ Save progress
        progress = UserProgress(
            user_id=session['user_id'],
            chatbot_score=interview_session.score
        )
        db.session.add(progress)
        db.session.commit()

        # 🔥 GET DIFFICULTY + ASKED
        difficulty = session.get("difficulty", "easy")
        asked = session.get("asked_questions", [])

        # 🔥 GENERATE NEXT QUESTION
        next_question = generate_question(
            session['user_id'],
            difficulty,
            asked
        )

        # 🔥 STOP AFTER 10 QUESTIONS
        if next_question is None:
            return redirect(url_for('final_report'))

        # ✅ SAVE NEW QUESTION
        session['current_question'] = next_question
        asked.append(next_question)
        session["asked_questions"] = asked

        return render_template(
            'chat.html',
            question=next_question,
            qas=qas,
            sessions=sessions
        )

    # ---------------- GET ----------------
    session_id = session.get('session_id')

    if session_id:
        interview_session = InterviewSession.query.get(session_id)
        qas = json.loads(interview_session.question_answers or '[]')
    else:
        qas = []

    difficulty = session.get("difficulty", "easy")
    asked = session.get("asked_questions", [])

    question = session.get('current_question')

    if not question:
        question = generate_question(
            session['user_id'],
            difficulty,
            asked
        )

        # 🔥 IF COMPLETED (EDGE CASE)
        if question is None:
            return redirect(url_for('final_report'))

        session['current_question'] = question
        asked.append(question)
        session["asked_questions"] = asked

    return render_template(
        'chat.html',
        question=question,
        qas=qas,
        sessions=sessions
    )

# ------------------ DASHBOARD ------------------
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('profile'))

    user_id = session['user_id']

    # 🔹 ALL SESSIONS
    sessions = InterviewSession.query.filter_by(user_id=user_id).all()

    # ----------------------------
    # 📊 SCORES (PER SESSION)
    # ----------------------------
    scores = []
    labels = []

    total_questions = 0
    total_score_sum = 0

    for i, s in enumerate(sessions):
        if s.score is not None:
            scores.append(round(s.score, 2))
            labels.append(f"Attempt {i+1}")

        # 🔥 Extract question-level data
        qas = json.loads(s.question_answers or '[]')

        total_questions += len(qas)
        total_score_sum += sum(q['score'] for q in qas)

    # ✅ Average score (per session)
    avg_score = round(sum(scores)/len(scores), 2) if scores else 0

    # ----------------------------
    # 🧠 PERFORMANCE LEVEL
    # ----------------------------
    if avg_score >= 8:
        level = "Advanced"
    elif avg_score >= 6:
        level = "Intermediate"
    else:
        level = "Beginner"

    # ----------------------------
    # 🎯 MOCK TEST STATS
    # ----------------------------
    total_tests = len(scores)
    best_score = max(scores) if scores else 0

    # ----------------------------
    # 🧠 QUESTION-LEVEL PERFORMANCE
    # ----------------------------
    correct_answers = 0
    weak_areas = []

    for s in sessions:
        qas = json.loads(s.question_answers or '[]')

        for q in qas:
            if q['score'] >= 6:
                correct_answers += 1
            else:
                weak_areas.append(q['question'])

    wrong_answers = total_questions - correct_answers

    # ----------------------------
    # 🎥 VIDEO ANALYSIS
    # ----------------------------
    video_data = session.get("analysis_results", [])

    if video_data:
        avg_confidence = sum(v["confidence"] for v in video_data) // len(video_data)
    else:
        avg_confidence = 0

    # ----------------------------
    # 📊 IMPROVEMENT TREND
    # ----------------------------
    improvement = 0
    if len(scores) >= 2:
        improvement = round(scores[-1] - scores[0], 2)

    job_probability = predict_job_probability(scores)

    if job_probability >= 85:
        job_message = "🔥 Excellent! You have a very high chance of getting placed."
    elif job_probability >= 70:
        job_message = "🚀 Good progress! You're close to being job-ready."
    elif job_probability >= 50:
        job_message = "⚠️ Moderate chances. Improve consistency to increase your chances."
    else:
        job_message = "❌ Low chances currently. Focus on improving your performance."

    return render_template(
        'dashboard.html',

        # Score charts
        scores=scores,
        labels=labels,

        # Summary
        avg_score=avg_score,
        best_score=best_score,
        total_tests=total_tests,
        total_sessions=len(sessions),

        # Performance
        level=level,
        correct=correct_answers,
        wrong=wrong_answers,
        total_questions=total_questions,

        # Insights
        weak_areas=weak_areas[:5],   # 🔥 show top 5 only
        improvement=improvement,

        # Video
        avg_confidence=avg_confidence,

        job_probability=job_probability,
        job_message=job_message
    )


import numpy as np

def predict_job_probability(scores):
    if len(scores) == 0:
        return 0

    scores = np.array(scores)

    # 🔹 Average performance
    avg_score = np.mean(scores)

    # 🔹 Latest performance
    latest_score = scores[-1]

    # 🔹 Trend (AI logic)
    if len(scores) > 1:
        x = np.arange(len(scores))
        slope = np.polyfit(x, scores, 1)[0]
    else:
        slope = 0

    # 🔹 Convert to percentage
    avg_part = avg_score * 10 * 0.5
    latest_part = latest_score * 10 * 0.3
    trend_part = max(0, slope * 20)   # only reward improvement

    probability = avg_part + latest_part + trend_part

    return round(min(probability, 100), 2)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('profile'))


# ------------------ MOCK TEST ROUTE ------------------
qb = {

    "Data Scientist": {

        "easy": [
            {"question": "Mean of [2,4,6,8]?", "options": ["4", "5", "6", "7"], "answer": "5"},
            {"question": "Median of [1,2,3,4,5]?", "options": ["2", "3", "4", "5"], "answer": "3"},
            {"question": "Mode means?", "options": ["Average", "Middle", "Most frequent", "Range"], "answer": "Most frequent"},
            {"question": "Which library is for data analysis?", "options": ["NumPy", "Pandas", "Matplotlib", "TensorFlow"], "answer": "Pandas"},
            {"question": "CSV stands for?", "options": ["Comma Separated Values", "Common Save Value", "Column System Value", "None"], "answer": "Comma Separated Values"},
            {"question": "Which plot shows distribution?", "options": ["Line", "Bar", "Histogram", "Pie"], "answer": "Histogram"},
            {"question": "Python is?", "options": ["Compiled", "Interpreted", "Low-level", "Assembly"], "answer": "Interpreted"},
            {"question": "Which is a Python datatype?", "options": ["List", "Tuple", "Dict", "All"], "answer": "All"},
            {"question": "Function to read CSV in pandas?", "options": ["read_csv()", "open()", "load()", "readfile()"], "answer": "read_csv()"},
            {"question": "Which library is for visualization?", "options": ["Matplotlib", "Pandas", "NumPy", "Sklearn"], "answer": "Matplotlib"},
            {"question": "Range means?", "options": ["Max-Min", "Average", "Median", "Mode"], "answer": "Max-Min"},
            {"question": "What is dataset?", "options": ["Collection of data", "Single value", "Model", "Graph"], "answer": "Collection of data"},
            {"question": "Which is not a visualization tool?", "options": ["Matplotlib", "Seaborn", "NumPy", "Plotly"], "answer": "NumPy"},
            {"question": "Which is numeric type?", "options": ["int", "str", "list", "dict"], "answer": "int"},
            {"question": "Which is used for arrays?", "options": ["NumPy", "Flask", "Django", "HTML"], "answer": "NumPy"},
            {"question": "Missing values handled by?", "options": ["fillna()", "drop()", "mean()", "None"], "answer": "fillna()"},
            {"question": "Shape gives?", "options": ["Rows & Columns", "Values", "Types", "Index"], "answer": "Rows & Columns"},
            {"question": "Head() does?", "options": ["First rows", "Last rows", "Sort", "Filter"], "answer": "First rows"},
            {"question": "Tail() does?", "options": ["Last rows", "First rows", "Sort", "Filter"], "answer": "Last rows"},
            {"question": "Which is ML library?", "options": ["Scikit-learn", "NumPy", "Pandas", "Matplotlib"], "answer": "Scikit-learn"}
        ],

        "medium": [
            {"question": "ROC curve shows?", "options": ["TPR vs FPR", "Accuracy vs Precision", "Loss vs Epochs", "None"], "answer": "TPR vs FPR"},
            {"question": "Overfitting means?", "options": ["Good train bad test", "Good test", "Bad both", "None"], "answer": "Good train bad test"},
            {"question": "Underfitting means?", "options": ["Too simple model", "Too complex", "Perfect", "None"], "answer": "Too simple model"},
            {"question": "Classification algorithm?", "options": ["Logistic Regression", "Linear Regression", "KMeans", "PCA"], "answer": "Logistic Regression"},
            {"question": "Regression metric?", "options": ["MSE", "Accuracy", "Recall", "Precision"], "answer": "MSE"},
            {"question": "Confusion matrix is?", "options": ["Classification table", "Graph", "Model", "Dataset"], "answer": "Classification table"},
            {"question": "Feature scaling?", "options": ["Normalize data", "Delete data", "Split data", "Encode"], "answer": "Normalize data"},
            {"question": "Cross validation?", "options": ["Multiple testing", "Cleaning", "Training once", "None"], "answer": "Multiple testing"},
            {"question": "Bias is?", "options": ["Error due to assumptions", "Noise error", "Perfect", "None"], "answer": "Error due to assumptions"},
            {"question": "Variance is?", "options": ["Model sensitivity", "Mean", "Median", "None"], "answer": "Model sensitivity"},
            {"question": "KNN stands for?", "options": ["K Nearest Neighbors", "Known Network Node", "Kernel Node Net", "None"], "answer": "K Nearest Neighbors"},
            {"question": "Clustering example?", "options": ["KMeans", "Linear Regression", "Logistic", "None"], "answer": "KMeans"},
            {"question": "PCA used for?", "options": ["Dimensionality reduction", "Classification", "Regression", "Sorting"], "answer": "Dimensionality reduction"},
            {"question": "Standardization formula uses?", "options": ["Mean & Std", "Min & Max", "Only mean", "None"], "answer": "Mean & Std"},
            {"question": "Train-test split used for?", "options": ["Model evaluation", "Cleaning", "Scaling", "None"], "answer": "Model evaluation"},
            {"question": "Precision formula?", "options": ["TP/(TP+FP)", "TP/(TP+FN)", "Accuracy", "None"], "answer": "TP/(TP+FP)"},
            {"question": "Recall formula?", "options": ["TP/(TP+FN)", "TP/(TP+FP)", "Accuracy", "None"], "answer": "TP/(TP+FN)"},
            {"question": "F1 score?", "options": ["Harmonic mean", "Average", "Median", "None"], "answer": "Harmonic mean"},
            {"question": "Regularization prevents?", "options": ["Overfitting", "Underfitting", "Scaling", "None"], "answer": "Overfitting"},
            {"question": "One-hot encoding?", "options": ["Convert categorical to numeric", "Scaling", "Cleaning", "None"], "answer": "Convert categorical to numeric"}
        ],

        "hard": [
            {"question": "L1 regularization?", "options": ["Absolute weights sum", "Squares", "Scaling", "None"], "answer": "Absolute weights sum"},
            {"question": "L2 regularization?", "options": ["Squared weights sum", "Absolute", "Normalize", "None"], "answer": "Squared weights sum"},
            {"question": "Gradient descent?", "options": ["Optimization", "Clustering", "Metric", "None"], "answer": "Optimization"},
            {"question": "Entropy?", "options": ["Impurity measure", "Accuracy", "Loss", "None"], "answer": "Impurity measure"},
            {"question": "Gini index?", "options": ["Impurity measure", "Accuracy", "Loss", "None"], "answer": "Impurity measure"},
            {"question": "Bagging?", "options": ["Bootstrap aggregation", "Boosting", "Clustering", "None"], "answer": "Bootstrap aggregation"},
            {"question": "Boosting?", "options": ["Sequential learning", "Parallel", "Clustering", "None"], "answer": "Sequential learning"},
            {"question": "AUC?", "options": ["Area under curve", "Accuracy", "Loss", "None"], "answer": "Area under curve"},
            {"question": "Multicollinearity?", "options": ["Correlated features", "Missing values", "Noise", "None"], "answer": "Correlated features"},
            {"question": "Log loss?", "options": ["Classification loss", "Regression loss", "Accuracy", "None"], "answer": "Classification loss"},
            {"question": "Gradient vanishing problem?", "options": ["Small gradients", "Large gradients", "No data", "None"], "answer": "Small gradients"},
            {"question": "Activation function example?", "options": ["ReLU", "Mean", "Median", "None"], "answer": "ReLU"},
            {"question": "Dropout?", "options": ["Prevent overfitting", "Scaling", "Cleaning", "None"], "answer": "Prevent overfitting"},
            {"question": "Hyperparameter tuning?", "options": ["Optimize params", "Clean data", "Split data", "None"], "answer": "Optimize params"},
            {"question": "Grid search?", "options": ["Hyperparameter tuning", "Clustering", "Scaling", "None"], "answer": "Hyperparameter tuning"},
            {"question": "Random forest?", "options": ["Ensemble method", "Regression only", "Clustering", "None"], "answer": "Ensemble method"},
            {"question": "XGBoost?", "options": ["Boosting algorithm", "Clustering", "Regression only", "None"], "answer": "Boosting algorithm"},
            {"question": "Time complexity of KNN?", "options": ["High", "Low", "Constant", "None"], "answer": "High"},
            {"question": "Silhouette score?", "options": ["Clustering metric", "Regression", "Classification", "None"], "answer": "Clustering metric"},
            {"question": "Covariance?", "options": ["Relationship measure", "Accuracy", "Loss", "None"], "answer": "Relationship measure"}
        ]
    },

    "Software Engineer": {

        "easy": [
            {"question": "Which language is used for web structure?", "options": ["HTML", "Python", "C++", "Java"], "answer": "HTML"},
            {"question": "Which language is used for styling web pages?", "options": ["CSS", "HTML", "Python", "C++"], "answer": "CSS"},
            {"question": "Which language is used for web logic?", "options": ["JavaScript", "HTML", "CSS", "SQL"], "answer": "JavaScript"},
            {"question": "Which is a programming language?", "options": ["Python", "HTML", "CSS", "XML"], "answer": "Python"},
            {"question": "Which symbol is used for comments in Python?", "options": ["#", "//", "/* */", "<!-- -->"], "answer": "#"},
            {"question": "Which keyword is used to define a function in Python?", "options": ["def", "function", "fun", "define"], "answer": "def"},
            {"question": "Which data structure uses FIFO?", "options": ["Queue", "Stack", "Tree", "Graph"], "answer": "Queue"},
            {"question": "Which data structure uses LIFO?", "options": ["Stack", "Queue", "Array", "Linked List"], "answer": "Stack"},
            {"question": "Which is used to store multiple values?", "options": ["List", "int", "float", "char"], "answer": "List"},
            {"question": "Which operator is used for equality?", "options": ["==", "=", "!=", ">"], "answer": "=="},
            {"question": "Which loop runs at least once?", "options": ["do-while", "for", "while", "foreach"], "answer": "do-while"},
            {"question": "Which is a relational database?", "options": ["MySQL", "MongoDB", "Redis", "Cassandra"], "answer": "MySQL"},
            {"question": "Which command prints in Python?", "options": ["print()", "echo()", "write()", "display()"], "answer": "print()"},
            {"question": "Which is used for version control?", "options": ["Git", "Docker", "Kubernetes", "Jenkins"], "answer": "Git"},
            {"question": "Which extension is for Python files?", "options": [".py", ".java", ".cpp", ".js"], "answer": ".py"},
            {"question": "Which symbol ends a statement in C++?", "options": [";", ":", ".", ","], "answer": ";"},
            {"question": "Which is an IDE?", "options": ["VS Code", "Chrome", "Windows", "Linux"], "answer": "VS Code"},
            {"question": "Which is not a programming language?", "options": ["HTML", "Python", "Java", "C++"], "answer": "HTML"},
            {"question": "Which keyword is used for condition?", "options": ["if", "loop", "cond", "case"], "answer": "if"},
            {"question": "Which structure stores key-value pairs?", "options": ["Dictionary", "List", "Tuple", "Set"], "answer": "Dictionary"}
        ],

        "medium": [
            {"question": "Time complexity of binary search?", "options": ["O(log n)", "O(n)", "O(n^2)", "O(1)"], "answer": "O(log n)"},
            {"question": "Time complexity of linear search?", "options": ["O(n)", "O(log n)", "O(1)", "O(n^2)"], "answer": "O(n)"},
            {"question": "Which sorting is stable?", "options": ["Merge Sort", "Quick Sort", "Heap Sort", "Selection"], "answer": "Merge Sort"},
            {"question": "Which data structure for recursion?", "options": ["Stack", "Queue", "Array", "Graph"], "answer": "Stack"},
            {"question": "What is a pointer?", "options": ["Stores address", "Stores value", "Loop", "Function"], "answer": "Stores address"},
            {"question": "Which is NoSQL database?", "options": ["MongoDB", "MySQL", "PostgreSQL", "Oracle"], "answer": "MongoDB"},
            {"question": "What is REST API?", "options": ["Web service", "Database", "Language", "Protocol"], "answer": "Web service"},
            {"question": "What is HTTP?", "options": ["Protocol", "Language", "Database", "OS"], "answer": "Protocol"},
            {"question": "Which is frontend framework?", "options": ["React", "Django", "Flask", "Spring"], "answer": "React"},
            {"question": "Which is backend framework?", "options": ["Django", "HTML", "CSS", "React"], "answer": "Django"},
            {"question": "What is normalization?", "options": ["Reduce redundancy", "Increase data", "Delete data", "Sort data"], "answer": "Reduce redundancy"},
            {"question": "Which algorithm uses divide and conquer?", "options": ["Merge Sort", "Bubble Sort", "Insertion", "Selection"], "answer": "Merge Sort"},
            {"question": "Which traversal uses queue?", "options": ["BFS", "DFS", "Inorder", "Postorder"], "answer": "BFS"},
            {"question": "Which traversal uses stack?", "options": ["DFS", "BFS", "Level Order", "None"], "answer": "DFS"},
            {"question": "What is deadlock?", "options": ["Process waiting forever", "Fast execution", "Error", "None"], "answer": "Process waiting forever"},
            {"question": "Which scheduling is preemptive?", "options": ["Round Robin", "FCFS", "FIFO", "None"], "answer": "Round Robin"},
            {"question": "Which is ACID property?", "options": ["Atomicity", "Scalability", "Speed", "None"], "answer": "Atomicity"},
            {"question": "Which protocol is secure?", "options": ["HTTPS", "HTTP", "FTP", "SMTP"], "answer": "HTTPS"},
            {"question": "What is encapsulation?", "options": ["Data hiding", "Inheritance", "Polymorphism", "None"], "answer": "Data hiding"},
            {"question": "What is inheritance?", "options": ["Reuse code", "Hide data", "Override", "None"], "answer": "Reuse code"}
        ],

        "hard": [
            {"question": "Which sorting guarantees O(n log n)?", "options": ["Heap Sort", "Quick Sort", "Bubble Sort", "Insertion"], "answer": "Heap Sort"},
            {"question": "Worst case of quicksort?", "options": ["O(n^2)", "O(n log n)", "O(n)", "O(1)"], "answer": "O(n^2)"},
            {"question": "Time complexity of heap insert?", "options": ["O(log n)", "O(n)", "O(1)", "O(n log n)"], "answer": "O(log n)"},
            {"question": "What is dynamic programming?", "options": ["Optimization technique", "Sorting", "Searching", "None"], "answer": "Optimization technique"},
            {"question": "What is memoization?", "options": ["Store results", "Delete data", "Sort data", "None"], "answer": "Store results"},
            {"question": "Which is NP-complete?", "options": ["TSP", "Binary Search", "Merge Sort", "Heap Sort"], "answer": "TSP"},
            {"question": "What is race condition?", "options": ["Concurrent issue", "Sorting", "Searching", "None"], "answer": "Concurrent issue"},
            {"question": "What is mutex?", "options": ["Lock mechanism", "Loop", "Function", "None"], "answer": "Lock mechanism"},
            {"question": "Which protocol uses TCP?", "options": ["HTTP", "UDP", "IP", "ICMP"], "answer": "HTTP"},
            {"question": "What is CAP theorem?", "options": ["Consistency Availability Partition", "Speed", "Storage", "None"], "answer": "Consistency Availability Partition"},
            {"question": "Which indexing improves search?", "options": ["B-Tree", "Array", "Stack", "Queue"], "answer": "B-Tree"},
            {"question": "What is sharding?", "options": ["Data partitioning", "Sorting", "Merging", "None"], "answer": "Data partitioning"},
            {"question": "Which is eventual consistency?", "options": ["Delayed consistency", "Immediate", "None", "Exact"], "answer": "Delayed consistency"},
            {"question": "What is load balancing?", "options": ["Distribute traffic", "Store data", "Sort data", "None"], "answer": "Distribute traffic"},
            {"question": "What is microservices?", "options": ["Small services architecture", "Big system", "Database", "None"], "answer": "Small services architecture"},
            {"question": "Which design pattern is singleton?", "options": ["Single instance", "Multiple", "Loop", "None"], "answer": "Single instance"},
            {"question": "What is dependency injection?", "options": ["Provide dependencies", "Remove data", "Sort", "None"], "answer": "Provide dependencies"},
            {"question": "What is hashing?", "options": ["Key mapping", "Sorting", "Searching", "None"], "answer": "Key mapping"},
            {"question": "Collision in hashing?", "options": ["Same index", "Different index", "No data", "None"], "answer": "Same index"},
            {"question": "Time complexity of hashmap average?", "options": ["O(1)", "O(n)", "O(log n)", "O(n^2)"], "answer": "O(1)"}
        ]
    },

    "Product Manager": {

        "easy": [
            {"question": "What is MVP?", "options": ["Minimum Viable Product", "Most Valuable Product", "Market Value Plan", "None"], "answer": "Minimum Viable Product"},
            {"question": "Who is a stakeholder?", "options": ["Anyone affected by product", "Only developers", "Only users", "None"], "answer": "Anyone affected by product"},
            {"question": "What is a product?", "options": ["Solution to problem", "Code only", "UI only", "None"], "answer": "Solution to problem"},
            {"question": "What is roadmap?", "options": ["Plan of product", "Code", "Design", "None"], "answer": "Plan of product"},
            {"question": "What is backlog?", "options": ["List of tasks", "Code", "Revenue", "None"], "answer": "List of tasks"},
            {"question": "What is sprint?", "options": ["Short development cycle", "Run fast", "Bug", "None"], "answer": "Short development cycle"},
            {"question": "Who defines product vision?", "options": ["Product Manager", "Designer", "Tester", "None"], "answer": "Product Manager"},
            {"question": "What is user story?", "options": ["User requirement", "Code", "Design", "None"], "answer": "User requirement"},
            {"question": "What is KPI?", "options": ["Performance metric", "Code", "Bug", "None"], "answer": "Performance metric"},
            {"question": "What is churn?", "options": ["User leaving", "Joining", "Buying", "None"], "answer": "User leaving"},
            {"question": "What is retention?", "options": ["Keeping users", "Losing users", "Coding", "None"], "answer": "Keeping users"},
            {"question": "What is A/B testing?", "options": ["Compare versions", "Code test", "Bug fix", "None"], "answer": "Compare versions"},
            {"question": "What is UX?", "options": ["User Experience", "Code", "Database", "None"], "answer": "User Experience"},
            {"question": "What is UI?", "options": ["User Interface", "Backend", "API", "None"], "answer": "User Interface"},
            {"question": "What is feature?", "options": ["Functionality", "Bug", "Code", "None"], "answer": "Functionality"},
            {"question": "What is agile?", "options": ["Flexible development", "Rigid", "Slow", "None"], "answer": "Flexible development"},
            {"question": "What is scrum?", "options": ["Agile framework", "Language", "Tool", "None"], "answer": "Agile framework"},
            {"question": "What is release?", "options": ["Launch product", "Delete", "Code", "None"], "answer": "Launch product"},
            {"question": "What is feedback?", "options": ["User input", "Code", "Design", "None"], "answer": "User input"},
            {"question": "What is persona?", "options": ["User profile", "Code", "Bug", "None"], "answer": "User profile"}
        ],

        "medium": [
            {"question": "What does NPS measure?", "options": ["Customer loyalty", "Revenue", "Profit", "Users"], "answer": "Customer loyalty"},
            {"question": "What is product-market fit?", "options": ["Product meets demand", "Coding", "Testing", "None"], "answer": "Product meets demand"},
            {"question": "What is churn rate?", "options": ["Users leaving rate", "Joining rate", "Revenue", "None"], "answer": "Users leaving rate"},
            {"question": "What is retention rate?", "options": ["Users staying", "Leaving", "Revenue", "None"], "answer": "Users staying"},
            {"question": "What is funnel analysis?", "options": ["User journey steps", "Code", "Testing", "None"], "answer": "User journey steps"},
            {"question": "What is CAC?", "options": ["Customer acquisition cost", "Revenue", "Profit", "None"], "answer": "Customer acquisition cost"},
            {"question": "What is LTV?", "options": ["Customer lifetime value", "Revenue", "Users", "None"], "answer": "Customer lifetime value"},
            {"question": "What is north star metric?", "options": ["Key success metric", "Bug", "Code", "None"], "answer": "Key success metric"},
            {"question": "What is prioritization?", "options": ["Deciding importance", "Coding", "Testing", "None"], "answer": "Deciding importance"},
            {"question": "What is stakeholder management?", "options": ["Managing expectations", "Coding", "Testing", "None"], "answer": "Managing expectations"},
            {"question": "What is wireframe?", "options": ["Basic design layout", "Code", "API", "None"], "answer": "Basic design layout"},
            {"question": "What is prototype?", "options": ["Early model", "Final product", "Bug", "None"], "answer": "Early model"},
            {"question": "What is roadmap prioritization?", "options": ["Deciding features", "Coding", "Testing", "None"], "answer": "Deciding features"},
            {"question": "What is cohort analysis?", "options": ["Group user analysis", "Code", "Test", "None"], "answer": "Group user analysis"},
            {"question": "What is OKR?", "options": ["Objectives and Key Results", "Revenue", "Users", "None"], "answer": "Objectives and Key Results"},
            {"question": "What is conversion rate?", "options": ["Users completing action", "Leaving", "Revenue", "None"], "answer": "Users completing action"},
            {"question": "What is usability testing?", "options": ["Test user experience", "Code", "Deploy", "None"], "answer": "Test user experience"},
            {"question": "What is feature adoption?", "options": ["Usage of feature", "Code", "Test", "None"], "answer": "Usage of feature"},
            {"question": "What is competitive analysis?", "options": ["Study competitors", "Code", "Test", "None"], "answer": "Study competitors"},
            {"question": "What is product iteration?", "options": ["Improve product", "Delete", "Code", "None"], "answer": "Improve product"}
        ],

        "hard": [
            {"question": "What is RICE framework?", "options": ["Reach Impact Confidence Effort", "Revenue Index Cost Efficiency", "Risk Impact Cost Estimate", "None"], "answer": "Reach Impact Confidence Effort"},
            {"question": "What is MoSCoW prioritization?", "options": ["Must Should Could Won't", "Revenue Model", "Cost Plan", "None"], "answer": "Must Should Could Won't"},
            {"question": "What is JTBD?", "options": ["Jobs To Be Done", "Job Task Board", "Join Test Build", "None"], "answer": "Jobs To Be Done"},
            {"question": "What is product lifecycle?", "options": ["Stages of product", "Code", "Bug", "None"], "answer": "Stages of product"},
            {"question": "What is growth hacking?", "options": ["Rapid growth strategies", "Coding", "Testing", "None"], "answer": "Rapid growth strategies"},
            {"question": "What is AARRR model?", "options": ["Acquisition Activation Retention Revenue Referral", "Revenue model", "Cost model", "None"], "answer": "Acquisition Activation Retention Revenue Referral"},
            {"question": "What is hypothesis testing?", "options": ["Validate assumption", "Code", "Bug", "None"], "answer": "Validate assumption"},
            {"question": "What is product analytics?", "options": ["Analyze usage data", "Code", "Test", "None"], "answer": "Analyze usage data"},
            {"question": "What is experimentation?", "options": ["Testing ideas", "Coding", "Deploy", "None"], "answer": "Testing ideas"},
            {"question": "What is scalability?", "options": ["Handle growth", "Bug", "Code", "None"], "answer": "Handle growth"},
            {"question": "What is stakeholder alignment?", "options": ["Agree on goals", "Code", "Bug", "None"], "answer": "Agree on goals"},
            {"question": "What is product discovery?", "options": ["Find right problem", "Code", "Deploy", "None"], "answer": "Find right problem"},
            {"question": "What is product delivery?", "options": ["Build solution", "Idea only", "Bug", "None"], "answer": "Build solution"},
            {"question": "What is trade-off?", "options": ["Balance decisions", "Code", "Bug", "None"], "answer": "Balance decisions"},
            {"question": "What is risk management?", "options": ["Handle risks", "Code", "Deploy", "None"], "answer": "Handle risks"},
            {"question": "What is go-to-market strategy?", "options": ["Launch plan", "Code", "Bug", "None"], "answer": "Launch plan"},
            {"question": "What is pricing strategy?", "options": ["Set price", "Code", "Test", "None"], "answer": "Set price"},
            {"question": "What is customer segmentation?", "options": ["Divide users", "Code", "Bug", "None"], "answer": "Divide users"},
            {"question": "What is value proposition?", "options": ["Why product matters", "Code", "Bug", "None"], "answer": "Why product matters"},
            {"question": "What is product vision?", "options": ["Long-term goal", "Short task", "Bug", "None"], "answer": "Long-term goal"}
        ]
    },

    "Designer": {

        "easy": [
            {"question": "Which tool is used for UI design?", "options": ["Figma", "Python", "Excel", "Word"], "answer": "Figma"},
            {"question": "What does UI stand for?", "options": ["User Interface", "User Input", "Universal Interface", "None"], "answer": "User Interface"},
            {"question": "What does UX stand for?", "options": ["User Experience", "User Execution", "Universal Experience", "None"], "answer": "User Experience"},
            {"question": "Which tool is used for graphic design?", "options": ["Photoshop", "Excel", "Python", "MySQL"], "answer": "Photoshop"},
            {"question": "What is a wireframe?", "options": ["Basic layout", "Final design", "Code", "None"], "answer": "Basic layout"},
            {"question": "What is a prototype?", "options": ["Early model", "Final product", "Bug", "None"], "answer": "Early model"},
            {"question": "What is color palette?", "options": ["Set of colors", "Code", "Database", "None"], "answer": "Set of colors"},
            {"question": "What is typography?", "options": ["Text styling", "Images", "Code", "None"], "answer": "Text styling"},
            {"question": "What is alignment?", "options": ["Arrange elements", "Delete elements", "Code", "None"], "answer": "Arrange elements"},
            {"question": "What is contrast?", "options": ["Difference in elements", "Same color", "Code", "None"], "answer": "Difference in elements"},
            {"question": "What is whitespace?", "options": ["Empty space", "Text", "Color", "None"], "answer": "Empty space"},
            {"question": "What is grid system?", "options": ["Layout structure", "Code", "Database", "None"], "answer": "Layout structure"},
            {"question": "What is icon?", "options": ["Visual symbol", "Code", "Text", "None"], "answer": "Visual symbol"},
            {"question": "What is button?", "options": ["Clickable element", "Image", "Text", "None"], "answer": "Clickable element"},
            {"question": "What is layout?", "options": ["Arrangement of elements", "Code", "Bug", "None"], "answer": "Arrangement of elements"},
            {"question": "What is branding?", "options": ["Identity of product", "Code", "Bug", "None"], "answer": "Identity of product"},
            {"question": "What is logo?", "options": ["Brand symbol", "Code", "Bug", "None"], "answer": "Brand symbol"},
            {"question": "What is usability?", "options": ["Ease of use", "Code", "Bug", "None"], "answer": "Ease of use"},
            {"question": "What is feedback in UI?", "options": ["System response", "Code", "Bug", "None"], "answer": "System response"},
            {"question": "What is consistency?", "options": ["Uniform design", "Random", "Code", "None"], "answer": "Uniform design"}
        ],

        "medium": [
            {"question": "What is a user flow?", "options": ["Steps user takes", "Database flow", "Code flow", "None"], "answer": "Steps user takes"},
            {"question": "What is a journey map?", "options": ["User experience steps", "Code", "Database", "None"], "answer": "User experience steps"},
            {"question": "What is accessibility?", "options": ["Design for all users", "Code", "Bug", "None"], "answer": "Design for all users"},
            {"question": "What is responsive design?", "options": ["Adapts to screen", "Fixed layout", "Code", "None"], "answer": "Adapts to screen"},
            {"question": "What is interaction design?", "options": ["User interactions", "Code", "Bug", "None"], "answer": "User interactions"},
            {"question": "What is information architecture?", "options": ["Structure of content", "Code", "Bug", "None"], "answer": "Structure of content"},
            {"question": "What is design system?", "options": ["Reusable components", "Code", "Bug", "None"], "answer": "Reusable components"},
            {"question": "What is usability testing?", "options": ["Test ease of use", "Code", "Deploy", "None"], "answer": "Test ease of use"},
            {"question": "What is heuristic principle?", "options": ["Design guidelines", "Code", "Bug", "None"], "answer": "Design guidelines"},
            {"question": "What is affordance?", "options": ["Clue for usage", "Code", "Bug", "None"], "answer": "Clue for usage"},
            {"question": "What is visual hierarchy?", "options": ["Importance order", "Code", "Bug", "None"], "answer": "Importance order"},
            {"question": "What is grid layout?", "options": ["Structured layout", "Random", "Code", "None"], "answer": "Structured layout"},
            {"question": "What is microinteraction?", "options": ["Small animations", "Code", "Bug", "None"], "answer": "Small animations"},
            {"question": "What is onboarding?", "options": ["User introduction", "Code", "Bug", "None"], "answer": "User introduction"},
            {"question": "What is card design?", "options": ["Content container", "Code", "Bug", "None"], "answer": "Content container"},
            {"question": "What is dark mode?", "options": ["Dark theme UI", "Code", "Bug", "None"], "answer": "Dark theme UI"},
            {"question": "What is A/B testing in design?", "options": ["Compare designs", "Code", "Bug", "None"], "answer": "Compare designs"},
            {"question": "What is design iteration?", "options": ["Improve design", "Delete", "Code", "None"], "answer": "Improve design"},
            {"question": "What is persona?", "options": ["User profile", "Code", "Bug", "None"], "answer": "User profile"},
            {"question": "What is storyboard?", "options": ["Visual story", "Code", "Bug", "None"], "answer": "Visual story"}
        ],

        "hard": [
            {"question": "What is heuristic evaluation?", "options": ["Usability evaluation", "Coding method", "Marketing strategy", "None"], "answer": "Usability evaluation"},
            {"question": "What are Nielsen heuristics?", "options": ["Usability principles", "Code rules", "Marketing rules", "None"], "answer": "Usability principles"},
            {"question": "What is cognitive load?", "options": ["Mental effort", "Code", "Bug", "None"], "answer": "Mental effort"},
            {"question": "What is Hick's Law?", "options": ["Decision time increases with choices", "Color theory", "Layout rule", "None"], "answer": "Decision time increases with choices"},
            {"question": "What is Fitts's Law?", "options": ["Time to target depends on size/distance", "Color theory", "Layout rule", "None"], "answer": "Time to target depends on size/distance"},
            {"question": "What is Gestalt principle?", "options": ["Visual perception rules", "Code", "Bug", "None"], "answer": "Visual perception rules"},
            {"question": "What is progressive disclosure?", "options": ["Show info gradually", "Code", "Bug", "None"], "answer": "Show info gradually"},
            {"question": "What is design debt?", "options": ["Accumulated design issues", "Money", "Code", "None"], "answer": "Accumulated design issues"},
            {"question": "What is usability heuristic?", "options": ["Design guideline", "Code", "Bug", "None"], "answer": "Design guideline"},
            {"question": "What is atomic design?", "options": ["Component-based design", "Code", "Bug", "None"], "answer": "Component-based design"},
            {"question": "What is design token?", "options": ["Design variables", "Code", "Bug", "None"], "answer": "Design variables"},
            {"question": "What is skeleton screen?", "options": ["Loading placeholder", "Code", "Bug", "None"], "answer": "Loading placeholder"},
            {"question": "What is motion design?", "options": ["Animation in UI", "Code", "Bug", "None"], "answer": "Animation in UI"},
            {"question": "What is usability metric?", "options": ["Measure UX", "Code", "Bug", "None"], "answer": "Measure UX"},
            {"question": "What is design validation?", "options": ["Test design", "Code", "Bug", "None"], "answer": "Test design"},
            {"question": "What is service design?", "options": ["End-to-end experience", "Code", "Bug", "None"], "answer": "End-to-end experience"},
            {"question": "What is inclusive design?", "options": ["Design for diversity", "Code", "Bug", "None"], "answer": "Design for diversity"},
            {"question": "What is UX writing?", "options": ["Interface text", "Code", "Bug", "None"], "answer": "Interface text"},
            {"question": "What is eye tracking?", "options": ["Track user gaze", "Code", "Bug", "None"], "answer": "Track user gaze"},
            {"question": "What is design scalability?", "options": ["Scale design system", "Code", "Bug", "None"], "answer": "Scale design system"}
        ]
    }
}
import random
# ------------------ MOCK TEST ROUTE ------------------
@app.route('/mock_test', methods=['GET', 'POST'])
def mock_test():
    if 'user_id' not in session:
        return redirect(url_for('final_report'))

    user = User.query.get(session['user_id'])

    # ------------------ HANDLE LEVEL SELECTION ------------------
    if request.method == 'GET':
        selected_level = request.args.get('level')

        if selected_level:
            # 🔥 SAFE access (no crash if role missing)
            user_questions = qb.get(user.role, {})
            questions = user_questions.get(selected_level, [])

            # Shuffle + limit
            questions = random.sample(questions, min(len(questions), 20))

            # Save in session
            session['mock_questions'] = questions
        else:
            questions = []

        return render_template('mock_test.html', questions=questions, level=selected_level)

    # ------------------ HANDLE TEST SUBMISSION ------------------
    elif request.method == 'POST':
        submitted_questions = session.get('mock_questions', [])
        score = 0

        for i, q in enumerate(submitted_questions):
            selected = request.form.get(f"q{i}")

            # 🔥 SAFE answer check
            if selected == q.get("answer"):
                score += 1

        # Save in InterviewSession
        interview_session = InterviewSession(
            user_id=session['user_id'],
            score=score
        )
        db.session.add(interview_session)

        # Save in UserProgress
        progress = UserProgress(
            user_id=session['user_id'],
            mock_score=score
        )
        db.session.add(progress)

        db.session.commit()

        # Clear session
        session.pop('mock_questions', None)

        return render_template(
            'result.html',
            score=score,
            total=len(submitted_questions)
        )
    
@app.route('/live_interview')
def live_interview():
    if 'user_id' not in session:
        return redirect(url_for('profile'))
    return render_template('live_interview.html')

import os
from flask import request, session, jsonify

@app.route('/upload_video', methods=['POST'])
def upload_video():
    if 'user_id' not in session:
        return jsonify({"error": "User not logged in"}), 401

    video = request.files.get('video')
    question_index = request.form.get('question')

    if not video:
        return jsonify({"error": "No video received"}), 400

    # ✅ Create user-specific folder
    user_folder = os.path.join('static/uploads', f"user_{session['user_id']}")
    os.makedirs(user_folder, exist_ok=True)

    # ✅ Unique filename (avoid overwrite)
    filename = f"q{question_index}.webm"
    path = os.path.join(user_folder, filename)

    video.save(path)

    # -------------------------
    # 🔥 BASIC AI ANALYSIS (Dummy for now)
    # -------------------------
    import random

    analysis = {
        "confidence": random.randint(60, 90),
        "tone": random.choice(["Good", "Average", "Monotonous"]),
        "volume": random.choice(["Clear", "Low", "Too Loud"]),
        "eye_contact": random.choice(["Good", "Needs Improvement"]),
    }

    # ✅ Store analysis in session (temporary)
    if "analysis_results" not in session:
        session["analysis_results"] = []

    session["analysis_results"].append(analysis)

    session.modified = True  # important for session update

    return jsonify({
        "status": "success",
        "analysis": analysis
    })

# =========================
# TERMINATED PAGE
# =========================

@app.route("/terminated")
def terminated():

    return """
    <h1 style='color:red;text-align:center;'>
    Interview Terminated
    </h1>
    """

@app.route('/interview_result')
def interview_result():
    if 'user_id' not in session:
        return redirect(url_for('profile'))

    results = session.get("analysis_results", [])

    if not results:
        return render_template('interview_result.html', no_data=True)

    # ✅ Average Confidence
    avg_confidence = sum(r["confidence"] for r in results) // len(results)

    # ✅ Most common values
    from collections import Counter

    tone = Counter([r["tone"] for r in results]).most_common(1)[0][0]
    volume = Counter([r["volume"] for r in results]).most_common(1)[0][0]
    eye_contact = Counter([r["eye_contact"] for r in results]).most_common(1)[0][0]

    # ✅ Smart Suggestions (based on performance)
    suggestions = []

    if avg_confidence < 70:
        suggestions.append("Practice speaking confidently and reduce hesitation")

    if tone.lower() in ["monotonous", "average"]:
        suggestions.append("Try to vary your tone to sound more engaging")

    if volume.lower() in ["low"]:
        suggestions.append("Speak louder and clearer")

    if eye_contact.lower() != "good":
        suggestions.append("Maintain eye contact with the camera")

    if not suggestions:
        suggestions.append("Great job! Keep practicing to improve even more 🚀")

    # Final analysis dict
    analysis = {
        "confidence": avg_confidence,
        "tone": tone,
        "volume": volume,
        "eye_contact": eye_contact,
        "suggestions": suggestions
    }
    # 🔥 SAVE VIDEO INTERVIEW PROGRESS
    progress = UserProgress(
    user_id=session['user_id'],
    confidence=avg_confidence,
    tone=tone,
    volume=volume,
    eye_contact=eye_contact
    )

    db.session.add(progress)
    db.session.commit()

    # ✅ Prevent duplicate saves
    session.pop("analysis_results", None)

    return render_template(
        'interview_result.html',
        analysis=analysis,
        results=results
    )


@app.route('/chat/<int:session_id>')
def open_chat(session_id):
    if 'user_id' not in session:
        return redirect(url_for('profile'))

    interview_session = InterviewSession.query.get(session_id)

    if not interview_session:
        return redirect(url_for('chat'))

    # 🔥 Set current session
    session['session_id'] = session_id

    qas = json.loads(interview_session.question_answers or '[]')

    # Get last question OR generate new
    if qas:
        question = generate_question(session['user_id'])
    else:
        question = generate_question(session['user_id'])

    session['current_question'] = question

    sessions = InterviewSession.query.filter_by(user_id=session['user_id']).all()

    return render_template(
        'chat.html',
        question=question,
        qas=qas,
        sessions=sessions
    )

@app.route('/delete_chat/<int:session_id>', methods=['POST'])
def delete_chat(session_id):
    if 'user_id' not in session:
        return redirect(url_for('profile'))

    interview_session = InterviewSession.query.get(session_id)

    if interview_session and interview_session.user_id == session['user_id']:
        db.session.delete(interview_session)
        db.session.commit()

    # Reset session if deleted
    if session.get('session_id') == session_id:
        session.pop('session_id', None)

    return redirect(url_for('chat'))

@app.route('/set_difficulty', methods=['POST'])
def set_difficulty():
    difficulty = request.form.get('difficulty', 'easy')

    # ✅ Set difficulty
    session['difficulty'] = difficulty

    # 🔥 RESET FLOW (VERY IMPORTANT)
    session.pop('asked_questions', None)
    session.pop('current_question', None)
    session.pop('session_id', None)

    return redirect(url_for('chat'))


@app.route('/final_report')
def final_report():
    if 'session_id' not in session:
        return redirect(url_for('new_chat'))

    interview_session = InterviewSession.query.get(session['session_id'])

    if not interview_session:
        return redirect(url_for('new_chat'))

    qas = json.loads(interview_session.question_answers or '[]')

    total_score = 0
    weak_areas = []
    strengths = []

    for qa in qas:
        total_score += qa['score']

        # 🔥 Detect weak vs strong
        if qa['score'] < 6:
            weak_areas.append(qa['question'])
        else:
            strengths.append(qa['question'])

    avg_score = total_score / len(qas) if qas else 0

    return render_template(
        'report.html',
        avg_score=round(avg_score, 2),
        total_questions=len(qas),
        weak_areas=weak_areas,
        strengths=strengths
    )

@app.route('/new_chat')
def new_chat():
    # 🔥 Clear everything
    session.pop('session_id', None)
    session.pop('current_question', None)
    session.pop('asked_questions', None)

    return redirect(url_for('chat'))


# app.py
import os
from flask import Flask, render_template, request, flash
from werkzeug.utils import secure_filename
import docx
import PyPDF2
import re

app.config['UPLOAD_FOLDER'] = 'uploads'
app.secret_key = 'your_secret_key_here'
ALLOWED_EXTENSIONS = {'pdf', 'docx'}

# ---------------- Helper Functions ----------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text(file_path):
    """Extract text from DOCX or PDF file."""
    if file_path.endswith('.pdf'):
        text = ''
        with open(file_path, 'rb') as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + '\n'
        return text
    elif file_path.endswith('.docx'):
        doc = docx.Document(file_path)
        return '\n'.join([para.text for para in doc.paragraphs])
    return ''

def analyze_resume(text):
    """Analyze resume and return professional, detailed feedback."""
    feedback = {}

    # ---------------- Summary ----------------
    if re.search(r'summary|profile|objective', text, re.I):
        feedback['Summary'] = "✔ Summary section detected. Ensure it briefly highlights your role, experience, and career goals."
    else:
        feedback['Summary'] = "⚠ Missing summary section. Add 2-3 sentences about yourself, key skills, and career goals."

    # ---------------- Skills ----------------
    if re.search(r'skill|technologies|tools', text, re.I):
        feedback['Skills'] = (
            "✔ Skills section detected. Group skills as Technical, Tools, and Soft Skills. Prioritize key skills "
            "relevant to the target job."
        )
    else:
        feedback['Skills'] = "⚠ Skills section missing. List your relevant technical, software, and soft skills."

    # ---------------- Experience ----------------
    if re.search(r'experience|project|worked', text, re.I):
        feedback['Experience'] = (
            "✔ Experience section detected. Focus on measurable achievements, responsibilities, and impact "
            "for each role."
        )
    else:
        feedback['Experience'] = "⚠ Experience section missing. Include previous roles, projects, and outcomes."

    # ---------------- Education ----------------
    if re.search(r'education|degree|university|college|school', text, re.I):
        feedback['Education'] = "✔ Education section present. Include degree, institution, and graduation year."
    else:
        feedback['Education'] = "⚠ Education section missing. Add your academic details and relevant certifications."

    # ---------------- Formatting ----------------
    if re.search(r'\n\s*\n', text):
        feedback['Formatting'] = "✔ Formatting looks clean. Use clear headings, bullet points, and consistent style."
    else:
        feedback['Formatting'] = "⚠ Consider improving formatting: use headings, bullet points, spacing, and uniform font."

    # ---------------- Overall ----------------
    feedback['Overall'] = (
        "This resume is a solid start. Enhancing missing sections, emphasizing measurable achievements, "
        "and ensuring clarity and readability will make it stronger and more professional."
    )

    return feedback

# ---------------- Flask Route ----------------
@app.route('/resume_analyzer', methods=['GET', 'POST'])
def resume_analyzer():
    analysis = None

    if request.method == 'POST':
        if 'resume' not in request.files:
            flash('⚠ No file uploaded')
            return render_template('resume_analyzer.html', analysis=None)

        file = request.files['resume']
        if file.filename == '':
            flash('⚠ No file selected')
            return render_template('resume_analyzer.html', analysis=None)

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            text = extract_text(filepath)
            if text.strip() == '':
                flash('⚠ Could not extract text from resume. Make sure the file is readable.')
                analysis = None
            else:
                analysis = analyze_resume(text)
                analysis['File'] = filename

    return render_template('resume_analyzer.html', analysis=analysis)

from flask import request, jsonify, session, render_template
from groq import Groq
import os
from dotenv import load_dotenv

load_dotenv()

# ✅ Create client ONCE
client = Groq(api_key=os.getenv("GROQ_API_KEY"))


@app.route('/ask_query', methods=['POST'])
def ask_query():
    data = request.get_json()

    user_message = data.get("message", "")
    chat_id = str(data.get("chat_id", "default"))

    if not user_message:
        return jsonify({"response": "Please ask something!"})

    # 🧠 Initialize chats
    if "all_chats" not in session:
        session["all_chats"] = {}

    # 🧠 Create new chat
    if chat_id not in session["all_chats"]:
        session["all_chats"][chat_id] = [
            {
                "role": "system",
                "content": "You are an expert interview assistant. Help with interview questions, resume tips, HR, and technical concepts."
            }
        ]

    # ➕ Add user message
    session["all_chats"][chat_id].append({
        "role": "user",
        "content": user_message
    })

    try:
        # 🤖 Send full conversation
        response = query_bot_response(session["all_chats"][chat_id])

        # ➕ Add bot reply
        session["all_chats"][chat_id].append({
            "role": "assistant",
            "content": response
        })

        # 🔥 Limit memory
        session["all_chats"][chat_id] = session["all_chats"][chat_id][-10:]

        session.modified = True  # ✅ VERY IMPORTANT

        return jsonify({"response": response})

    except Exception as e:
        print("ERROR:", e)
        return jsonify({"response": "AI error occurred."})


# 🤖 AI Function
def query_bot_response(messages):
    try:
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=messages,
            temperature=0.7
        )

        return response.choices[0].message.content

    except Exception as e:
        print("GROQ ERROR:", e)
        return "AI error occurred."

@app.route('/clear_chat', methods=['POST'])
def clear_chat():
    session.pop('chat_history', None)  # remove chat
    return {'status': 'success'}

# 📄 Page Route
@app.route('/query_bot')
def query_bot():
    return render_template('query_bot.html')


@app.route('/docs')
def docs():
    return render_template('docs.html')


@app.route('/support', methods=['GET', 'POST'])
def support():
    if request.method == 'POST':
        message = request.form.get('message')
        # save or email it
        return "Support request sent!"
    return render_template('support.html')


@app.route('/report_bug', methods=['GET', 'POST'])
def report_bug():
    if request.method == 'POST':
        title = request.form.get('title')
        bug = request.form.get('bug')
        steps = request.form.get('steps')
        severity = request.form.get('severity')

        # 🔥 Save to DB (optional)
        # print(title, bug, steps, severity)

        return render_template('report_bug.html', success=True)

    return render_template('report_bug.html', success=False)


@app.route('/search')
def search():
    query = request.args.get('q')

    # Example logic
    if "test" in query.lower():
        return redirect(url_for('mock_test'))
    elif "chat" in query.lower():
        return redirect(url_for('chat'))
    else:
        return f"No results found for '{query}'"

@app.route('/user_profile')
def user_profile():
    user_id = session.get('user_id')

    if not user_id:
        return redirect(url_for('profile'))  # ya login page

    user = User.query.get(user_id)

    return render_template('user_profile.html', user=user)

@app.route('/settings')
def settings():
    return render_template('settings.html')

@app.route('/billing')
def billing():
    return render_template('billing.html')


# ------------------ RUN APP ------------------
if __name__ == "__main__":
    app.run(debug=True)