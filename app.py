from flask import Flask, render_template, request, redirect, session, send_file
import sqlite3, os, io
import pandas as pd
from datetime import datetime
from reportlab.pdfgen import canvas
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "ai_scheme_secret_key"

os.makedirs("database", exist_ok=True)
df = pd.read_csv("database/schemes.csv")

last_apply_now = []
last_closed = []
last_future = []
last_name = ""

def get_db():
    return sqlite3.connect("database/users.db", timeout=30)

def create_tables():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        phone TEXT NOT NULL,
        password TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS history(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        search TEXT,
        schemes TEXT,
        date TEXT
    )
    """)

    conn.commit()
    conn.close()

create_tables()

@app.route("/")
def welcome():
    return render_template("welcome.html")

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        phone = request.form["phone"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if len(password) < 8:
            return render_template("signup.html", error="Password must be at least 8 characters")

        if password != confirm_password:
            return render_template("signup.html", error="Passwords do not match")

        hashed = generate_password_hash(password)

        conn = get_db()
        cur = conn.cursor()

        try:
            cur.execute(
                "INSERT INTO users(name,email,phone,password) VALUES(?,?,?,?)",
                (name, email, phone, hashed)
            )
            conn.commit()
            return redirect("/login")
        except sqlite3.IntegrityError:
            return render_template("signup.html", error="Email already registered")
        finally:
            conn.close()

    return render_template("signup.html", error="")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE email=?", (email,))
        user = cur.fetchone()
        conn.close()

        if user and check_password_hash(user[4], password):
            session["user_id"] = user[0]
            session["user_name"] = user[1]
            return redirect("/home")

        return render_template("login.html", error="Incorrect email or password")

    return render_template("login.html", error="")

@app.route("/home")
def home():
    if "user_id" not in session:
        return redirect("/login")

    return render_template("home.html", name=session["user_name"], total_schemes=len(df))

@app.route("/dashboard")
def dashboard():
    return redirect("/home")

@app.route("/total_schemes")
def total_schemes():
    if "user_id" not in session:
        return redirect("/login")

    schemes = df.to_dict(orient="records")
    return render_template("total_schemes.html", schemes=schemes)

@app.route("/recommendation")
def recommendation():
    if "user_id" not in session:
        return redirect("/login")

    return render_template("recommendation.html")

@app.route("/recommend", methods=["POST"])
def recommend():
    global last_apply_now, last_closed, last_future, last_name

    if "user_id" not in session:
        return redirect("/login")

    name = request.form["full_name"]
    age = int(request.form["age"])
    gender = request.form["gender"]
    education = request.form["education"]
    category = request.form["category"]
    occupation = request.form["occupation"]
    income = int(request.form["income"])
    marital_status = request.form["marital_status"]
    children = int(request.form["children"])
    disability = request.form["disability"]
    search = request.form["search"].lower()

    apply_now = []
    closed = []
    future = []
    today = datetime.today()

    for _, row in df.iterrows():
        eligible = True

        if search and search not in row["Scheme"].lower():
            eligible = False
        if row["Occupation"] != "Any" and row["Occupation"] != occupation:
            eligible = False
        if row["Gender"] != "Any" and row["Gender"] != gender:
            eligible = False
        if income > int(row["IncomeLimit"]):
            eligible = False
        if age < int(row["MinAge"]) or age > int(row["MaxAge"]):
            eligible = False
        if row["Disability"] != "Any" and row["Disability"] != disability:
            eligible = False
        if row["MaritalStatus"] != "Any" and row["MaritalStatus"] != marital_status:
            eligible = False

        if eligible:
            reasons = [
                "Age matched with scheme eligibility",
                "Gender matched",
                "Occupation matched",
                "Annual income is within eligible limit"
            ]

            if row["Disability"] == "Any" or row["Disability"] == disability:
                reasons.append("Disability status matched")

            if row["MaritalStatus"] == "Any" or row["MaritalStatus"] == marital_status:
                reasons.append("Marital status matched")

            scheme = {
                "scheme": row["Scheme"],
                "score": 100,
                "documents": row["RequiredDocuments"],
                "last_date": row["LastDate"],
                "apply_link": row["ApplyLink"],
                "official_source": row["OfficialSource"],
                "last_date_status": row["LastDateStatus"],
                "reasons": reasons
            }

            last_date = datetime.strptime(str(row["LastDate"]), "%d-%m-%Y")

            if today <= last_date:
                apply_now.append(scheme)
            else:
                closed.append(scheme)

    if education != "No Education":
        future.append({
            "scheme": "Student Scholarship Scheme",
            "reason": "Eligible for education scholarship schemes."
        })

    if category != "OC":
        future.append({
            "scheme": "Category Welfare Scheme",
            "reason": "Eligible based on category."
        })

    if children > 0 and marital_status == "Married":
        future.append({
            "scheme": "Family Welfare Scheme",
            "reason": "Eligible based on family details."
        })

    scheme_names = ", ".join([s["scheme"] for s in apply_now])

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO history(user_id,search,schemes,date) VALUES(?,?,?,?)",
        (
            session["user_id"],
            search if search else "No search",
            scheme_names if scheme_names else "No schemes found",
            datetime.now().strftime("%d-%m-%Y %H:%M")
        )
    )
    conn.commit()
    conn.close()

    last_apply_now = apply_now
    last_closed = closed
    last_future = future
    last_name = name

    return render_template("result.html", name=name, apply_now=apply_now, closed=closed, future=future)

@app.route("/profile")
def profile():
    if "user_id" not in session:
        return redirect("/login")

    return render_template("profile.html")

@app.route("/user_dashboard")
def user_dashboard():
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        "SELECT name,email,phone FROM users WHERE id=?",
        (session["user_id"],)
    )
    user = cur.fetchone()

    cur.execute(
        "SELECT search,schemes,date FROM history WHERE user_id=? ORDER BY id DESC",
        (session["user_id"],)
    )
    history = cur.fetchall()

    conn.close()

    return render_template(
        "user_dashboard.html",
        user=user,
        history=history
    )

@app.route("/admin")
def admin_dashboard():
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM users")
    total_users = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM history")
    total_searches = cur.fetchone()[0]

    cur.execute("SELECT name,email,phone FROM users")
    users = cur.fetchall()

    cur.execute("SELECT search,schemes,date FROM history ORDER BY id DESC")
    history = cur.fetchall()

    conn.close()

    return render_template(
        "admin.html",
        total_users=total_users,
        total_searches=total_searches,
        users=users,
        history=history
    )

@app.route("/scheme/<path:scheme_name>")
def scheme_details(scheme_name):
    if "user_id" not in session:
        return redirect("/login")

    row = df[df["Scheme"] == scheme_name]

    if row.empty:
        return "Scheme Not Found"

    return render_template("scheme_details.html", scheme=row.iloc[0])

@app.route("/download_pdf")
def download_pdf():
    if "user_id" not in session:
        return redirect("/login")

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(80, 800, "Government Scheme Recommendation Report")

    pdf.setFont("Helvetica", 12)
    pdf.drawString(50, 760, f"Name: {last_name}")

    y = 720
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(50, y, "Apply Now Schemes")
    y -= 25

    pdf.setFont("Helvetica", 11)
    for s in last_apply_now:
        pdf.drawString(60, y, f"{s['scheme']} - Source: {s['official_source']}")
        y -= 20

    y -= 20
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(50, y, "Future Eligible Schemes")
    y -= 25

    pdf.setFont("Helvetica", 11)
    for s in last_future:
        pdf.drawString(60, y, f"{s['scheme']} - {s['reason']}")
        y -= 20

    pdf.save()
    buffer.seek(0)

    return send_file(buffer, as_attachment=True, download_name="Scheme_Report.pdf", mimetype="application/pdf")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

if __name__ == "__main__":
    app.run(debug=True)