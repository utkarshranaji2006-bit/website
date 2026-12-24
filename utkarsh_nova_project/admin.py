"""Admin panel: overview, tests, students and results."""
import csv, io, json, secrets
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort, Response
from werkzeug.security import generate_password_hash


def create_admin(db, current_user):
    bp = Blueprint("admin", __name__, url_prefix="/admin")

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    bp.app_context_processor(lambda: {"csrf_token": csrf_token})

    @bp.before_request
    def guard():
        user = current_user()
        if not user:
            flash("Please login to continue.", "warning")
            return redirect(url_for("login"))
        if not user["is_admin"]:
            flash("Admin access only.", "danger")
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            if not secrets.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
                abort(400, "Form expired. Go back, refresh and try again.")

    def with_db(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            con = db()
            try:
                result = fn(con, *args, **kwargs)
                con.commit()
                return result
            finally:
                con.close()
        return wrapper

    def one(con, table, row_id):
        row = con.execute(f"SELECT * FROM {table} WHERE id=?", (row_id,)).fetchone()
        if not row:
            abort(404)
        return row

    @bp.route("/")
    @with_db
    def overview(con):
        stats = con.execute("""SELECT
            (SELECT COUNT(*) FROM users WHERE is_admin=0) students,
            (SELECT COUNT(*) FROM tests) tests,
            (SELECT COUNT(*) FROM attempts) attempts,
            (SELECT COUNT(*) FROM enrollments) enrollments""").fetchone()
        recent = con.execute("""SELECT a.*, u.name, t.title FROM attempts a
            JOIN users u ON u.id=a.user_id JOIN tests t ON t.id=a.test_id
            ORDER BY a.id DESC LIMIT 8""").fetchall()
        newest = con.execute("SELECT * FROM users WHERE is_admin=0 ORDER BY id DESC LIMIT 6").fetchall()
        return render_template("admin/overview.html", stats=stats, recent=recent, newest=newest)

    @bp.route("/tests")
    @with_db
    def tests(con):
        q = request.args.get("q", "").strip()
        rows = con.execute("""SELECT t.*,
            (SELECT COUNT(*) FROM enrollments e WHERE e.test_id=t.id) enrolled,
            (SELECT COUNT(*) FROM attempts a WHERE a.test_id=t.id) attempts
            FROM tests t WHERE t.title LIKE ? OR t.exam LIKE ? ORDER BY t.id DESC""",
            (f"%{q}%", f"%{q}%")).fetchall()
        return render_template("admin/tests.html", tests=rows, q=q)

    def parse_questions(raw):
        data = json.loads(raw)
        if not isinstance(data, list) or not data:
            raise ValueError("Add at least one question.")
        clean = []
        for n, item in enumerate(data, 1):
            try:
                text, options, correct = item
                text = text.strip()
                options = [str(o).strip() for o in options]
                ok = text and len(options) == 4 and all(options) and type(correct) is int and 0 <= correct < 4
            except (TypeError, ValueError, AttributeError):
                ok = False
            if not ok:
                raise ValueError(f"Question {n}: fill the question, all 4 options and pick the correct one.")
            clean.append([text, options, correct])
        return clean

    @bp.route("/tests/new", methods=["GET", "POST"], defaults={"test_id": None})
    @bp.route("/tests/<int:test_id>/edit", methods=["GET", "POST"])
    @with_db
    def test_form(con, test_id):
        test = one(con, "tests", test_id) if test_id else None
        form = dict(test) if test else {"duration": 20, "price": 0, "validity": "Lifetime",
                                        "category": "Mock Test", "published": 1, "questions_json": "[]"}
        if request.method == "POST":
            f = request.form
            form = {k: f.get(k, "").strip() for k in
                    ("title", "exam", "description", "duration", "price", "validity", "category", "questions_json")}
            form["published"] = 1 if f.get("published") else 0
            try:
                if not form["title"] or not form["exam"]:
                    raise ValueError("Title and exam are required.")
                try:
                    duration, price = int(form["duration"]), int(form["price"])
                except ValueError:
                    raise ValueError("Duration and price must be whole numbers.")
                if duration < 1 or price < 0:
                    raise ValueError("Duration must be 1 or more, price 0 or more.")
                questions = parse_questions(form["questions_json"])
                values = (form["title"], form["exam"], form["description"], json.dumps(questions), duration,
                          price, form["validity"] or "Lifetime", form["category"] or "Mock Test", form["published"])
                cols = "title,exam,description,questions_json,duration,price,validity,category,published"
                if test:
                    sets = ",".join(c + "=?" for c in cols.split(","))
                    con.execute(f"UPDATE tests SET {sets} WHERE id=?", values + (test_id,))
                else:
                    con.execute(f"INSERT INTO tests({cols}) VALUES(?,?,?,?,?,?,?,?,?)", values)
                flash("Test saved.", "success")
                return redirect(url_for("admin.tests"))
            except json.JSONDecodeError:
                flash("Questions could not be read. Check the JSON.", "danger")
            except ValueError as e:
                flash(str(e), "danger")
        return render_template("admin/test_form.html", test=test, form=form)

    @bp.post("/tests/<int:test_id>/toggle")
    @with_db
    def toggle_test(con, test_id):
        one(con, "tests", test_id)
        con.execute("UPDATE tests SET published=1-published WHERE id=?", (test_id,))
        flash("Visibility updated.", "success")
        return redirect(url_for("admin.tests"))

    @bp.post("/tests/<int:test_id>/delete")
    @with_db
    def delete_test(con, test_id):
        one(con, "tests", test_id)
        for table in ("attempts", "enrollments"):
            con.execute(f"DELETE FROM {table} WHERE test_id=?", (test_id,))
        con.execute("DELETE FROM tests WHERE id=?", (test_id,))
        flash("Test deleted.", "success")
        return redirect(url_for("admin.tests"))

    @bp.route("/users")
    @with_db
    def users(con):
        q = request.args.get("q", "").strip()
        rows = con.execute("""SELECT u.*,
            (SELECT COUNT(*) FROM attempts a WHERE a.user_id=u.id) attempts
            FROM users u WHERE u.name LIKE ? OR u.email LIKE ? ORDER BY u.id DESC""",
            (f"%{q}%", f"%{q}%")).fetchall()
        return render_template("admin/users.html", users=rows, q=q)

    @bp.route("/users/<int:user_id>", methods=["GET", "POST"])
    @with_db
    def user_detail(con, user_id):
        user = one(con, "users", user_id)
        if request.method == "POST":
            action = request.form.get("action")
            if action == "coins":
                try:
                    coins = max(0, int(request.form.get("coins", "")))
                    con.execute("UPDATE users SET coins=? WHERE id=?", (coins, user_id))
                    flash("Coins updated.", "success")
                except (ValueError, OverflowError):
                    flash("Coins must be a whole number.", "danger")
            elif action == "password":
                new = request.form.get("new_password", "")
                if len(new) < 6:
                    flash("Password must be at least 6 characters.", "warning")
                else:
                    con.execute("UPDATE users SET password=? WHERE id=?", (generate_password_hash(new), user_id))
                    flash("Password reset.", "success")
            elif user["is_admin"]:
                flash("Admin accounts cannot be blocked or deleted.", "warning")
            elif action == "block":
                con.execute("UPDATE users SET blocked=1-blocked WHERE id=?", (user_id,))
                flash("Account status updated.", "success")
            elif action == "delete":
                for table in ("attempts", "enrollments"):
                    con.execute(f"DELETE FROM {table} WHERE user_id=?", (user_id,))
                con.execute("DELETE FROM users WHERE id=?", (user_id,))
                flash("Student deleted.", "success")
                return redirect(url_for("admin.users"))
            return redirect(url_for("admin.user_detail", user_id=user_id))
        history = con.execute("""SELECT a.*, t.title FROM attempts a JOIN tests t ON t.id=a.test_id
            WHERE a.user_id=? ORDER BY a.id DESC""", (user_id,)).fetchall()
        return render_template("admin/user_detail.html", user=user, history=history)

    def result_rows(con, test_id):
        sql = """SELECT a.*, u.name, u.email, t.title FROM attempts a
                 JOIN users u ON u.id=a.user_id JOIN tests t ON t.id=a.test_id"""
        args = ()
        if test_id:
            sql, args = sql + " WHERE a.test_id=?", (test_id,)
        return con.execute(sql + " ORDER BY a.id DESC", args).fetchall()

    @bp.route("/results")
    @with_db
    def results(con):
        test_id = request.args.get("test_id", type=int)
        tests = con.execute("SELECT id,title FROM tests ORDER BY title").fetchall()
        return render_template("admin/results.html", rows=result_rows(con, test_id), tests=tests, test_id=test_id)

    @bp.route("/results.csv")
    @with_db
    def results_csv(con):
        def safe(v):  # stop spreadsheet formula injection
            v = str(v)
            return "'" + v if v.startswith(("=", "+", "-", "@")) else v
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Student", "Email", "Test", "Score", "Total", "Correct", "Attempted", "Accuracy %", "Submitted (UTC)"])
        for r in result_rows(con, request.args.get("test_id", type=int)):
            w.writerow([safe(r["name"]), safe(r["email"]), safe(r["title"]), r["score"], r["total"],
                        r["correct"], r["attempted"], round(r["accuracy"], 1), r["submitted_at"]])
        return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=results.csv"})

    @bp.post("/results/<int:attempt_id>/delete")
    @with_db
    def delete_result(con, attempt_id):
        one(con, "attempts", attempt_id)
        con.execute("DELETE FROM attempts WHERE id=?", (attempt_id,))
        flash("Result deleted.", "success")
        return redirect(url_for("admin.results"))

    return bp
