import os
import random
from dotenv import load_dotenv
from groq import Groq
import re
from flask import session
# Make sure you have your API key in .env as OPENAI_API_KEY
load_dotenv()
# Create client
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# Example role-based questions
questions_db = {

    "Data Scientist": {
        "easy": [
            "What is data science?",
            "What is a dataset?",
            "Explain mean and median.",
            "What is supervised learning?",
            "What is overfitting?",
            "What is a feature?",
            "What is data cleaning?",
            "Explain classification.",
            "Explain regression.",
            "What is a model?"
        ],
        "medium": [
            "Explain bias-variance tradeoff.",
            "What is cross-validation?",
            "Explain precision vs recall.",
            "What is feature engineering?",
            "Explain decision trees.",
            "What is clustering?",
            "Explain KNN algorithm.",
            "What is normalization?",
            "Explain confusion matrix.",
            "What is hypothesis testing?"
        ],
        "hard": [
            "Explain PCA mathematically.",
            "What is regularization (L1 vs L2)?",
            "Explain ROC-AUC curve.",
            "How does gradient descent work?",
            "Explain hyperparameter tuning.",
            "What is ensemble learning?",
            "Explain random forest.",
            "What is deep learning?",
            "Explain neural networks.",
            "What is time series analysis?"
        ]
    },

    "Software Engineer": {
        "easy": [
            "What is a variable?",
            "What is a function?",
            "What is a loop?",
            "Explain OOP.",
            "Difference between list and tuple?",
            "What is an array?",
            "What is debugging?",
            "What is a class?",
            "Explain if-else.",
            "What is syntax?"
        ],
        "medium": [
            "Explain time complexity.",
            "What is a REST API?",
            "Explain recursion.",
            "Difference between SQL and NoSQL?",
            "What is Git?",
            "Explain MVC architecture.",
            "What is API?",
            "Explain exception handling.",
            "What is JSON?",
            "Explain database relationships."
        ],
        "hard": [
            "Explain multithreading.",
            "What is system design?",
            "Explain caching strategies.",
            "How does a load balancer work?",
            "Explain database indexing.",
            "What is microservices architecture?",
            "Explain concurrency.",
            "What is deadlock?",
            "Explain distributed systems.",
            "What is containerization?"
        ]
    },

    "Product Manager": {
        "easy": [
            "What does a product manager do?",
            "What is a product?",
            "Explain MVP.",
            "What is user feedback?",
            "What is a roadmap?",
            "What is a feature?",
            "What is UX?",
            "What is backlog?",
            "What is sprint?",
            "What is agile?"
        ],
        "medium": [
            "How do you prioritize features?",
            "Explain product lifecycle.",
            "What is A/B testing?",
            "How do you measure success?",
            "Explain agile methodology.",
            "What is user persona?",
            "What is KPI?",
            "How do you launch a product?",
            "Explain market research.",
            "What is stakeholder management?"
        ],
        "hard": [
            "How do you handle stakeholder conflict?",
            "Define product vision strategy.",
            "What metrics matter most?",
            "How do you scale a product?",
            "Describe a failed product and why.",
            "What is growth hacking?",
            "Explain product-market fit.",
            "How do you price a product?",
            "Explain churn rate.",
            "How do you manage cross-functional teams?"
        ]
    },

    "Designer": {
        "easy": [
            "What is UI vs UX?",
            "What is color theory?",
            "What is typography?",
            "What is wireframing?",
            "What is layout?",
            "What is alignment?",
            "What is contrast?",
            "What is spacing?",
            "What is design?",
            "What is a prototype?"
        ],
        "medium": [
            "Explain design thinking.",
            "What is usability testing?",
            "What is responsive design?",
            "What is a design system?",
            "Explain prototyping.",
            "What is user journey?",
            "What is accessibility?",
            "What is heuristic evaluation?",
            "What is Figma?",
            "Explain UX research."
        ],
        "hard": [
            "How do you improve accessibility?",
            "Explain visual hierarchy deeply.",
            "How do you handle complex UX problems?",
            "Design for scalability?",
            "Explain user psychology in design.",
            "What is interaction design?",
            "Explain cognitive load.",
            "How do you optimize UX?",
            "What is design ethics?",
            "Explain advanced prototyping."
        ]
    }
}

def generate_question(user_id, difficulty="easy", asked_questions=None):
    from models import User
    import random

    if asked_questions is None:
        asked_questions = []

    user = User.query.get(user_id)

    if not user:
        return "Tell me about yourself."

    role_data = questions_db.get(user.role, {})
    role_questions = role_data.get(difficulty, [])

    # 🔥 Remove already asked
    remaining = [q for q in role_questions if q not in asked_questions]

    # 🔥 END CONDITION (CORRECT)
    if len(asked_questions) >= 10:
        return None   # ✅ VERY IMPORTANT

    if not remaining:
        return None

    return random.choice(remaining)


def evaluate_answer(answer, question):
    try:
        prompt = f"""
You are a strict technical interviewer.

Evaluate the candidate's answer.

Question: {question}
Answer: {answer}

Return ONLY in this format:
Score: X/10
Feedback: <your feedback>
"""

        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": "You are a strict interviewer."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )

        result = response.choices[0].message.content.strip()

        # ----------------------------
        # Extract score using regex 🔥
        # ----------------------------
        match = re.search(r"Score:\s*(\d+)/10", result)
        if match:
            score = int(match.group(1))
        else:
            score = 5  # fallback

        return score, result

    except Exception as e:
        print("GROQ ERROR:", e)
        return 0, "AI evaluation failed."


from flask import session

def query_bot_response(user_message):
    try:
        # 🧠 Initialize chat history
        if "chat_history" not in session:
            session["chat_history"] = [
                {
                    "role": "system",
                    "content": "You are an expert interview assistant. Help with interview questions, resume tips, HR, and technical concepts."
                }
            ]

        # ➕ Add user message
        session["chat_history"].append({
            "role": "user",
            "content": user_message
        })

        # 🚀 Call Groq API
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=session["chat_history"],
            temperature=0.7
        )

        bot_reply = response.choices[0].message.content

        # ➕ Add bot response to memory
        session["chat_history"].append({
            "role": "assistant",
            "content": bot_reply
        })

        return bot_reply

    except Exception as e:
        print("GROQ ERROR:", e)
        return "AI error occurred."
    

def generate_feedback(answer, question_id):
    """Return only feedback text"""
    _, feedback = evaluate_answer(answer, question_id)
    return feedback