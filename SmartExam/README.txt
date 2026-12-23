SMARTEXAM - Online Examination System with Face Detection

REQUIREMENTS
- Python 3.10 or 3.11 recommended
- MySQL Server and MySQL Workbench
- VS Code (optional)

SETUP
1. Extract SmartExam_Project.zip.
2. Open the SmartExam folder in VS Code.
3. Open a terminal in this folder.
4. Create and activate a virtual environment:
   Windows: py -3.11 -m venv venv
   Windows PowerShell: .\venv\Scripts\Activate.ps1
   If PowerShell blocks activation, use Command Prompt:
   venv\Scripts\activate.bat
5. Install packages:
   pip install -r requirements.txt
6. Open database/smart_exam.sql in MySQL Workbench and execute it.
7. Set your MySQL password before running (PowerShell example):
   $env:DB_USER='root'
   $env:DB_PASSWORD='YOUR_MYSQL_PASSWORD'
   $env:DB_NAME='smart_exam'
   $env:SECRET_KEY='replace-with-a-long-random-secret'
8. Run:
   python app.py
9. Open http://127.0.0.1:5000

CREATE ADMIN
- Register a normal account through the website.
- In MySQL Workbench execute:
  USE smart_exam;
  UPDATE users SET role='admin' WHERE email='your-email@example.com';
- Log out and log in again. The account will open the Admin Dashboard.

IMPORTANT
- The app does not perform identity recognition or decide that someone cheated.
- It detects zero, one or multiple visible faces and records only status/time.
- Webcam permission is requested in the browser. Frames are processed by the local Flask app and are not stored.
- This is a learning/demo project. Add stronger exam security, CSRF protection, rate limiting,
  server-side exam time enforcement, and privacy/consent review before real institutional use.
