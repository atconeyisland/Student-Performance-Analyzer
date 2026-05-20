from flask import Flask, render_template, request, session, redirect, url_for, flash, send_file
from db import get_connection, log_audit
from auth import hash_password, login_required
import csv, os, datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
import webbrowser, threading

app = Flask(__name__)
app.secret_key = 'spa_secret_key_change_this'  # change in production

# ── LOGIN ──
@app.route('/', methods=['GET', 'POST'])
@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        hashed   = hash_password(password)

        try:
            conn   = get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT * FROM users WHERE username = %s",
                (username,)
            )
            user = cursor.fetchone()
            cursor.close()
            conn.close()
        except Exception as e:
            flash(f'Database error: {e}', 'error')
            return render_template('login.html')

        if not user or user['password_hash'] != hashed:
            log_audit(None, 'LOGIN_FAILED', f'Username attempted: {username}')
            flash('Invalid username or password.', 'error')
            return render_template('login.html')

        if not user['is_active']:
            log_audit(user['id'], 'LOGIN_FAILED', 'Account is disabled')
            flash('Account is disabled. Contact admin.', 'error')
            return render_template('login.html')

        # success — populate session
        session['user_id']  = user['id']
        session['username'] = user['username']
        session['role']     = user['role']

        # if student, grab their student_id
        session['student_id'] = None
        if user['role'] == 'student':
            try:
                conn   = get_connection()
                cursor = conn.cursor(dictionary=True)
                cursor.execute(
                    "SELECT id FROM students WHERE user_id = %s",
                    (user['id'],)
                )
                student = cursor.fetchone()
                cursor.close()
                conn.close()
                if student:
                    session['student_id'] = student['id']
            except Exception as e:
                print(f"[SESSION ERROR] {e}")

        log_audit(user['id'], 'LOGIN_SUCCESS', f'Role: {user["role"]}')
        return redirect(url_for('dashboard'))

    return render_template('login.html')


# ── LOGOUT ──
@app.route('/logout')
def logout():
    log_audit(session.get('user_id'), 'LOGOUT', f'User: {session.get("username")}')
    session.clear()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('login'))

# ── STUDENT CRUD ──
@app.route('/students')
@login_required(roles=['admin', 'faculty'])
def view_students():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM v_student_grades ORDER BY id")
        students = cursor.fetchall()
        cursor.close()
        conn.close()
        return render_template('students.html', students=students)
    except Exception as e:
        flash(f'Error fetching students: {e}', 'error')
        return redirect(url_for('dashboard'))

@app.route('/students/add', methods=['GET', 'POST'])
@login_required(roles=['admin', 'faculty'])
def add_student():
    if request.method == 'POST':
        name   = request.form.get('name', '').strip()
        dept   = request.form.get('department', '').strip()
        marks  = request.form.get('marks', 0)
        try:
            conn   = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO students (name, department, marks) VALUES (%s, %s, %s)",
                (name, dept, marks)
            )
            conn.commit()
            log_audit(session['user_id'], 'ADD_STUDENT',
                      f'Name: {name} | Dept: {dept} | Marks: {marks}')
            flash(f'Student {name} added successfully.', 'success')
            cursor.close()
            conn.close()
            return redirect(url_for('view_students'))
        except Exception as e:
            flash(f'Error adding student: {e}', 'error')
    return render_template('add_student.html')

@app.route('/students/search')
@login_required(roles=['admin', 'faculty'])
def search_by_dept():
    dept = request.args.get('dept', '').strip()
    
    # if empty search, just redirect to all students
    if not dept:
        return redirect(url_for('view_students'))
    
    dept     = request.args.get('dept', '').strip()
    students = []
    if dept:
        try:
            conn   = get_connection()
            cursor = conn.cursor(dictionary=True)
            # collation handles case-insensitivity, no LOWER() needed
            cursor.execute(
                "SELECT * FROM v_student_grades WHERE department = %s ORDER BY id",
                (dept,)
            )
            students = cursor.fetchall()
            cursor.close()
            conn.close()
            if not students:
                flash(f'No students found in department: {dept}', 'error')
        except Exception as e:
            flash(f'Error searching: {e}', 'error')
    return render_template('students.html', students=students, search=True, dept=dept)

@app.route('/students/update/<int:student_id>', methods=['GET', 'POST'])
@login_required(roles=['admin', 'faculty'])
def update_student(student_id):
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM students WHERE id = %s", (student_id,))
        student = cursor.fetchone()
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f'Error: {e}', 'error')
        return redirect(url_for('view_students'))

    if not student:
        flash('Student not found.', 'error')
        return redirect(url_for('view_students'))

    if request.method == 'POST':
        new_dept  = request.form.get('department', '').strip()
        new_marks = request.form.get('marks', 0)
        try:
            conn   = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE students SET department = %s, marks = %s WHERE id = %s",
                (new_dept, new_marks, student_id)
            )
            conn.commit()
            log_audit(session['user_id'], 'UPDATE_STUDENT',
                      f'ID:{student_id} | dept: {student["department"]}→{new_dept} | marks: {student["marks"]} to {new_marks}')
            flash('Student updated successfully.', 'success')
            cursor.close()
            conn.close()
            return redirect(url_for('view_students'))
        except Exception as e:
            flash(f'Error updating: {e}', 'error')

    return render_template('update_student.html', student=student)

@app.route('/students/delete/<int:student_id>', methods=['POST'])
@login_required(roles=['admin'])
def delete_student(student_id):
    try:
        conn   = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM students WHERE id = %s", (student_id,))
        conn.commit()
        # trigger auto-fires audit log at DB level
        flash('Student deleted successfully.', 'success')
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f'Error deleting: {e}', 'error')
    return redirect(url_for('view_students'))

@app.route('/students/own')
@login_required(roles=['student'])
def view_own_record():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM v_student_grades WHERE user_id = %s",
            (session['user_id'],)
        )
        student = cursor.fetchone()
        cursor.close()
        conn.close()
        return render_template('own_record.html', student=student)
    except Exception as e:
        flash(f'Error: {e}', 'error')
        return redirect(url_for('dashboard'))

# -- ANALYTICS --
@app.route('/dashboard')
@login_required()
def dashboard():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)

        # overall stats
        cursor.execute("""
            SELECT 
                COUNT(*)            AS total,
                ROUND(AVG(marks),1) AS avg_marks,
                MAX(marks)          AS highest,
                MIN(marks)          AS lowest
            FROM students
        """)
        stats = cursor.fetchone()

        # grade distribution
        cursor.execute("""
            SELECT
                SUM(CASE WHEN marks >= 90 THEN 1 ELSE 0 END) AS A,
                SUM(CASE WHEN marks BETWEEN 75 AND 89 THEN 1 ELSE 0 END) AS B,
                SUM(CASE WHEN marks BETWEEN 60 AND 74 THEN 1 ELSE 0 END) AS C,
                SUM(CASE WHEN marks BETWEEN 40 AND 59 THEN 1 ELSE 0 END) AS D,
                SUM(CASE WHEN marks < 40 THEN 1 ELSE 0 END) AS F
            FROM students
        """)
        grades = cursor.fetchone()

        # top 3 performers
        cursor.execute("SELECT * FROM v_top_performers LIMIT 3")
        top3 = cursor.fetchall()

        # dept leaderboard via stored procedure
        cursor.callproc('GetDeptLeaderboard')
        leaderboard = []
        for result in cursor.stored_results():
            leaderboard = result.fetchall()

        # dept summary for bar chart
        cursor.execute("SELECT * FROM v_dept_summary")
        dept_summary = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('dashboard.html',
            stats       = stats,
            grades      = grades,
            top3        = top3,
            leaderboard = leaderboard,
            dept_summary= dept_summary
        )
    except Exception as e:
        flash(f'Dashboard error: {e}', 'error')
        return render_template('dashboard.html', stats=None)
    
@app.route('/analytics')
@login_required(roles=['admin', 'faculty'])
def analytics():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)

        # full dept summary
        cursor.execute("SELECT * FROM v_dept_summary ORDER BY avg_marks DESC")
        dept_summary = cursor.fetchall()

        # marks distribution with percentage
        cursor.execute("""
            SELECT
                CASE
                    WHEN marks >= 90 THEN 'A (90-100)'
                    WHEN marks >= 75 THEN 'B (75-89)'
                    WHEN marks >= 60 THEN 'C (60-74)'
                    WHEN marks >= 40 THEN 'D (40-59)'
                    ELSE 'F (below 40)'
                END AS grade_band,
                COUNT(*) AS count,
                ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM students), 1) AS percentage
            FROM students
            GROUP BY grade_band
            ORDER BY MIN(marks) DESC
        """)
        distribution = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('analytics.html',
            dept_summary = dept_summary,
            distribution = distribution
        )
    except Exception as e:
        flash(f'Analytics error: {e}', 'error')
        return redirect(url_for('dashboard'))

@app.route('/export/csv')
@login_required(roles=['admin', 'faculty'])
def export_csv():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT s.id, s.name, s.department, s.marks,
                CASE
                    WHEN marks >= 90 THEN 'A'
                    WHEN marks >= 75 THEN 'B'
                    WHEN marks >= 60 THEN 'C'
                    WHEN marks >= 40 THEN 'D'
                    ELSE 'F'
                END AS grade
            FROM students s
            WHERE marks > (SELECT AVG(marks) FROM students)
            ORDER BY marks DESC
        """)
        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        os.makedirs('exports', exist_ok=True)
        filename = f"high_performers_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        filepath = os.path.join('exports', filename)

        with open(filepath, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['id','name','department','marks','grade'])
            writer.writeheader()
            writer.writerows(rows)

        log_audit(session['user_id'], 'EXPORT_CSV', f'File: {filename} | Rows: {len(rows)}')
        return send_file(filepath, as_attachment=True, download_name=filename)
    except Exception as e:
        flash(f'Export error: {e}', 'error')
        return redirect(url_for('dashboard'))
    
@app.route('/export/excel')
@login_required(roles=['admin', 'faculty'])
def export_excel():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.callproc('GetFullStudentReport')
        students = []
        for result in cursor.stored_results():
            students = result.fetchall()

        cursor.execute("SELECT * FROM v_dept_summary ORDER BY avg_marks DESC")
        dept_summary = cursor.fetchall()

        cursor.close()
        conn.close()

        wb           = Workbook()
        header_font  = Font(bold=True, color="FFFFFF", name="Calibri", size=11)
        header_fill  = PatternFill("solid", fgColor="2C2C2C")
        header_align = Alignment(horizontal='center', vertical='center')
        alt_fill     = PatternFill("solid", fgColor="F5F5F0")
        headers      = ['ID', 'Name', 'Department', 'Marks', 'Grade', 'Enrolled']

        def write_student_sheet(ws, data):
            for col, h in enumerate(headers, 1):
                cell           = ws.cell(row=1, column=col, value=h)
                cell.font      = header_font
                cell.fill      = header_fill
                cell.alignment = header_align
            for row_idx, s in enumerate(data, 2):
                values = [
                    s['id'],
                    s['name'],
                    s['department'],
                    float(s['marks']),
                    s['grade'],
                    s['enrolled_at'].strftime('%d %b %Y') if s['enrolled_at'] else ''
                ]
                for col_idx, val in enumerate(values, 1):
                    cell           = ws.cell(row=row_idx, column=col_idx, value=val)
                    cell.alignment = Alignment(horizontal='center')
                    if row_idx % 2 == 0:
                        cell.fill = alt_fill
            for col in ws.columns:
                max_len = max((len(str(cell.value or '')) for cell in col), default=0)
                ws.column_dimensions[col[0].column_letter].width = max_len + 6

        # sheet 1 -- all students consolidated
        ws_all       = wb.active
        ws_all.title = "All Students"
        write_student_sheet(ws_all, students)

        # sheets 2,3,4 -- one per department dynamically
        departments = sorted(set(s['department'] for s in students))
        for dept in departments:
            dept_data = [s for s in students if s['department'] == dept]
            ws        = wb.create_sheet(dept)
            write_student_sheet(ws, dept_data)

        # last sheet -- department summary
        ws_summary       = wb.create_sheet("Department Summary")
        summary_headers  = ['Department', 'Total Students', 'Avg Marks', 'Highest', 'Lowest']
        for col, h in enumerate(summary_headers, 1):
            cell           = ws_summary.cell(row=1, column=col, value=h)
            cell.font      = header_font
            cell.fill      = header_fill
            cell.alignment = header_align
        for row_idx, d in enumerate(dept_summary, 2):
            values = [
                d['department'],
                d['total'],
                float(d['avg_marks']),
                float(d['highest']),
                float(d['lowest'])
            ]
            for col_idx, val in enumerate(values, 1):
                cell           = ws_summary.cell(row=row_idx, column=col_idx, value=val)
                cell.alignment = Alignment(horizontal='center')
                if row_idx % 2 == 0:
                    cell.fill = alt_fill
        total_row = len(dept_summary) + 2
        total_cell = ws_summary.cell(row=total_row, column=1, value="TOTAL")
        total_cell.font = Font(bold=True, name="Calibri")
        count_cell = ws_summary.cell(row=total_row, column=2,
                                     value=sum(d['total'] for d in dept_summary))
        count_cell.font = Font(bold=True, name="Calibri")
        for col in ws_summary.columns:
            max_len = max((len(str(cell.value or '')) for cell in col), default=0)
            ws_summary.column_dimensions[col[0].column_letter].width = max_len + 6

        os.makedirs('exports', exist_ok=True)
        filename = f"student_report_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        filepath = os.path.join('exports', filename)
        wb.save(filepath)

        log_audit(session['user_id'], 'EXPORT_EXCEL', f'File: {filename}')
        return send_file(filepath, as_attachment=True, download_name=filename)

    except Exception as e:
        flash(f'Excel export error: {e}', 'error')
        return redirect(url_for('dashboard'))
    
# -- USER MANAGEMENT --
@app.route('/users')
@login_required(roles=['admin'])
def list_users():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT id, username, role, is_active, created_at 
            FROM users 
            ORDER BY created_at DESC
        """)
        users = cursor.fetchall()
        cursor.close()
        conn.close()
        return render_template('users.html', users=users)
    except Exception as e:
        flash(f'Error fetching users: {e}', 'error')
        return redirect(url_for('dashboard'))
    
@app.route('/users/create', methods=['GET', 'POST'])
@login_required(roles=['admin'])
def create_user():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        role     = request.form.get('role', '').strip()
        name     = request.form.get('name', '').strip()
        dept     = request.form.get('department', '').strip()

        conn = get_connection()
        conn.start_transaction()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO users (username, password_hash, role)
                VALUES (%s, %s, %s)
            """, (username, hash_password(password), role))
            user_id = cursor.lastrowid

            if role == 'student':
                cursor.execute("""
                    INSERT INTO students (name, department, marks, user_id)
                    VALUES (%s, %s, %s, %s)
                """, (name, dept, 0, user_id))

            conn.commit()
            log_audit(session['user_id'], 'CREATE_USER',
                      f'Username: {username} | Role: {role}')
            flash(f'User {username} created successfully.', 'success')
            cursor.close()
            conn.close()
            return redirect(url_for('list_users'))
        except Exception as e:
            conn.rollback()
            flash(f'Error creating user: {e}', 'error')
            cursor.close()
            conn.close()

    return render_template('create_user.html')

@app.route('/users/create-mysql-users', methods=['POST'])
@login_required(roles=['admin'])
def create_mysql_users():
    try:
        conn   = get_connection()
        cursor = conn.cursor()

        statements = [
            "CREATE USER IF NOT EXISTS 'spa_admin'@'localhost' IDENTIFIED BY 'admin_pass'",
            "GRANT SELECT,INSERT,UPDATE,DELETE ON spa_db.* TO 'spa_admin'@'localhost'",
            "CREATE USER IF NOT EXISTS 'spa_faculty'@'localhost' IDENTIFIED BY 'faculty_pass'",
            "GRANT SELECT,INSERT,UPDATE ON spa_db.students TO 'spa_faculty'@'localhost'",
            "GRANT SELECT ON spa_db.users TO 'spa_faculty'@'localhost'",
            "GRANT INSERT ON spa_db.audit_log TO 'spa_faculty'@'localhost'",
            "CREATE USER IF NOT EXISTS 'spa_student'@'localhost' IDENTIFIED BY 'student_pass'",
            "GRANT SELECT ON spa_db.students TO 'spa_student'@'localhost'",
            "GRANT SELECT ON spa_db.users TO 'spa_student'@'localhost'",
            "FLUSH PRIVILEGES"
        ]

        for stmt in statements:
            cursor.execute(stmt)

        log_audit(session['user_id'], 'CREATE_MYSQL_USERS', 'spa_admin, spa_faculty, spa_student created')
        flash('MySQL application users created successfully.', 'success')
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f'Error creating MySQL users: {e}', 'error')
    return redirect(url_for('list_users'))

@app.route('/users/toggle/<int:user_id>', methods=['POST'])
@login_required(roles=['admin'])
def toggle_user(user_id):
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT username, is_active FROM users WHERE id = %s", (user_id,))
        user = cursor.fetchone()

        if not user:
            flash('User not found.', 'error')
            return redirect(url_for('list_users'))

        new_status = 0 if user['is_active'] else 1
        cursor.execute("UPDATE users SET is_active = %s WHERE id = %s", (new_status, user_id))
        conn.commit()

        status_str = 'ACTIVE' if new_status else 'INACTIVE'
        log_audit(session['user_id'], f'TOGGLE_USER_{status_str}',
                  f'Username: {user["username"]}')
        flash(f'User {user["username"]} is now {status_str.lower()}.', 'success')
        cursor.close()
        conn.close()
    except Exception as e:
        flash(f'Error toggling user: {e}', 'error')
    return redirect(url_for('list_users'))

# -- AUDIT LOG --
@app.route('/audit')
@login_required(roles=['admin'])
def view_audit():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT a.id, u.username, a.action, a.details, a.timestamp
            FROM audit_log a
            LEFT JOIN users u ON a.user_id = u.id
            ORDER BY a.timestamp DESC
            LIMIT 20
        """)
        logs = cursor.fetchall()
        cursor.close()
        conn.close()
        return render_template('audit.html', logs=logs)
    except Exception as e:
        flash(f'Error fetching audit log: {e}', 'error')
        return redirect(url_for('dashboard'))
    
@app.route('/leaderboard')
@login_required()
def leaderboard():
    try:
        conn   = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM v_top_performers LIMIT 10")
        top_performers = cursor.fetchall()

        cursor.callproc('GetDeptLeaderboard')
        dept_leaderboard = []
        for result in cursor.stored_results():
            dept_leaderboard = result.fetchall()

        cursor.close()
        conn.close()
        return render_template('leaderboard.html',
            top_performers   = top_performers,
            dept_leaderboard = dept_leaderboard
        )
    except Exception as e:
        flash(f'Error: {e}', 'error')
        return redirect(url_for('dashboard'))

if __name__ == '__main__':
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(debug=False)