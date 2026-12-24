from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3, os, json, secrets, string
from datetime import datetime
from admin import create_admin

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-for-production")
DB = os.path.join(os.path.dirname(__file__), "utkarshnova.db")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
      password TEXT NOT NULL, referral_code TEXT UNIQUE, coins INTEGER DEFAULT 0,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS tests(
      id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, exam TEXT NOT NULL,
      description TEXT, questions_json TEXT NOT NULL, duration INTEGER DEFAULT 20,
      price INTEGER DEFAULT 0, validity TEXT DEFAULT 'Lifetime', category TEXT DEFAULT 'Mock Test'
    );
    CREATE TABLE IF NOT EXISTS enrollments(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, test_id INTEGER,
      enrolled_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(user_id,test_id)
    );
    CREATE TABLE IF NOT EXISTS attempts(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, test_id INTEGER,
      answers_json TEXT, score REAL, total REAL, accuracy REAL, correct INTEGER,
      attempted INTEGER, submitted_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    count = con.execute("SELECT COUNT(*) FROM tests").fetchone()[0]
    if count == 0:
        sample_tests = [
          ("NIMCET 2027 Mock Test 01","NIMCET","Mathematics, reasoning, computer awareness and English practice.",[
            ("If 2x + 5 = 17, find x.",["4","5","6","7"],2),
            ("Which data structure follows FIFO?",["Stack","Queue","Tree","Graph"],1),
            ("The binary equivalent of decimal 10 is:",["1001","1010","1100","1110"],1),
            ("Choose the synonym of 'Abundant'.",["Scarce","Plentiful","Tiny","Weak"],1),
            ("The sum of first 10 natural numbers is:",["45","50","55","60"],2),
            ("Which is an operating system?",["Oracle","Linux","Python","HTML"],1),
            ("If A:B = 2:3 and B = 15, A is:",["5","10","12","15"],1),
            ("What is the time complexity of binary search?",["O(n)","O(log n)","O(n²)","O(1)"],1),
            ("A number divisible by 3 has digit sum divisible by:",["2","3","5","9 only"],1),
            ("Which memory is volatile?",["ROM","SSD","RAM","DVD"],2)
          ],20,99,"Till 1 Jan 2028","Mock Test"),
          ("CUET PG Computer Science 2027","CUET PG CS","Core computer science practice set.",[
            ("Which layer is responsible for routing?",["Application","Transport","Network","Data Link"],2),
            ("Which normal form removes partial dependency?",["1NF","2NF","3NF","BCNF"],1),
            ("In OOP, bundling data and methods is:",["Inheritance","Encapsulation","Polymorphism","Abstraction"],1),
            ("Which SQL command removes a table?",["DELETE","DROP","UPDATE","SELECT"],1),
            ("A process is:",["Program in execution","A compiler","A file","A variable"],0),
            ("Which one is not a programming language?",["Java","Python","HTML","C++"],2),
            ("The full form of DNS is:",["Domain Name System","Data Number Service","Digital Network Server","Domain Node Setup"],0),
            ("Which algorithm uses divide and conquer?",["Bubble sort","Merge sort","Linear search","Selection sort"],1),
            ("In a stack, insertion is called:",["Enqueue","Push","Pop","Front"],1),
            ("Which key uniquely identifies a row?",["Foreign key","Primary key","Candidate only","Index"],1)
          ],25,149,"Till 1 Jan 2028","Mock Test"),
          ("SSC CGL Mixed Practice 01","SSC CGL","Quantitative aptitude, reasoning, English and general awareness.",[
            ("25% of 240 is:",["40","50","60","70"],2),
            ("Find the next number: 2, 6, 12, 20, 30, ?",["36","40","42","44"],2),
            ("Choose the correctly spelt word.",["Accomodate","Acommodate","Accommodate","Acomodate"],2),
            ("The Constitution of India was adopted on:",["15 Aug 1947","26 Nov 1949","26 Jan 1950","2 Oct 1949"],1),
            ("A train travels 120 km in 2 hours. Speed is:",["40 km/h","50 km/h","60 km/h","70 km/h"],2),
            ("If CAT is coded DBU, DOG is coded:",["EPH","EOG","FPH","DPH"],0),
            ("Synonym of 'Candid' is:",["Frank","Hidden","Angry","Doubtful"],0),
            ("The largest planet in our solar system is:",["Earth","Saturn","Jupiter","Neptune"],2),
            ("Simple interest on ₹1000 at 5% for 2 years:",["₹50","₹100","₹150","₹200"],1),
            ("Which is the odd one out?",["Square","Triangle","Circle","Cube"],3)
          ],20,99,"Lifetime","Mock Test")
        ]
        for title,exam,desc,qs,dur,price,valid,cat in sample_tests:
            con.execute("INSERT INTO tests(title,exam,description,questions_json,duration,price,validity,category) VALUES(?,?,?,?,?,?,?,?)",
                        (title,exam,desc,json.dumps(qs),dur,price,valid,cat))
    # Add new columns to existing databases without losing data
    for table, column, ddl in (("users","is_admin","INTEGER DEFAULT 0"), ("users","blocked","INTEGER DEFAULT 0"),
                               ("tests","published","INTEGER DEFAULT 1"), ("attempts","questions_json","TEXT")):
        if column not in [r["name"] for r in con.execute(f"PRAGMA table_info({table})")]:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    # Administrator account (ADMIN_PASSWORD env var overrides the built-in password hash)
    email = "utkarshranaji2006@gmail.com"
    env = os.environ.get("ADMIN_PASSWORD")
    pw = generate_password_hash(env) if env else "pbkdf2:sha256:1000000$hTxwLnbjxR7E9pZH$109b331ca9d95ee0dee0c36e03fabbf63a745e3c0d01ea0baf738b9d8477ce3a"
    find = "SELECT id, is_admin FROM users WHERE lower(email)=?"
    admin = con.execute(find, (email,)).fetchone()
    old = con.execute("SELECT id FROM users WHERE referral_code='ADMIN001' AND lower(email)<>?", (email,)).fetchone()
    if not admin and old:
        con.execute("UPDATE users SET email=?, password=? WHERE id=?", (email, pw, old["id"]))
    elif not admin:
        con.execute("INSERT INTO users(name,email,password,referral_code) VALUES(?,?,?,?)",
                    ("Administrator", email, pw, "ADMIN001"))
    elif not admin["is_admin"]:
        con.execute("UPDATE users SET password=? WHERE id=?", (pw, admin["id"]))
    con.execute("UPDATE users SET is_admin=1 WHERE lower(email)=?", (email,))
    if old and admin:
        con.execute("UPDATE users SET is_admin=0, blocked=1 WHERE id=?", (old["id"],))
    con.commit()
    con.close()

def current_user():
    if "user_id" not in session: return None
    con=db()
    user=con.execute("SELECT * FROM users WHERE id=?",(session["user_id"],)).fetchone()
    con.close()
    if not user or user["blocked"]:
        session.clear()
        return None
    return user

def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args,**kwargs):
        if not current_user():
            flash("Please login to continue.","warning")
            return redirect(url_for("login"))
        return fn(*args,**kwargs)
    return wrapper

@app.context_processor
def inject_user():
    return {"current_user": current_user()}

@app.route("/")
def home():
    return redirect(url_for("dashboard") if current_user() else url_for("login"))

@app.route("/signup", methods=["GET","POST"])
def signup():
    if request.method=="POST":
        name=request.form.get("name","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        referral=request.form.get("referral","").strip().upper()
        if not name or not email or len(password)<6:
            flash("Enter your name, a valid email and a password of at least 6 characters.","danger")
            return render_template("auth.html",mode="signup")
        code="".join(secrets.choice(string.ascii_uppercase+string.digits) for _ in range(7))
        con=db()
        try:
            con.execute("INSERT INTO users(name,email,password,referral_code) VALUES(?,?,?,?)",
                        (name,email,generate_password_hash(password),code))
            con.commit()
            user=con.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
            if referral:
                ref_user=con.execute("SELECT id FROM users WHERE referral_code=?",(referral,)).fetchone()
                if ref_user:
                    con.execute("UPDATE users SET coins=coins+10 WHERE id=?",(ref_user["id"],))
                    con.commit()
            session["user_id"]=user["id"]
            flash("Welcome to Utkarsh Nova! Your account is ready.","success")
            return redirect(url_for("dashboard"))
        except sqlite3.IntegrityError:
            flash("This email is already registered. Please login.","warning")
        finally: con.close()
    return render_template("auth.html",mode="signup")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        con=db(); user=con.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone(); con.close()
        if user and user["blocked"] and check_password_hash(user["password"],password):
            flash("Your account is blocked. Please contact support.","danger")
        elif user and check_password_hash(user["password"],password):
            session["user_id"]=user["id"]
            flash("Login successful. Welcome back!","success")
            return redirect(url_for("dashboard"))
        else:
            flash("Incorrect email or password.","danger")
    return render_template("auth.html",mode="login")

@app.route("/logout")
def logout():
    session.clear(); flash("You have been logged out.","info"); return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    user=current_user(); con=db()
    enrolled=con.execute("""SELECT tests.*, enrollments.enrolled_at FROM enrollments
                           JOIN tests ON tests.id=enrollments.test_id WHERE enrollments.user_id=? AND tests.published=1""",(user["id"],)).fetchall()
    history=con.execute("""SELECT attempts.*,tests.title FROM attempts JOIN tests ON tests.id=attempts.test_id
                           WHERE attempts.user_id=? ORDER BY attempts.id DESC LIMIT 6""",(user["id"],)).fetchall()
    stats=con.execute("SELECT COUNT(*) n, COALESCE(AVG(score),0) avg, COALESCE(MAX(score),0) best FROM attempts WHERE user_id=?",(user["id"],)).fetchone()
    con.close()
    return render_template("dashboard.html",enrolled=enrolled,history=history,stats=stats)

@app.route("/tests")
@login_required
def all_tests():
    q=request.args.get("q","").strip()
    con=db()
    if q:
        tests=con.execute("SELECT * FROM tests WHERE published=1 AND (title LIKE ? OR exam LIKE ?)",(f"%{q}%",f"%{q}%")).fetchall()
    else: tests=con.execute("SELECT * FROM tests WHERE published=1 ORDER BY id DESC").fetchall()
    enrolled=[r["test_id"] for r in con.execute("SELECT test_id FROM enrollments WHERE user_id=?",(session["user_id"],)).fetchall()]
    con.close()
    return render_template("tests.html",tests=tests,enrolled=enrolled,q=q)

@app.route("/test/<int:test_id>")
@login_required
def test_detail(test_id):
    con=db(); test=con.execute("SELECT * FROM tests WHERE id=?",(test_id,)).fetchone()
    enrolled=con.execute("SELECT id FROM enrollments WHERE user_id=? AND test_id=?",(session["user_id"],test_id)).fetchone()
    con.close()
    if not test or not test["published"]: flash("Test not found.","danger"); return redirect(url_for("all_tests"))
    return render_template("test_detail.html",test=test,enrolled=bool(enrolled),questions=json.loads(test["questions_json"]))

@app.route("/enroll/<int:test_id>",methods=["POST"])
@login_required
def enroll(test_id):
    con=db(); test=con.execute("SELECT * FROM tests WHERE id=?",(test_id,)).fetchone()
    if not test or not test["published"]: con.close(); flash("Test not found.","danger"); return redirect(url_for("all_tests"))
    con.execute("INSERT OR IGNORE INTO enrollments(user_id,test_id) VALUES(?,?)",(session["user_id"],test_id))
    con.commit(); con.close()
    flash("Test added to My Tests. You can start practising now.","success")
    return redirect(url_for("my_tests"))

@app.route("/my-tests")
@login_required
def my_tests():
    con=db()
    tests=con.execute("""SELECT tests.*, enrollments.enrolled_at FROM enrollments JOIN tests ON tests.id=enrollments.test_id
                         WHERE enrollments.user_id=? AND tests.published=1 ORDER BY enrollments.id DESC""",(session["user_id"],)).fetchall()
    con.close(); return render_template("my_tests.html",tests=tests)

@app.route("/attempt/<int:test_id>",methods=["GET","POST"])
@login_required
def attempt(test_id):
    con=db()
    test=con.execute("SELECT * FROM tests WHERE id=?",(test_id,)).fetchone()
    enrolled=con.execute("SELECT id FROM enrollments WHERE user_id=? AND test_id=?",(session["user_id"],test_id)).fetchone()
    con.close()
    if not test or not test["published"]: flash("This test is not available.","danger"); return redirect(url_for("my_tests"))
    if not enrolled: flash("Enroll in this test before starting.","warning"); return redirect(url_for("test_detail",test_id=test_id))
    questions=json.loads(test["questions_json"])
    if request.method=="POST":
        answers={}
        for i in range(len(questions)):
            answers[str(i)]=request.form.get(f"q{i}","")
        correct=sum(1 for i,q in enumerate(questions) if answers.get(str(i))!="" and int(answers[str(i)])==q[2])
        attempted=sum(1 for a in answers.values() if a!="")
        # Standard demo marking: +1 correct, -0.25 incorrect
        wrong=attempted-correct
        score=max(0,correct-0.25*wrong)
        total=len(questions)
        accuracy=(correct/attempted*100) if attempted else 0
        con=db()
        con.execute("INSERT INTO attempts(user_id,test_id,answers_json,score,total,accuracy,correct,attempted,questions_json) VALUES(?,?,?,?,?,?,?,?,?)",
                    (session["user_id"],test_id,json.dumps(answers),score,total,accuracy,correct,attempted,test["questions_json"]))
        con.commit(); attempt_id=con.execute("SELECT last_insert_rowid()").fetchone()[0]; con.close()
        return redirect(url_for("result",attempt_id=attempt_id))
    return render_template("attempt.html",test=test,questions=questions)

@app.route("/result/<int:attempt_id>")
@login_required
def result(attempt_id):
    con=db()
    result=con.execute("""SELECT attempts.*,tests.title,COALESCE(attempts.questions_json,tests.questions_json) AS snapshot FROM attempts JOIN tests ON tests.id=attempts.test_id
                          WHERE attempts.id=? AND attempts.user_id=?""",(attempt_id,session["user_id"])).fetchone()
    con.close()
    if not result: flash("Result not found.","danger"); return redirect(url_for("dashboard"))
    questions=json.loads(result["snapshot"]); answers=json.loads(result["answers_json"])
    review=[]
    for i,q in enumerate(questions):
        selected=answers.get(str(i),"")
        review.append({"question":q[0],"options":q[1],"correct":q[2],"selected":int(selected) if selected!="" else None})
    return render_template("result.html",result=result,review=review)

@app.route("/profile",methods=["GET","POST"])
@login_required
def profile():
    con=db()
    user=con.execute("SELECT * FROM users WHERE id=?",(session["user_id"],)).fetchone()
    if request.method=="POST":
        action=request.form.get("action")
        if action=="name":
            name=request.form.get("name","").strip()
            if name:
                con.execute("UPDATE users SET name=? WHERE id=?",(name,user["id"])); con.commit()
                flash("Profile name updated.","success")
        elif action=="password":
            old=request.form.get("current_password",""); new=request.form.get("new_password",""); confirm=request.form.get("confirm_password","")
            if not check_password_hash(user["password"],old): flash("Current password is incorrect.","danger")
            elif len(new)<6: flash("New password must contain at least 6 characters.","warning")
            elif new!=confirm: flash("New passwords do not match.","warning")
            else:
                con.execute("UPDATE users SET password=? WHERE id=?",(generate_password_hash(new),user["id"])); con.commit()
                flash("Password updated successfully.","success")
        return redirect(url_for("profile"))
    user=con.execute("SELECT * FROM users WHERE id=?",(session["user_id"],)).fetchone(); con.close()
    return render_template("profile.html",user=user)

@app.route("/refer")
@login_required
def refer():
    user=current_user(); con=db()
    referrals=con.execute("SELECT COUNT(*) FROM users WHERE id IN (SELECT id FROM users WHERE referral_code != ?) AND created_at >= ?",(user["referral_code"],"2000-01-01")).fetchone()[0]
    con.close()
    return render_template("refer.html",user=user,referrals=max(0,referrals-1))

@app.route("/contact")
@login_required
def contact(): return render_template("info.html",kind="contact")

@app.route("/community")
@login_required
def community(): return render_template("info.html",kind="community")

app.register_blueprint(create_admin(db, current_user))
app.add_template_filter(lambda raw: len(json.loads(raw)), "qcount")
init_db()

if __name__=="__main__":
    app.run(debug=True)
