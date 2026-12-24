UTKARSH NOVA - FLASK PROJECT

1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Run:  py -m pip install -r requirements.txt
4. Run:  py app.py
5. Open: http://127.0.0.1:5000

ADMIN LOGIN 
Email: utkarshranaji2006@gmail.com
Password: (jo aapne set kiya)

Change the admin password before deploying publicly. Set environment variables SECRET_KEY and ADMIN_PASSWORD for production. The SQLite database utkarshnova.db is created automatically on first run.

ADMIN PANEL
Login with the admin account, then click Admin Panel in the left sidebar, or visit /admin.

TEST QUESTION JSON FORMAT
[
  ["Question text", ["Option A", "Option B", "Option C", "Option D"], 2]
]
Correct option index: 0=A, 1=B, 2=C, 3=D.

NOTES
- Existing questions format is retained so the student's attempt and result code remain compatible.
- The supplied project did not include the original tests.html, test_detail.html, my_tests.html, result.html, profile.html, refer.html and info.html templates. Basic compatible versions have been included so the app routes render. Please compare these with your original versions if you have backups.
- Admin panel currently manages test metadata/questions, publish status, students, accounts and results. Questions are entered as JSON in the test editor.
