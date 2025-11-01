import datetime 
from datetime import datetime, timedelta, date, time
from flask import Flask, jsonify, request, session, send_file
import pandas as pd
import mysql.connector
from mysql.connector import Error
from dateutil.relativedelta import relativedelta
from werkzeug.security import check_password_hash
import base64
import mimetypes
from io import BytesIO


app = Flask(__name__)
app.secret_key = 'password123'

#Admin auth
from flask import Flask, request, redirect, url_for, session, render_template_string, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

# CSV fallback (for now)
DATA = "../data/processed/cleaned_time_off_data.csv"
df = pd.read_csv(DATA)

# MySQL Database Configuration
DB_CONFIG = {
    'host': 'localhost',
    'port': 5003,
    'user': 'root',
    'password': 'password',
    'database': 'uci'
}
# ----------------- Notification helper ----------------- NEW
def create_notification(staff_name, message):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO notifications (staff_name, message) VALUES (%s, %s)",
        (staff_name, message)
    )
    conn.commit()
    cursor.close()
    conn.close()
# -------------------------------------------------------
def get_db_connection():
    """Create and return a database connection"""
    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        if connection.is_connected():
            return connection
    except Error as e:
        print(f"Error connecting to MySQL: {e}")
        return None

def find_last_entry(staff_id):
    """Find the last entry for a given staff ID - MySQL version"""
    connection = get_db_connection()
    
    if not connection:
        # Fallback to CSV
        staff_records = df[df["staff_name"].astype(str).str.strip() == str(staff_id).strip()]
        if staff_records.empty:
            return {}
        return staff_records.iloc[-1].to_dict()
    
    try:
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT * FROM time_off_records 
            WHERE staff_name = %s 
            ORDER BY start_date DESC 
            LIMIT 1
        """
        cursor.execute(query, (staff_id,))
        result = cursor.fetchone()
        
        cursor.close()
        connection.close()
        
        return result if result else {}
        
    except Error as e:
        print(f"Error querying database: {e}")
        connection.close()
        return {}
    
def log_supervisor_action(
    record_id,
    supervisor_name,
    staff_name,
    action_type,
    reason=None,
    old_expiry_date=None,
    new_expiry_date=None
):
    """Log supervisor actions (approve/reject/auto actions)"""
    connection = get_db_connection()
    if not connection:
        print("Failed to connect to DB while logging action")
        return

    try:
        cursor = connection.cursor()
        cursor.execute("""
            INSERT INTO supervisor_action_history 
            (record_id, supervisor_name, staff_name, action_type, action_reason, old_expiry_date, new_expiry_date)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            record_id,
            supervisor_name,
            staff_name,
            action_type,
            reason,
            old_expiry_date,
            new_expiry_date
        ))
        connection.commit()
        cursor.close()
        connection.close()
    except Error as e:
        print(f"Error logging supervisor action: {e}")
        connection.close()



#Admin auth
#Define the privilege levels as a dictionary with ascending values
PRIVILEGE_LEVELS = {
    'staff': 1,
    'supervisor': 2,
    'admin': 3
}

#Make our own decorator for specifying which role can access which endpoint
def role_required(required_role):
    """
    This is a "decorator" function. It wraps other functions (like our page routes)
    to check for user roles before running them.
    
    It checks if:
    1. The user is logged in.
    2. The user's role has a privilege level GREATER THAN OR EQUAL TO
       the required privilege level.
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # 1. Check if user is logged in
            if 'user_id' not in session or 'role' not in session:
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('login'))

            # 2. Check if user has sufficient privilege
            user_role = session.get('role')
            if user_role not in PRIVILEGE_LEVELS:
                flash('Invalid user role.', 'danger')
                return redirect(url_for('login')) # Or a forbidden page

            user_privilege = PRIVILEGE_LEVELS[user_role]
            required_privilege = PRIVILEGE_LEVELS.get(required_role, 99) # Default to a high number if role invalid

            if user_privilege < required_privilege:
                flash('You do not have permission to access this page.', 'danger')
                return redirect(url_for('index')) # Redirect to a safe page

            # If all checks pass, run the original route function
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# --- Simple HTML Templates (for demonstration) ---
# In a real app, you would put these in separate .html files and use render_template()

HTML_LAYOUT = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Role-Based App</title>
    <style>
        body { font-family: sans-serif; margin: 2em; }
        nav { background: #eee; padding: 1em; border-radius: 8px; }
        nav a { margin-right: 1em; }
        .flash { padding: 1em; margin: 1em 0; border-radius: 8px; }
        .flash.warning { background: #fff3cd; }
        .flash.danger { background: #f8d7da; }
        .flash.success { background: #d4edda; }
        .content { margin-top: 1em; }
    </style>
</head>
<body>
    <nav>
        <a href="{{ url_for('index') }}">Home</a>
        {% if 'user_id' in session %}
            <a href="{{ url_for('dashboard') }}">Dashboard (Staff)</a>
            <a href="{{ url_for('supervisor_page') }}">Supervisor Page</a>
            <a href="{{ url_for('admin_page') }}">Admin Page</a>
            <span>Logged in as: <strong>{{ session.username }} ({{ session.role }})</strong></span>
            <a href="{{ url_for('logout') }}" style="float: right;">Logout</a>
        {% else %}
            <a href="{{ url_for('login') }}">Login</a>
            <a href="{{ url_for('register') }}">Register</a>
        {% endif %}
    </nav>
    <div class="content">
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% if messages %}
                {% for category, message in messages %}
                    <div class="flash {{ category }}">{{ message }}</div>
                {% endfor %}
            {% endif %}
        {% endwith %}
        {% block content %}{% endblock %}
    </div>
</body>
</html>
"""

HTML_INDEX = HTML_LAYOUT.replace('{% block content %}{% endblock %}', "<h1>Welcome!</h1><p>This is the public home page.</p>")

HTML_LOGIN = HTML_LAYOUT.replace('{% block content %}{% endblock %}', """
<h2>Login</h2>
<form method="POST">
    <label>Username:</label><br>
    <input type="text" name="username" required><br>
    <label>Password:</label><br>
    <input type="password" name="password" required><br><br>
    <input type="submit" value="Login">
</form>
""")

HTML_REGISTER = HTML_LAYOUT.replace('{% block content %}{% endblock %}', """
<h2>Register</h2>
<p>Note: In a real app, you would likely not let users choose their own role during registration.
This would be set by an admin. This is just for demonstration.</p>
<form method="POST">
    <label>Username:</label><br>
    <input type="text" name="username" required><br>
    <label>Password:</label><br>
    <input type="password" name="password" required><br>
    <label>Role:</label><br>
    <select name="role">
        <option value="staff">Staff</option>
        <option value="supervisor">Supervisor</option>
        <option value="admin">Admin</option>
    </select><br><br>
    <input type="submit" value="Register">
</form>
""")

@app.route('/')
def index():
    return render_template_string(HTML_INDEX)

@app.get("/api/auth/whoami")
def api_whoami():
    if "user_id" not in session:
        return jsonify({"authenticated": False}), 401
    return jsonify({
        "authenticated": True,
        "username": session.get("username"),
        "role": session.get("role")
    }), 200

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user_role = request.form['role']

        # Ensure role is valid
        if user_role not in PRIVILEGE_LEVELS:
            flash('Invalid role selected.', 'danger')
            return redirect(url_for('register'))

        # Use werkzeug to create a hash of the password
        password_hash = generate_password_hash(password)

        conn = get_db_connection()
        if not conn:
            flash('Database connection failed.', 'danger')
            return redirect(url_for('register'))

        cursor = conn.cursor()
        try:
            # --- SQL Injection Protection ---
            # We pass the values as a separate tuple (username, password_hash, level)
            # The connector safely "escapes" them, preventing SQL Injection attacks.
            # NEVER use f-strings or string concatenation to build queries with user input.
            query = "INSERT INTO users (username, password_hash, user_role) VALUES (%s, %s, %s)"
            cursor.execute(query, (username, password_hash, user_role))
            conn.commit()
            flash('Registration successful! Please log in.', 'success')
            return redirect(url_for('login'))
        
        except Error as e:
            if e.errno == 1062: # Error code for "Duplicate entry"
                flash('Username already exists.', 'danger')
            else:
                flash(f'An error occurred: {e}', 'danger')
            return redirect(url_for('register'))
        
        finally:
            cursor.close()
            conn.close()

    return render_template_string(HTML_REGISTER)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        if not conn:
            flash('Database connection failed.', 'danger')
            return redirect(url_for('login'))
        
        # We use a dictionary cursor to get results as Python dicts
        cursor = conn.cursor(dictionary=True)
        
        try:
            query = "SELECT * FROM users WHERE username = %s"
            cursor.execute(query, (username,))
            user = cursor.fetchone() # Get one user

            if user and check_password_hash(user['password_hash'], password):
                # --- Session Management ---
                # Password is correct! We store user info in the "session".
                # Flask securely stores this on the server and gives the user a cookie.
##                session['user_id'] = user['id']
##                session['username'] = user['username']
##                session['role'] = user['user_role']
##                
##                flash(f'Welcome back, {user["username"]}!', 'success')
##                return redirect(url_for('dashboard'))
                    normalized_role = (user['user_role'] or '').strip().lower() #NEWLY ADDED
                    session['user_id'] = user['id']
                    session['username'] = user['username']
                    session['role'] = normalized_role

                    flash(f'Welcome back, {user["username"]}! You are logged in as {normalized_role}.', 'success')
                    return redirect(url_for('dashboard'))
            else:
                flash('Invalid username or password.', 'danger')
                return redirect(url_for('login'))
        
        except Error as e:
            flash(f'An error occurred: {e}', 'danger')
            return redirect(url_for('login'))
        
        finally:
            cursor.close()
            conn.close()

    return render_template_string(HTML_LOGIN)

@app.route('/logout')
def logout():
    # Clear the user's data from the session
    session.pop('user_id', None)
    session.pop('username', None)
    session.pop('role', None)
    flash('You have been logged out.', 'success')
    return redirect(url_for('index'))

# --- Protected Routes ---
# We use our @role_required() decorator to protect these pages.

@app.route('/dashboard')
@role_required('staff') # Requires 'staff' (level 1) or higher
def dashboard():
    page_content = "<h1>Staff Dashboard</h1><p>Welcome! All logged-in staff, supervisors, and admins can see this page.</p>"
    return render_template_string(HTML_LAYOUT.replace('{% block content %}{% endblock %}', page_content))

@app.route('/supervisor')
@role_required('supervisor') # Requires 'supervisor' (level 2) or higher
def supervisor_page():
    page_content = "<h1>Supervisor Page</h1><p>Only supervisors and admins can see this page.</p>"
    return render_template_string(HTML_LAYOUT.replace('{% block content %}{% endblock %}', page_content))

@app.route('/admin')
@role_required('admin') # Requires 'admin' (level 3) only
def admin_page():
    page_content = "<h1>Admin Panel</h1><p>Only admins can see this page.</p>"
    return render_template_string(HTML_LAYOUT.replace('{% block content %}{% endblock %}', page_content))

# ------ staff endpoints ------
@app.route("/supervisors", methods=["GET"])
def get_supervisors():
    connection = get_db_connection()
    
    if not connection:
        # Fallback to CSV
        supervisors = (
            df[["supervisor_name"]]
            .dropna(subset=["supervisor_name"])
            .drop_duplicates()
            .to_dict(orient="records")
        )
        return jsonify(supervisors)
    
    try:
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT DISTINCT supervisor_name 
            FROM time_off_records 
            WHERE supervisor_name IS NOT NULL
        """
        cursor.execute(query)
        supervisors = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        return jsonify(supervisors)
        
    except Error as e:
        connection.close()
        return jsonify({"error": str(e)}), 500

# @app.route("/api/staff/<staff_name>/records", methods=["GET"])
# @role_required('admin')
# def get_staff_records(staff_name):
#     connection = get_db_connection()

#     desired_cols = [
#         # common
#         "request_type", "approval_status", "supervisor_name", "leave_description",
#         # extra work
#         "hours_earned", "date_earned", "expiry_date",
#         # time off
#         "hours_to_clear_num", "hours_to_clear", "start_date", "end_date", "date_to_clear",
#         # optional/debug
#         "created_date", "responder_email", "supervisor_email",
#     ]

#     if not connection:
#         # CSV fallback
#         df_local = df.copy()
#         df_local["staff_name"] = df_local["staff_name"].astype(str).str.strip()
#         records = df_local[df_local["staff_name"].str.lower() == staff_name.lower()]
#         if records.empty:
#             return jsonify([])  # return empty list instead of 404 so FE can render

#         existing = [c for c in desired_cols if c in records.columns]
#         out = records[existing].fillna("")
#         return jsonify(out.to_dict(orient="records"))

#     try:
#         cursor = connection.cursor(dictionary=True)
#         query = """
#             SELECT
#                 request_type,
#                 approval_status,
#                 supervisor_name,
#                 leave_description,
#                 hours_earned,
#                 date_earned,
#                 expiry_date,
#                 hours_to_clear_num,
#                 hours_to_clear,
#                 start_date,
#                 end_date,
#                 start_time,
#                 end_time,
#                 created_date,
#                 responder_email,
#                 supervisor_email
#             FROM time_off_records
#             WHERE LOWER(staff_name) = LOWER(%s)
#             ORDER BY COALESCE(start_date, date_earned, created_date) DESC
#         """
#         cursor.execute(query, (staff_name,))
#         records = cursor.fetchall()

#         cursor.close()
#         connection.close()

#         return jsonify(records or [])

#     except Error as e:
#         if connection:
#             connection.close()
#         return jsonify({"error": str(e)}), 500

# NEW
@app.route("/api/staff/<staff_name>/records", methods=["GET"])
def get_staff_records(staff_name):
    connection = get_db_connection()

    desired_cols = [
        # common
        "request_type", "approval_status", "supervisor_name", "leave_description",
        # extra work
        "hours_earned", "date_earned", "expiry_date",
        # time off
        "hours_to_clear_num", "hours_to_clear", "start_date", "end_date", "date_to_clear",
        # optional/debug
        "created_date", "responder_email", "supervisor_email",
    ]

    if not connection:
        # CSV fallback
        df_local = df.copy()
        df_local["staff_name"] = df_local["staff_name"].astype(str).str.strip()
        records = df_local[df_local["staff_name"].str.lower() == staff_name.lower()]
        if records.empty:
            return jsonify([])

        existing = [c for c in desired_cols if c in records.columns]
        out = records[existing].fillna("")
        return jsonify(out.to_dict(orient="records"))

    try:
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT
                id,  
                request_type,
                approval_status,
                supervisor_name,
                leave_description,
                hours_earned,
                date_earned,
                expiry_date,
                hours_to_clear_num,
                hours_to_clear,
                start_date,
                end_date,
                start_time,
                end_time,
                created_date,
                responder_email,
                supervisor_email,
                leave_duration_days
            FROM time_off_records
            WHERE LOWER(staff_name) = LOWER(%s)
            ORDER BY 
                COALESCE(
                    CAST(start_date AS DATETIME), 
                    CAST(date_earned AS DATETIME), 
                    created_date
                ) DESC
        """
        cursor.execute(query, (staff_name,))
        records = cursor.fetchall()

        cursor.close()
        connection.close()

        # Convert non-JSON-serializable types to strings
        for record in records:
            for key, value in record.items():
                if value is None:
                    record[key] = None
                elif isinstance(value, datetime):
                    record[key] = value.isoformat()
                elif isinstance(value, date):
                    record[key] = value.isoformat()
                elif isinstance(value, time):
                    # Handle datetime.time objects
                    record[key] = value.strftime("%H:%M:%S")
                elif isinstance(value, timedelta):
                    # FIXED: Check if this is a time field (start_time/end_time)
                    if key in ['start_time', 'end_time']:
                        # Convert timedelta to HH:MM:SS format
                        total_seconds = int(value.total_seconds())
                        hours = total_seconds // 3600
                        minutes = (total_seconds % 3600) // 60
                        seconds = total_seconds % 60
                        record[key] = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
                    else:
                        # For other timedelta fields (like leave_duration_days), keep as days
                        record[key] = value.days

        return jsonify(records or [])

    except Error as e:
        print(f"Error in get_staff_records: {e}")
        import traceback
        traceback.print_exc()
        
        if connection and connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

# @app.route("/api/staff/<staff_name>/balance", methods=["GET"])
# @role_required('admin')
# def get_staff_balance(staff_name):
#     connection = get_db_connection()
    
#     if not connection:
#         # Fallback to CSV
#         records = df[df["staff_name"].str.lower() == staff_name.lower()]
        
#         if records.empty:
#             return jsonify({"error": "No records found for this staff"}), 404
        
#         earned = records[
#             (records["request_type"].str.contains("Record", case=False, na=False)) &
#             (records["approval_status"] == "Approved")
#         ].copy()

#         claims = records[
#             (records["request_type"].str.contains("Apply", case=False, na=False)) &
#             (records["approval_status"] == "Approved")
#         ].copy()
#     else:
#         try:
#             cursor = connection.cursor(dictionary=True)

#             # Earned (approved extra work)
#             cursor.execute("""
#                 SELECT date_earned, expiry_date, hours_earned
#                 FROM time_off_records
#                 WHERE LOWER(staff_name) = LOWER(%s)
#                   AND request_type = 'Record time off'
#                   AND approval_status = 'Approved'
#                 ORDER BY expiry_date ASC
#             """, (staff_name,))
#             earned = pd.DataFrame(cursor.fetchall())

#             # Claimed (approved time off)
#             cursor.execute("""
#                 SELECT start_date, hours_to_clear_num
#                 FROM time_off_records
#                 WHERE LOWER(staff_name) = LOWER(%s)
#                   AND request_type = 'Apply for time off'
#                   AND approval_status = 'Approved'
#                 ORDER BY start_date ASC
#             """, (staff_name,))
#             claims = pd.DataFrame(cursor.fetchall())

#             cursor.close()
#             connection.close()

#         except Error as e:
#             if connection.is_connected():
#                 connection.close()
#             return jsonify({"error": f"Database query failed: {e}"}), 500
            
#     if earned.empty:
#         return jsonify({
#             "earned_hours": 0,
#             "used_hours": 0,
#             "remaining_hours": 0,
#             "expired_hours": 0,
#             "fifo_breakdown": []
#         })

#     earned["remaining_hours"] = earned["hours_earned"].fillna(0)
#     earned["expiry_date"] = pd.to_datetime(earned["expiry_date"], errors="coerce")

#     used_total = 0
#     results = []
#     today = datetime.now().date()

#     if not claims.empty:
#         for _, claim in claims.iterrows():
#             hours_to_clear = claim["hours_to_clear_num"]
#             claim_date = claim["start_date"]

#             for idx, row in earned.iterrows():
#                 if hours_to_clear <= 0:
#                     break
#                 if pd.notna(row["expiry_date"]) and claim_date > row["expiry_date"]:
#                     continue  # expired
#                 if earned.at[idx, "remaining_hours"] > 0:
#                     deduct = min(earned.at[idx, "remaining_hours"], hours_to_clear)
#                     earned.at[idx, "remaining_hours"] -= deduct
#                     hours_to_clear -= deduct
#                     used_total += deduct
#                     results.append({
#                         "date_earned": str(row["date_earned"]),
#                         "expiry_date": str(row["expiry_date"]),
#                         "hours_deducted": deduct,
#                         "remaining_hours_after": earned.at[idx, "remaining_hours"]
#                     })

#     earned_total = earned["hours_earned"].sum()
#     remaining_total = earned["remaining_hours"].sum()

#     # expired (unused past expiry)
#     expired = earned[
#         (earned["remaining_hours"] > 0) &
#         (earned["expiry_date"].notna()) &
#         (earned["expiry_date"].dt.date < today)
#     ]
#     expired_total = expired["remaining_hours"].sum()

#     # valid (still claimable)
#     claimable_total = remaining_total - expired_total

#     return jsonify({
#         "earned_hours": float(earned_total),
#         "used_hours": float(used_total),
#         "remaining_hours": float(remaining_total),
#         "expired_hours": float(expired_total),
#         "claimable_hours": float(claimable_total),
#         "fifo_breakdown": results
#     })                

# NEW
@app.route("/api/staff/<staff_name>/balance", methods=["GET"])
def get_staff_balance(staff_name):
    connection = get_db_connection()
    
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        cursor = connection.cursor(dictionary=True)

        # Earned (approved extra work)
        cursor.execute("""
            SELECT id, date_earned, expiry_date, hours_earned
            FROM time_off_records
            WHERE LOWER(staff_name) = LOWER(%s)
              AND request_type = 'Record time off'
              AND approval_status = 'Approved'
              AND hours_earned IS NOT NULL
            ORDER BY expiry_date ASC, date_earned ASC, id ASC
        """, (staff_name,))
        earned_rows = cursor.fetchall()

        # ONLY Approved claims
        cursor.execute("""
            SELECT id, start_date, hours_to_clear_num
            FROM time_off_records
            WHERE LOWER(staff_name) = LOWER(%s)
              AND request_type = 'Apply for time off'
              AND approval_status = 'Approved'
              AND hours_to_clear_num IS NOT NULL
            ORDER BY start_date ASC
        """, (staff_name,))
        claims_rows = cursor.fetchall()

        cursor.close()
        connection.close()

        # Convert to DataFrames
        earned = pd.DataFrame(earned_rows) if earned_rows else pd.DataFrame()
        claims = pd.DataFrame(claims_rows) if claims_rows else pd.DataFrame()

    except Error as e:
        if connection and connection.is_connected():
            connection.close()
        print(f"Database error in get_staff_balance: {e}")
        return jsonify({"error": f"Database query failed: {str(e)}"}), 500
            
    if earned.empty:
        # If no earned credits but there are approved claims, all claims are overclaims
        total_approved_claims = float(claims["hours_to_clear_num"].sum()) if not claims.empty else 0.0
        return jsonify({
            "earned_hours": 0.0,
            "used_hours": 0.0,
            "total_approved_claims": round(total_approved_claims, 2),
            "remaining_hours": 0.0,
            "balance": round(-total_approved_claims, 2),
            "expired_hours": 0.0,
            "total_non_expired_hours": 0.0,
            "claimable_hours": 0.0,
            "overclaimed_hours": round(total_approved_claims, 2),
            "fifo_breakdown": []
        })

    # Ensure numeric types and date parsing
    earned["hours_earned"] = pd.to_numeric(earned["hours_earned"], errors='coerce').fillna(0)
    earned["remaining_hours"] = earned["hours_earned"].copy()
    earned["used_hours"] = 0.0
    earned["id"] = earned["id"].astype(int)
    earned["date_earned"] = pd.to_datetime(earned["date_earned"], errors="coerce")
    earned["expiry_date"] = pd.to_datetime(earned["expiry_date"], errors="coerce")

    used_total = 0.0
    total_approved_claims = 0.0  # Track ALL approved claims
    overclaimed_total = 0.0  # Track hours that couldn't be allocated due to expiry
    results = []
    today = datetime.now().date()

    # FIFO allocation: respect expiry dates
    if not claims.empty:
        claims["hours_to_clear_num"] = pd.to_numeric(claims["hours_to_clear_num"], errors='coerce').fillna(0)
        claims["start_date"] = pd.to_datetime(claims["start_date"], errors="coerce")
        
        # Calculate total approved claims
        total_approved_claims = float(claims["hours_to_clear_num"].sum())
        
        for _, claim in claims.iterrows():
            hours_to_clear = float(claim["hours_to_clear_num"])
            claim_date = claim["start_date"]
            
            if pd.isna(claim_date):
                continue
            
            # Try to deduct from earned credits (FIFO order)
            for idx, row in earned.iterrows():
                if hours_to_clear <= 1e-9:
                    break
                
                # KEY: Can only claim if the credit hasn't expired at the time of the claim
                if pd.notna(row["expiry_date"]) and claim_date.date() > row["expiry_date"].date():
                    continue  # This credit expired before the claim - cannot use
                
                if earned.at[idx, "remaining_hours"] > 1e-9:
                    deduct = min(earned.at[idx, "remaining_hours"], hours_to_clear)
                    earned.at[idx, "remaining_hours"] -= deduct
                    earned.at[idx, "used_hours"] += deduct
                    hours_to_clear -= deduct
                    used_total += deduct
                    
                    results.append({
                        "earned_id": int(row["id"]),
                        "date_earned": str(row["date_earned"].date()) if pd.notna(row["date_earned"]) else None,
                        "expiry_date": str(row["expiry_date"].date()) if pd.notna(row["expiry_date"]) else None,
                        "hours_deducted": round(float(deduct), 2),
                        "remaining_hours_after": round(float(earned.at[idx, "remaining_hours"]), 2)
                    })
            
            # If hours_to_clear > 0 after trying all credits, this is an overclaim
            if hours_to_clear > 1e-9:
                overclaimed_total += hours_to_clear

    # Calculate totals
    earned_total = float(earned["hours_earned"].sum())
    remaining_total = float(earned["remaining_hours"].sum())
    
    # Balance = earned - total approved claims (can be negative)
    balance = earned_total - total_approved_claims

    # Expired hours = remaining hours from expired credits
    expired_mask = (
        (earned["expiry_date"].notna()) &
        (earned["expiry_date"].apply(lambda x: x.date() if pd.notna(x) else None) < today)
    )
    expired_remaining = float(earned[expired_mask]["remaining_hours"].sum())

    # Claimable = remaining hours from non-expired credits only (what can be used going forward)
    non_expired_mask = (
        (earned["expiry_date"].isna()) |
        (earned["expiry_date"].apply(lambda x: x.date() if pd.notna(x) else None) >= today)
    )
    claimable_total = float(earned[non_expired_mask]["remaining_hours"].sum())
    total_non_expired_earned = float(earned[non_expired_mask]["hours_earned"].sum())

    return jsonify({
        "earned_hours": round(earned_total, 2),
        "used_hours": round(used_total, 2),  # Hours successfully allocated from earned credits
        "total_approved_claims": round(total_approved_claims, 2),  # ALL approved claims
        "remaining_hours": round(remaining_total, 2),  # Remaining from earned credits
        "balance": round(balance, 2),  # Can be negative!
        "expired_hours": round(expired_remaining, 2),
        "total_non_expired_hours": round(total_non_expired_earned, 2),
        "claimable_hours": round(claimable_total, 2),
        "overclaimed_hours": round(overclaimed_total, 2),
        "fifo_breakdown": results
    })


# @app.route("/api/staff/<staff_id>/extra_work", methods=["POST"])
# @role_required('admin')
# def create_extra_work(staff_id):
#     """Create a new extra work/earned hours entry for a staff member"""

#     last_entry = find_last_entry(staff_id)
#     data = request.get_json()

#     if not data:
#         return jsonify({"error": "No data provided"}), 400

#     # required_fields = ["hours_earned", "date_earned"]
#     required_fields = ["hours_to_clear_num", "start_date"]
#     missing_fields = [field for field in required_fields if field not in data]
#     if missing_fields:
#         return jsonify({"error": f"Missing required fields: {missing_fields}"}), 400

#     connection = get_db_connection()
#     if not connection:
#         return jsonify({"error": "Database connection failed"}), 500

#     try:
#         cursor = connection.cursor()

#         # Default expiry date logic: if none provided, add 3 months from date_earned (or today)
#         date_earned = data.get("date_earned")
#         if date_earned:
#             date_earned_obj = datetime.strptime(date_earned, "%Y-%m-%d").date()
#         else:
#             date_earned_obj = datetime.date.today()

#         expiry_date = data.get("expiry_date")
#         if not expiry_date:
#             expiry_date = (date_earned_obj + datetime.timedelta(days=90)).strftime("%Y-%m-%d")

#         insert_query = """
#             INSERT INTO time_off_records 
#             (title, request_type, staff_name, supervisor_name, supervisor_email, responder_email,
#             hours_earned, date_earned, expiry_date, 
#             leave_description, approval_status, approval_flag, 
#             is_application, created_date, hours_to_clear_num, start_time, end_time)
#             VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
#         """

#         values = (
#             datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
#             "Record time off",
#             staff_id,
#             data.get("supervisor_name", last_entry.get("supervisor_name", "")),
#             data.get("supervisor_email", last_entry.get("supervisor_email", "")),
#             data.get("responder_email", last_entry.get("responder_email", "")),
#             data.get("hours_earned"),
#             date_earned_obj.strftime("%Y-%m-%d"),
#             expiry_date,
#             data.get("leave_description", ""),
#             "Pending",
#             2,
#             0,
#             datetime.datetime.now(),
#             None,
#             data.get("start_time"),
#             data.get("end_time")
#         )

#         cursor.execute(insert_query, values)
#         connection.commit()
#         new_id = cursor.lastrowid
#         cursor.close()
#         connection.close()

#         return jsonify({
#             "message": "Extra work entry created successfully",
#             "id": new_id,
#             "expiry_date": expiry_date  # optional — useful for frontend feedback
#         }), 201

#     except Error as e:
#         connection.close()
#         return jsonify({"error": f"Failed to create entry: {str(e)}"}), 500

@app.route("/api/staff/<staff_id>/extra_work", methods=["POST"])
def create_extra_work(staff_id):
    """Create a new extra work/earned hours entry for a staff member"""

    last_entry = find_last_entry(staff_id)
    data = request.get_json(force = True)

    # 🔹 Add debug here
    print("DEBUG: Raw JSON received:", request.get_data()[:500])  # optional, first 500 chars
    print("DEBUG: Keys received:", list(data.keys()) if data else "No data")
    print("DEBUG: attachment_name =", data.get("attachment_name"))
    print("DEBUG: attachment_content length =", len(data.get("attachment_content") or ""))

    if not data:
        return jsonify({"error": "No data provided"}), 400

    # FIX: Use the correct required fields for extra work
    required_fields = ["hours_earned", "date_earned"]
    missing_fields = [field for field in required_fields if field not in data]
    if missing_fields:
        return jsonify({"error": f"Missing required fields: {missing_fields}"}), 400

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        # cursor = connection.cursor()
        cursor = connection.cursor(dictionary=True)
        
        # # Calculate expiry date (3 months from date_earned)
        # date_earned_str = data.get("date_earned")
        # expiry_date = None
        # if date_earned_str:
        #     try:
        #         date_earned_dt = datetime.strptime(date_earned_str, "%Y-%m-%d")
        #         expiry_date = (date_earned_dt + datetime.timedelta(days=90)).strftime("%Y-%m-%d")
        #         print(f"DEBUG: Calculated expiry_date = {expiry_date}")
        #     except Exception as e:
        #         print(f"ERROR calculating expiry: {e}")
        # date_earned_str = data.get("date_earned")
        # expiry_date = None
        # if date_earned_str:
        #     try:
        #         date_earned_dt = datetime.strptime(date_earned_str, "%Y-%m-%d")
        #         expiry_months = get_admin_config_value('expiry_months')
        #         print(f"DEBUG: expiry_months from config = {expiry_months}")
        #         expiry_date = (date_earned_dt + timedelta(days=days_to_expire)).strftime("%Y-%m-%d")
        #         print(f"DEBUG: Calculated expiry_date = {expiry_date}")
        #     except Exception as e:
        #         print(f"ERROR calculating expiry: {e}")
        # 1️⃣ Check for existing overlapping entry


        # 1️⃣ Check for overlapping entry
        # overlap_query = """
        #     SELECT COUNT(*) AS count
        #     FROM time_off_records
        #     WHERE staff_name = %s
        #       AND date_earned = %s
        #       AND start_time < %s
        #       AND end_time > %s
        # """
        # cursor.execute(
        #     overlap_query,
        #     (
        #         staff_id,
        #         data["date_earned"],
        #         data["end_time"],  # new entry's end
        #         data["start_time"]  # new entry's start
        #     )
        # )
        # if cursor.fetchone()["count"] > 0:
        #     cursor.close()
        #     connection.close()
        #     return jsonify({"ok": False, "error": "An entry already exists for this date/time"}), 400
# 1️⃣ Check for overlapping entry on the same date
        overlap_query = """
            SELECT COUNT(*) AS count
            FROM time_off_records
            WHERE staff_name = %s
            AND date_earned = %s
            AND (
                    (start_time < %s AND end_time > %s)  -- overlap condition
                )
        """
        cursor.execute(
            overlap_query,
            (
                staff_id,
                data["date_earned"],
                data["end_time"],   # new entry’s end time
                data["start_time"]  # new entry’s start time
            )
        )
        result = cursor.fetchone()
        existing_count = result[0] if result and isinstance(result, tuple) else result.get("count", 0)

        if existing_count > 0:
            cursor.close()
            connection.close()
            return jsonify({"ok": False, "error": "You already have an overlapping extra work entry on this date."}), 400


        date_earned_str = data.get("date_earned")
        expiry_date = None
        if date_earned_str:
            try:
                date_earned_dt = datetime.strptime(date_earned_str, "%Y-%m-%d")
                
                # Get months from config table in DB
                expiry_months = get_admin_config_value('expiry_months')  # should return an int
                
                # Add months properly
                expiry_dt = date_earned_dt + relativedelta(months=int(expiry_months))
                expiry_date = expiry_dt.strftime("%Y-%m-%d")
                print(f"DEBUG: Calculated expiry_date = {expiry_date} (months={expiry_months})")
            except Exception as e:
                print(f"ERROR calculating expiry: {e}")


         
        # Convert time strings to proper format for MySQL - DO THIS BEFORE values tuple
        start_time = data.get("start_time")
        end_time = data.get("end_time")

        if start_time:
            try:
                start_time = datetime.strptime(start_time, "%H:%M:%S").time()
            except Exception as e:
                print(f"ERROR parsing start_time: {e}")
                start_time = None

        if end_time:
            try:
                end_time = datetime.strptime(end_time, "%H:%M:%S").time()
            except Exception as e:
                print(f"ERROR parsing end_time: {e}")
                end_time = None

        cursor = connection.cursor()

        insert_query = """
            INSERT INTO time_off_records 
            (title, request_type, staff_name, supervisor_name, supervisor_email, responder_email,
            hours_earned, date_earned, expiry_date, 
            leave_description, approval_status, approval_flag, 
            is_application, created_date, start_time, end_time, attachment_name, attachment_content)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        attachment_content = data.get("attachment_content")
        if attachment_content:
            try:
                attachment_content = base64.b64decode(attachment_content)
            except Exception as e:
                print(f"ERROR decoding attachment_content: {e}")
                attachment_content = None
        else:
            attachment_content = None

        values = (
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Record time off",
            staff_id,
            data.get("supervisor_name", last_entry.get("supervisor_name", "")),
            data.get("supervisor_email", last_entry.get("supervisor_email", "")),
            data.get("responder_email", last_entry.get("responder_email", "")),
            data.get("hours_earned"),
            data.get("date_earned"),
            # data.get("expiry_date"),
            expiry_date, 
            data.get("leave_description", ""),
            "Pending",
            2,
            0,
            datetime.now(),
            start_time,
            end_time,
            data.get("attachment_name"),
            attachment_content
        )

        cursor.execute(insert_query, values)
        
        connection.commit()

        new_id = cursor.lastrowid

        cursor.close()
        connection.close()

        return jsonify({
            "message": "Extra work entry created successfully",
            "id": new_id
        }), 201

    except Exception as e:
        print(f"\n!!! ERROR in create_extra_work: {e}")
        import traceback
        traceback.print_exc()
        print("!!!\n")
        
        if connection:
            connection.close()
        return jsonify({"error": f"Failed to create entry: {str(e)}"}), 500

# check which days are fully booked
@app.route("/api/calendar/capacity", methods=["GET"])
def get_calendar_capacity():
    """
    Returns dates that are at or near capacity.
    Query params: start_date, end_date (optional, defaults to 3 months from today)
    """
    start_date = request.args.get("start_date", datetime.now().strftime("%Y-%m-%d"))
    end_date = request.args.get("end_date", 
                                (datetime.now() + timedelta(days=90)).strftime("%Y-%m-%d"))
    
    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        cursor = connection.cursor(dictionary=True)
        
        # Use hardcoded max capacity for now (can make configurable later)
        # max_capacity = 2  # Maximum 2 staff per day
        max_capacity = get_admin_config_value('max_staff_day')
        # Count requests per day
        query = """
            SELECT 
                start_date,
                COUNT(*) as request_count
            FROM time_off_records
            WHERE start_date BETWEEN %s AND %s
              AND approval_status IN ('Pending', 'Approved')
              AND request_type = 'Apply for time off'
            GROUP BY start_date
            HAVING request_count >= %s
        """
        cursor.execute(query, (start_date, end_date, max_capacity))
        fully_booked_dates = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        # Format dates as strings
        booked_dates_list = []
        for row in fully_booked_dates:
            if row["start_date"]:
                date_str = row["start_date"].strftime("%Y-%m-%d") if hasattr(row["start_date"], 'strftime') else str(row["start_date"])
                booked_dates_list.append(date_str)
        
        return jsonify({
            "max_capacity": max_capacity,
            "fully_booked_dates": booked_dates_list
        })
        
    except Error as e:
        print(f"Error in get_calendar_capacity: {e}")
        import traceback
        traceback.print_exc()
        
        if connection and connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500


# @app.route("/api/staff/<staff_id>/time_off", methods=["POST"])
# @role_required('admin')
# def create_time_off(staff_id):
#     last_entry = find_last_entry(staff_id)
#     data = request.get_json()

#     if not data:
#         return jsonify({"error": "No data provided"}), 400

#     required_fields = ["hours_to_clear_num", "date_to_clear"]
#     missing_fields = [field for field in required_fields if field not in data]
#     if missing_fields:
#         return jsonify({"error": f"Missing required fields: {missing_fields}"}), 400

#     connection = get_db_connection()
#     if not connection:
#         return jsonify({"error": "Database connection failed"}), 500

#     try:
#         cursor = connection.cursor()

#         hours_str = data.get("hours_to_clear", "").lower()
#         if hours_str == "full day":
#             hours_to_clear_num = 8
#         elif "am" in hours_str or "pm" in hours_str:
#             hours_to_clear_num = 4
#         else:
#             hours_to_clear_num = int(str(data.get("hours_to_clear_num", "0")).replace(" Hours", ""))

#         start_date = data.get("start_date", "")
#         end_date = data.get("end_date", "")
#         leave_duration_days = None
#         if start_date and end_date:
#             leave_duration_days = (
#                 datetime.datetime.strptime(end_date, "%Y-%m-%d").date() -
#                 datetime.datetime.strptime(start_date, "%Y-%m-%d").date()
#             ).days

#         balance_after_claim = -hours_to_clear_num

#         # Daily capacity check
#         MAX_DAILY_TIME_OFF = 2  

#         if start_date:
#             cursor.execute("""
#                 SELECT COUNT(*) AS count
#                 FROM time_off_records
#                 WHERE start_date = %s
#                   AND approval_status IN ('Pending', 'Approved')
#             """, (start_date,))
#             result = cursor.fetchone()

#             if result and result["count"] >= MAX_DAILY_TIME_OFF:
#                 cursor.close()
#                 connection.close()
#                 return jsonify({
#                     "error": f"Time-off limit reached for {start_date}. "
#                              f"Maximum {MAX_DAILY_TIME_OFF} requests allowed per day."
#                 }), 400

#         insert_query = """
#             INSERT INTO time_off_records 
#             (title, request_type, hours_to_clear, staff_name, supervisor_name, supervisor_email, responder_email,
#             hours_earned, date_earned, expiry_date, 
#             leave_description, approval_status, approval_flag, 
#             is_application, created_date, hours_to_clear_num, start_date, end_date, leave_duration_days, balance_after_claim,
#             start_time, end_time)
#             VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
#         """


#         values = (
#             datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
#             "Apply for time off",
#             data.get("hours_to_clear"),
#             staff_id,
#             data.get("supervisor_name", last_entry.get("supervisor_name", "")),
#             data.get("supervisor_email", last_entry.get("supervisor_email", "")),
#             data.get("responder_email", last_entry.get("responder_email", "")),
#             None,
#             None,
#             None,
#             None,
#             "Pending",
#             2,
#             1,
#             datetime.datetime.now(),
#             hours_to_clear_num,
#             start_date,
#             end_date,
#             leave_duration_days,
#             balance_after_claim,
#             data.get("start_time"),
#             data.get("end_time")
#         )

#         cursor.execute(insert_query, values)
#         connection.commit()

#         new_id = cursor.lastrowid

#         cursor.close()
#         connection.close()

#         return jsonify({
#             "message": "Time off entry created successfully",
#             "id": new_id
#         }), 201

#     except Error as e:
#         connection.close()
#         return jsonify({"error": f"Failed to create entry: {str(e)}"}), 500

# NEW
@app.route("/api/staff/<staff_id>/time_off", methods=["POST"])
def create_time_off(staff_id):
    print(f"\n=== DEBUG: create_time_off called for staff_id={staff_id} ===")
    
    try:
        last_entry = find_last_entry(staff_id)
    except Exception as e:
        print(f"ERROR in find_last_entry: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to find last entry: {str(e)}"}), 500
    
    try:
        data = request.get_json()
    except Exception as e:
        print(f"ERROR parsing JSON: {e}")
        return jsonify({"error": "Invalid JSON"}), 400

    if not data:
        return jsonify({"error": "No data provided"}), 400

    required_fields = ["hours_to_clear_num", "date_to_clear"]
    missing_fields = [field for field in required_fields if field not in data]
    if missing_fields:
        print(f"ERROR: Missing fields: {missing_fields}")
        return jsonify({"error": f"Missing required fields: {missing_fields}"}), 400

    connection = get_db_connection()
    if not connection:
        print("ERROR: Database connection failed")
        return jsonify({"error": "Database connection failed"}), 500

    try:
        hours_str = data.get("hours_to_clear", "").lower()
        if hours_str == "full day":
            hours_to_clear_num = 8
        elif "am" in hours_str or "pm" in hours_str:
            hours_to_clear_num = 4
        else:
            hours_to_clear_num = float(str(data.get("hours_to_clear_num", "0")).replace(" Hours", ""))

        start_date = data.get("start_date", "")
        end_date = data.get("end_date", "")
        leave_duration_days = None
        
        if start_date and end_date:
            try:
                start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
                end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
                leave_duration_days = (end_dt - start_dt).days
            except Exception as e:
                print(f"ERROR calculating leave_duration_days: {e}")

        balance_after_claim = -hours_to_clear_num

        # Daily capacity check
        MAX_DAILY_TIME_OFF = 2  

        if start_date:
            cursor = connection.cursor(dictionary=True)
            cursor.execute("""
                SELECT COUNT(*) AS count
                FROM time_off_records
                WHERE start_date = %s
                  AND approval_status IN ('Pending', 'Approved')
            """, (start_date,))
            result = cursor.fetchone()
            cursor.close()

            count_val = result.get("count", 0) if result else 0
            
            if count_val >= MAX_DAILY_TIME_OFF:
                connection.close()
                print(f"ERROR: Daily limit reached for {start_date}")
                return jsonify({
                    "error": f"Time-off limit reached for {start_date}. "
                             f"Maximum {MAX_DAILY_TIME_OFF} requests allowed per day."
                }), 400

        # Convert time strings to proper format for MySQL - DO THIS FIRST
        start_time = data.get("start_time")
        end_time = data.get("end_time")

        if start_time:
            try:
                start_time = datetime.strptime(start_time, "%H:%M:%S").time()
            except Exception as e:
                print(f"ERROR parsing start_time: {e}")
                start_time = None

        if end_time:
            try:
                end_time = datetime.strptime(end_time, "%H:%M:%S").time()
            except Exception as e:
                print(f"ERROR parsing end_time: {e}")
                end_time = None

        cursor = connection.cursor()
        
        insert_query = """
            INSERT INTO time_off_records 
            (title, request_type, hours_to_clear, staff_name, supervisor_name, supervisor_email, responder_email,
            hours_earned, date_earned, expiry_date, 
            leave_description, approval_status, approval_flag, 
            is_application, created_date, hours_to_clear_num, start_date, end_date, leave_duration_days, balance_after_claim,
            start_time, end_time)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),  # title
            "Apply for time off",  # request_type
            data.get("hours_to_clear"),  # hours_to_clear
            staff_id,  # staff_name
            data.get("supervisor_name", last_entry.get("supervisor_name", "") if last_entry else ""),  # supervisor_name
            data.get("supervisor_email", last_entry.get("supervisor_email", "") if last_entry else ""),  # supervisor_email
            data.get("responder_email", last_entry.get("responder_email", "") if last_entry else ""),  # responder_email
            None,  # hours_earned
            None,  # date_earned
            None,  # expiry_date
            data.get("leave_description", ""),  # leave_description
            "Pending",  # approval_status
            2,  # approval_flag
            1,  # is_application
            datetime.now(),  # created_date
            hours_to_clear_num,  # hours_to_clear_num
            start_date,  # start_date
            end_date,  # end_date
            leave_duration_days,  # leave_duration_days
            balance_after_claim,  # balance_after_claim
            start_time,
            end_time
        )
       
        cursor.execute(insert_query, values)
        
        connection.commit()

        new_id = cursor.lastrowid
        
        cursor.close()
        connection.close()

        return jsonify({
            "message": "Time off entry created successfully",
            "id": new_id
        }), 201

    except Exception as e:
        print(f"\n!!! ERROR in create_time_off: {e}")
        import traceback
        traceback.print_exc()
        print("!!!\n")
        
        if connection:
            connection.close()
        return jsonify({"error": f"Failed to create entry: {str(e)}"}), 500

# NEW
@app.route("/api/records/<int:record_id>/cancel", methods=["PATCH"])
def cancel_pending_request_by_id(record_id):
    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        cursor = connection.cursor(dictionary=True)
        
        # Check if record exists and is pending
        cursor.execute("""
            SELECT approval_status 
            FROM time_off_records
            WHERE id = %s
        """, (record_id,))
        
        record = cursor.fetchone()
        if not record:
            return jsonify({"error": "Record not found"}), 404
        
        if record["approval_status"].lower() != "pending":
            return jsonify({"error": "Only pending requests can be cancelled"}), 400
        
        # Update to cancelled
        cursor.execute("""
            UPDATE time_off_records
            SET approval_status = 'Cancelled'
            WHERE id = %s AND approval_status = 'Pending'
        """, (record_id,))
        
        connection.commit()
        return jsonify({"message": f"Cancelled record {record_id}"}), 200
        
    except Error as e:
        return jsonify({"error": f"Failed to cancel: {e}"}), 500
    finally:
        if connection.is_connected():
            connection.close() 

# ----------------- Staff endpoints -----------------
# @app.route("/api/staff/notifications/<staff_name>", methods=["GET"])
# def get_notifications(staff_name):
#     conn = get_db_connection()
#     cursor = conn.cursor(dictionary=True)
#     cursor.execute(
#         "SELECT * FROM notifications WHERE staff_name = %s ORDER BY created_at DESC",
#         (staff_name,)
#     )
#     notifications = cursor.fetchall()
#     cursor.close()
#     conn.close()
#     return jsonify(notifications)
#NEW
@app.route("/api/staff/<staff_name>/notifications", methods=["GET"])
def get_staff_notifications(staff_name):
    """Retrieve supervisor actions for this staff (as notifications)."""
    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("""
            SELECT 
                id,
                record_id,
                supervisor_name,
                action_type,
                action_reason,
                action_timestamp
            FROM supervisor_action_history
            WHERE staff_name = %s
            ORDER BY action_timestamp DESC
        """, (staff_name,))
        actions = cursor.fetchall()
        cursor.close()
        connection.close()

        # Convert into a "notification-like" format for the frontend
        notifications = []
        for a in actions:
            message = f"Your request #{a['record_id']} was **{a['action_type']}** by {a['supervisor_name']}."
            if a.get("action_reason"):
                message += f" _(Reason: {a['action_reason']})_"
            notifications.append({
                "id": a["id"],
                "message": message,
                "created_at": a["action_timestamp"]
            })

        return jsonify(notifications), 200

    except Exception as e:
        print(f"[ERROR] get_staff_notifications: {e}")
        if connection:
            connection.close()
        return jsonify({"error": str(e)}), 500
# -------------------------------------------------------

# @app.route("/api/supervisor/approve/<int:record_id>", methods=["POST"])
# def approve_request(record_id):
#     """Approve time-off or extra-work request"""
#     data = request.get_json() or {}
#     supervisor_name = data.get("supervisor_name", "")
#     reason = data.get("reason", None)

#     connection = get_db_connection()
#     if not connection:
#         return jsonify({"error": "Database connection failed"}), 500

#     try:
#         cursor = connection.cursor(dictionary=True)

#         # confirm existence
#         cursor.execute("SELECT staff_name, approval_status FROM time_off_records WHERE id = %s", (record_id,))
#         record = cursor.fetchone()

#         if not record:
#             return jsonify({"error": "Record not found"}), 404
#         if record["approval_status"] == "Approved":
#             return jsonify({"message": "Already approved"}), 200

#         # update approval status
#         cursor.execute("""
#             UPDATE time_off_records
#             SET approval_status = 'Approved',
#                 approval_flag = 1
#             WHERE id = %s
#         """, (record_id,))
#         connection.commit()

#         # log supervisor action
#         log_supervisor_action(record_id, supervisor_name, record["staff_name"], "Approved", reason)

#         cursor.close()
#         connection.close()
#         return jsonify({"message": f"Record {record_id} approved successfully"}), 200

#     except Error as e:
#         connection.close()
#         return jsonify({"error": str(e)}), 500

#NEW - TO FETCH RECORDS FROM STAFF VIEW, NOT SURE IF NEED TO CHANGE
@app.route("/api/staff/<staff_id>/records", methods=["GET"])
def get_extra_work_records(staff_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM time_off_records WHERE staff_name=%s ORDER BY date_earned DESC", (staff_id,))
    records = cursor.fetchall()
    cursor.close()
    conn.close()
    return jsonify(records)

#NEW, to fetch approval status for staff timeoff and extra work requests
@app.route("/api/timeoff/staff/<int:staff_id>", methods=["GET"])
def get_staff_timeoff(staff_id):
    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("""
            SELECT id, title, request_type, approval_status, start_date, end_date
            FROM time_off_records
            WHERE staff_id = %s
            ORDER BY created_date DESC
        """, (staff_id,))
        records = cursor.fetchall()
        cursor.close()
        connection.close()
        return jsonify(records), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ------ supervisor endpoints ------
def _jsonify_rows(rows):
    out = []
    for r in rows:
        d = dict(r)
        # make dates serializable
        for k, v in d.items():
            if isinstance(v, (date, datetime)):
                d[k] = v.isoformat()
        out.append(d)
    return out

def _get_max_capacity(conn) -> int: #NEW
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT setting_value FROM global_settings WHERE setting_key='max_staff_day'")
    row = cur.fetchone()
    cur.close()
    try:
        return int(row["setting_value"]) if row and row["setting_value"] is not None else 3
    except Exception:
        return 3

def _daterange(d0: date, d1: date): #NEW
    cur = d0
    while cur <= d1:
        yield cur
        cur += timedelta(days=1)

'''
@app.route("/api/supervisor/approve/<int:record_id>", methods=["POST"])
def approve_request(record_id):
"""Approve time-off or extra-work request"""
data = request.get_json() or {}
supervisor_name = data.get("supervisor_name", "")
reason = data.get("reason", None)

connection = get_db_connection()
if not connection:
    return jsonify({"error": "Database connection failed"}), 500

try:
    cursor = connection.cursor(dictionary=True)

    # confirm existence
    cursor.execute("SELECT staff_name, approval_status FROM time_off_records WHERE id = %s", (record_id,))
    record = cursor.fetchone()

    if not record:
        return jsonify({"error": "Record not found"}), 404
    if record["approval_status"] == "Approved":
        return jsonify({"message": "Already approved"}), 200
    cap = _get_max_capacity(conn)
    days_blocked = []

    # Check each day; lock overlapping approved rows to avoid races
    for d in _daterange(s, e):
        # Lock all approved rows that overlap this day (so competing approvals serialize)
        cur.execute("""
            SELECT id
            FROM time_off_records
            WHERE approval_status = 'Approved'
              AND request_type = 'Apply for time off'
              AND start_date <= %s
              AND end_date   >= %s
            FOR UPDATE
        """, (d, d))
        approved_rows = cur.fetchall()
        current_count = len(approved_rows)

        if current_count >= cap:
            days_blocked.append(d.isoformat())

    if days_blocked:
        cur.close()
        conn.rollback()
        return jsonify({
            "error": "Daily capacity reached on one or more dates.",
            "days_blocked": days_blocked,
            "capacity": cap
        }), 409

    # update approval status
    cursor.execute("""
        UPDATE time_off_records
        SET approval_status = 'Approved',
            approval_flag = 1,
            supervisor_name = %s,
            supervisor_email = %s
        WHERE id = %s
    """, (supervisor_name, supervisor_email, record_id))
    connection.commit()

    # log supervisor action
    log_supervisor_action(
        record_id=record_id,
        supervisor_name=supervisor_name,
        staff_name=staff_name,
        action_type="Approved",
        reason=reason
    )
    connection.commit()
##        # create notification for staff NEWLY ADDED
##        create_notification(
##            staff_name=record["staff_name"],
##            message=f"Your request #{record_id} has been approved by {supervisor_name}.")

    cursor.close()
    connection.close()
    return jsonify({"message": f"Record {record_id} approved successfully"}), 200

except Error as e:
    connection.close()

try:
    # create notification for staff NEWLY ADDED
    create_notification(
        staff_name=record["staff_name"],
        message=f"Your request #{record_id} has been approved by {supervisor_name}.")
except Exception as e:
    # If notifications table is absent, don't crash
    print(f"[WARN] create_notification failed for {record_id}: {e}")
    return jsonify({"error": str(e)}), 500


# @app.route("/api/supervisor/reject/<int:record_id>", methods=["POST"])
# def reject_request(record_id):
#     """Reject time-off or extra-work request"""
#     data = request.get_json() or {}
#     supervisor_name = data.get("supervisor_name", "")
#     reason = data.get("reason", None)

#     connection = get_db_connection()
#     if not connection:
#         return jsonify({"error": "Database connection failed"}), 500

#     try:
#         cursor = connection.cursor(dictionary=True)

#         # confirm existence
#         cursor.execute("SELECT staff_name, approval_status FROM time_off_records WHERE id = %s", (record_id,))
#         record = cursor.fetchone()

#         if not record:
#             return jsonify({"error": "Record not found"}), 404
#         if record["approval_status"] == "Rejected":
#             return jsonify({"message": "Already rejected"}), 200

#         # update approval status
#         cursor.execute("""
#             UPDATE time_off_records
#             SET approval_status = 'Rejected',
#                 approval_flag = 0
#             WHERE id = %s
#         """, (record_id,))
#         connection.commit()

#         # log supervisor action
#         log_supervisor_action(record_id, supervisor_name, record["staff_name"], "Rejected", reason)

#         cursor.close()
#         connection.close()
#         return jsonify({"message": f"Record {record_id} rejected successfully"}), 200

#     except Error as e:
#         connection.close()
#         return jsonify({"error": str(e)}), 500

##@app.route("/api/supervisor/reject/<int:record_id>", methods=["POST"])
##def reject_request(record_id):
##    """Reject time-off or extra-work request"""
##    data = request.get_json() or {}
##    supervisor_name = data.get("supervisor_name", "")
##    reason = data.get("reason", None)
##
##    connection = get_db_connection()
##    if not connection:
##        return jsonify({"error": "Database connection failed"}), 500
##
##    try:
##        cursor = connection.cursor(dictionary=True)
##
##        # confirm existence
##        cursor.execute("SELECT staff_name, approval_status FROM time_off_records WHERE id = %s", (record_id,))
##        record = cursor.fetchone()
##
##        if not record:
##            return jsonify({"error": "Record not found"}), 404
##        if record["approval_status"] == "Rejected":
##            return jsonify({"message": "Already rejected"}), 200
##
##        # update approval status
##        cursor.execute("""
##            UPDATE time_off_records
##            SET approval_status = 'Rejected',
##                approval_flag = 0
##            WHERE id = %s
##        """, (record_id,))
##        connection.commit()
##
##        # log supervisor action
##        log_supervisor_action(record_id, supervisor_name, record["staff_name"], "Rejected", reason)
##
##        # create notification for staff
##        create_notification(
##            staff_name=record["staff_name"],
##            message=f"Your request #{record_id} has been rejected by {supervisor_name}."
##        )
##
##        cursor.close()
##        connection.close()
##        return jsonify({"message": f"Record {record_id} rejected successfully"}), 200
##
##    except Error as e:
##        connection.close()
##        return jsonify({"error": str(e)}), 500

#NEW
@app.route("/api/supervisor/reject/<int:record_id>", methods=["POST"])
def reject_request(record_id: int):
"""Reject time-off or extra-work request"""
data = request.get_json(silent=True) or {}
supervisor_name = (data.get("supervisor_name") or "").strip()
reason = (data.get("reason") or "").strip()

conn = get_db_connection()
if not conn:
    return jsonify({"error": "Database connection failed"}), 500

cursor = None
try:
    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        "SELECT staff_name, approval_status FROM time_off_records WHERE id = %s",
        (record_id,)
    )
    rec = cursor.fetchone()

    if not rec:
        print(f"Record {record_id} not found")
        return jsonify({"error": "Record not found"}), 404

    if str(rec["approval_status"]).lower() == "rejected":
        print(f"Record {record_id} already rejected")
        return jsonify({"message": "Already rejected"}), 200

    # 2. Update approval status
    cursor.execute("""
        UPDATE time_off_records
        SET approval_status = 'Rejected',
            approval_flag = 0,
            supervisor_name = %s,
            supervisor_email = %s
        WHERE id = %s
    """, (supervisor_name, supervisor_email, record_id))
    conn.commit()
    print(f"Record {record_id} marked as Rejected")

    # 3. Log supervisor action (won’t crash if missing)
    try:
        log_supervisor_action(
            record_id=record_id,
            supervisor_name=supervisor_name,
            staff_name=staff_name,
            action_type="Rejected",
            reason=reason
        )
        conn.commit()
        print(f"🪶 Logged supervisor action for record {record_id}")
    except Exception as e:
        print(f"log_supervisor_action failed: {e}")

    # 4. Notification — disable or wrap safely
    try:
        # create_notification(rec["staff_name"], f"Your request #{record_id} was rejected by {supervisor_name}.")
        pass
    except Exception as e:
        print(f"create_notification failed: {e}")

    return jsonify({
        "message": f"Record {record_id} rejected successfully",
        "record_id": record_id,
        "status": "Rejected"
    }), 200

except Error as e:
    print(f"Database error rejecting record {record_id}: {e}")
    return jsonify({"error": str(e)}), 500

except Exception as e:
    print(f"Unexpected error rejecting record {record_id}: {e}")
    return jsonify({"error": "Internal server error"}), 500

finally:
    if cursor:
        cursor.close()
    conn.close()

@app.route("/api/supervisor/auto_reject", methods=["POST"])
def auto_reject_pending_requests():
"""
Automatically reject requests that are pending for more than 7 days.
Marks as 'Auto Rejected' and log action.
"""
connection = get_db_connection()
if not connection:
    return jsonify({"error": "Database connection failed"}), 500

try:
    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT id, staff_name, approval_status, created_date
        FROM time_off_records
        WHERE approval_status = 'Pending'
          AND created_date < DATE_SUB(NOW(), INTERVAL 7 DAY)
    """
    cursor.execute(query)
    old_pending = cursor.fetchall()

    if not old_pending:
        cursor.close()
        connection.close()
        return jsonify({"message": "No pending records older than 7 days."}), 200

    # Update all those records to Auto Rejected
    cursor.execute("""
        UPDATE time_off_records
        SET approval_status = 'Auto Rejected', approval_flag = 0
        WHERE approval_status = 'Pending'
          AND created_date < DATE_SUB(NOW(), INTERVAL 7 DAY)
    """)
    connection.commit()

    # Log actions
    for record in old_pending:
        log_supervisor_action(
            record_id=record["id"],
            supervisor_name="System Auto",
            staff_name=record["staff_name"],
            action_type="Auto Rejected",
            reason="Pending >7 days"
        )

    cursor.close()
    connection.close()
    return jsonify({"message": f"{len(old_pending)} requests auto-rejected."}), 200

except Error as e:
    connection.close()
    return jsonify({"error": str(e)}), 500
    
@app.route("/api/supervisor/auto_extend", methods=["POST"])
def auto_extend_expiring_records():
    """
    Automatically extend expiry date by +7 days for earned hours expiring within a week.
    Keeps requests in Pending state.
    """
    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT id, staff_name, expiry_date
            FROM time_off_records
            WHERE request_type = 'Record time off'
              AND approval_status = 'Pending'
              AND expiry_date IS NOT NULL
              AND expiry_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 7 DAY)
        """
        cursor.execute(query)
        to_extend = cursor.fetchall()

        if not to_extend:
            cursor.close()
            connection.close()
            return jsonify({"message": "No expiring records found."}), 200

        updated_count = 0

        for record in to_extend:
            old_expiry = record["expiry_date"]
            new_expiry = old_expiry + datetime.timedelta(days=7)

            # Update expiry date
            cursor.execute("""
                UPDATE time_off_records
                SET expiry_date = %s
                WHERE id = %s
            """, (new_expiry, record["id"]))
            connection.commit()

            # Log the change
            log_supervisor_action(
                record_id=record["id"],
                supervisor_name="System Auto",
                staff_name=record["staff_name"],
                action_type="Auto Extended",
                reason="Expiry extended by 7 days",
                old_expiry_date=old_expiry,
                new_expiry_date=new_expiry
            )
            updated_count += 1

        cursor.close()
        connection.close()
        return jsonify({"message": f"{updated_count} records auto-extended."}), 200

    except Error as e:
        connection.close()
        return jsonify({"error": str(e)}), 500
    
##@app.route("/api/supervisor/fullview", methods=["GET"])
##def api_supervisor_fullview():
##    """
##    All records visible to THIS supervisor, with optional filters/sort.
##    Returns used/earned hours and attachment metadata for the Pending view.
##    """
##    supervisor_name = session.get("username")
##    if not supervisor_name:
##        return jsonify({"error": "Not authenticated"}), 401
##
##    status  = (request.args.get("status") or "").strip()
##    staff   = (request.args.get("staff") or "").strip()
##    sort_by = (request.args.get("sort_by") or "expiry_date").strip().lower()
##    order   = "DESC" if (request.args.get("order", "asc").lower() == "desc") else "ASC"
##
##    sort_map = {
##        "created": "created_date", "created_date": "created_date",
##        "from": "start_date", "to": "end_date",
##        "expiry": "expiry_date", "expiry_date": "expiry_date",
##        "id": "id", "employee": "staff_name", "staff_name": "staff_name"
##    }
##    sort_col = sort_map.get(sort_by, "expiry_date")
##
##    conn = get_db_connection()
##    if not conn:
##        return jsonify({"error": "Database connection failed"}), 500
##
##    try:
##        cur = conn.cursor(dictionary=True)
##        where = ["supervisor_name = %s"]
##        params = [supervisor_name]
##        if status:
##            where.append("approval_status = %s"); params.append(status)
##        if staff:
##            where.append("LOWER(staff_name) = LOWER(%s)"); params.append(staff)
##
##        sql = f"""
##            SELECT
##                id,
##                staff_name,
##                supervisor_name,
##                request_type,
##                approval_status,
##                created_date,
##                start_date,
##                end_date,
##                start_time,
##                end_time,
##                expiry_date,
##                hours_earned,
##                hours_to_clear_num,
##                -- derived hours for UI
##                CASE WHEN COALESCE(is_application, 0) = 1
##                     THEN ABS(COALESCE(hours_to_clear_num, 0))
##                     ELSE NULL
##                END AS used_hours,
##                CASE WHEN COALESCE(is_application, 0) = 0
##                     THEN COALESCE(hours_earned, 0)
##                     ELSE NULL
##                END AS earned_hours,
##                leave_description,
##                attachment_name,
##                CASE
##                    WHEN attachment_content IS NULL OR attachment_content = '' THEN 0
##                    ELSE 1
##                END AS has_attachment
##            FROM time_off_records
##            WHERE {" AND ".join(where)}
##            ORDER BY {sort_col} {order}
##        """
##        cur.execute(sql, params)
##        rows = cur.fetchall()
##        cur.close(); conn.close()
##
##        # Normalize types for safe JSON
##        def _coerce(r):
##            for k in ("created_date","start_date","end_date","expiry_date"):
##                if k in r and r[k] is not None and hasattr(r[k], "isoformat"):
##                    r[k] = r[k].isoformat()
##            for k in ("hours_earned","hours_to_clear_num","used_hours","earned_hours"):
##                if k in r and r[k] is not None:
##                    r[k] = float(r[k])
##            r["has_attachment"] = bool(r.get("has_attachment", 0))
##            return r
##
##        return jsonify([_coerce(dict(x)) for x in rows])
##
##    except Exception as e:
##        try:
##            if conn and conn.is_connected(): conn.close()
##        except Exception:
##            pass
##        return jsonify({"error": str(e)}), 500
'''

# --- helpers (optional) -------------------------------------------------
def _get_max_capacity(conn=None) -> int:
    """
    Return max staff per day. If you already have this elsewhere, keep your version.
    Accepts optional conn to re-use transaction; opens its own if None.
    """
    opened_here = False
    if conn is None:
        conn = get_db_connection()
        opened_here = True
        if not conn:
            return 3  # sensible fallback

    try:
        cur = conn.cursor(dictionary=True)
        # Prefer existing table/logic you already use. Fallback to 3 if not found.
        cur.execute("SELECT setting_value FROM global_settings WHERE setting_key = 'max_staff_day'")
        row = cur.fetchone()
        try:
            val = int(row["setting_value"]) if row and row["setting_value"] is not None else 3
        except Exception:
            val = 3
        cur.close()
        if opened_here:
            conn.close()
        return max(1, val)
    except Exception:
        if opened_here and conn:
            conn.close()
        return 3


def _each_date_inclusive(d0, d1):
    """Yield date objects inclusive; both inputs may be date/datetime/str/None."""
    import datetime as dt, pandas as pd
    s = pd.to_datetime(d0, errors="coerce")
    e = pd.to_datetime(d1, errors="coerce")
    if pd.isna(s) or pd.isna(e):
        return
    s = s.date()
    e = e.date()
    step = dt.timedelta(days=1)
    d = s
    while d <= e:
        yield d
        d += step

# --- endpoints ----------------------------------------------------------

@app.route("/api/supervisor/approve/<int:record_id>", methods=["POST"])
def approve_request(record_id):
    """Approve time-off or extra-work request with capacity check for applications."""
    data = request.get_json(silent=True) or {}
    supervisor_name = (data.get("supervisor_name") or "").strip()
    reason = (data.get("reason") or "").strip()

    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500

    cur = None
    try:
        cur = conn.cursor(dictionary=True)

        # Lock the target row to serialize competing approvals
        cur.execute("""
            SELECT id, staff_name, request_type, approval_status, start_date, end_date
            FROM time_off_records
            WHERE id = %s
            FOR UPDATE
        """, (record_id,))
        rec = cur.fetchone()
        if not rec:
            return jsonify({"error": "Record not found"}), 404

        if str(rec["approval_status"]).lower() == "approved":
            return jsonify({"message": "Already approved"}), 200

        # Capacity check ONLY for Apply-for-time-off requests with valid dates
        if str(rec.get("request_type") or "").lower().startswith("apply"):
            cap = _get_max_capacity(conn)
            blocked = []
            for d in _each_date_inclusive(rec.get("start_date"), rec.get("end_date")):
                # count already-approved overlapping applications on that day
                cur.execute("""
                    SELECT COUNT(*) AS n
                    FROM time_off_records
                    WHERE approval_status = 'Approved'
                      AND request_type = 'Apply for time off'
                      AND start_date <= %s
                      AND end_date   >= %s
                """, (d, d))
                n = (cur.fetchone() or {}).get("n", 0)
                if n >= cap:
                    blocked.append(d.isoformat())
            if blocked:
                conn.rollback()
                return jsonify({
                    "error": "Daily capacity reached on one or more dates.",
                    "days_blocked": blocked,
                    "capacity": cap
                }), 409

        # Approve
        cur.execute("""
            UPDATE time_off_records
            SET approval_status = 'Approved',
                approval_flag   = 1
            WHERE id = %s
        """, (record_id,))
        conn.commit()

        # Log action (action_timestamp has DEFAULT CURRENT_TIMESTAMP)
        try:
            log_supervisor_action(
                record_id=record_id,
                supervisor_name=supervisor_name,
                staff_name=rec["staff_name"],
                action_type="Approved",
                reason=reason
            )
        except Exception as e:
            # non-fatal
            app.logger.warning(f"log_supervisor_action failed for {record_id}: {e}")

        return jsonify({"message": f"Record {record_id} approved successfully"}), 200

    except Error as e:
        if conn: conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
        finally:
            conn.close()


@app.route("/api/supervisor/reject/<int:record_id>", methods=["POST"])
def reject_request(record_id: int):
    """Reject time-off or extra-work request."""
    data = request.get_json(silent=True) or {}
    supervisor_name = (data.get("supervisor_name") or "").strip()
    reason = (data.get("reason") or "").strip()

    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500

    cur = None
    try:
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            SELECT id, staff_name, approval_status
            FROM time_off_records
            WHERE id = %s
            FOR UPDATE
        """, (record_id,))
        rec = cur.fetchone()
        if not rec:
            return jsonify({"error": "Record not found"}), 404

        if str(rec["approval_status"]).lower() == "rejected":
            return jsonify({"message": "Already rejected"}), 200

        cur.execute("""
            UPDATE time_off_records
            SET approval_status = 'Rejected',
                approval_flag   = 0
            WHERE id = %s
        """, (record_id,))
        conn.commit()

        try:
            log_supervisor_action(
                record_id=record_id,
                supervisor_name=supervisor_name,
                staff_name=rec["staff_name"],
                action_type="Rejected",
                reason=reason
            )
        except Exception as e:
            app.logger.warning(f"log_supervisor_action failed for {record_id}: {e}")

        return jsonify({
            "message": f"Record {record_id} rejected successfully",
            "record_id": record_id,
            "status": "Rejected"
        }), 200

    except Error as e:
        if conn: conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        try:
            if cur: cur.close()
        finally:
            conn.close()

@app.route("/api/supervisor/fullview", methods=["GET"])
def api_supervisor_fullview():
    sup = session.get("username")
    if not sup:
        return jsonify({"error": "Not authenticated"}), 401

    status  = (request.args.get("status") or "").strip()
    staff   = (request.args.get("staff")  or "").strip()
    sort_by = (request.args.get("sort_by") or "created_date").strip().lower()
    order   = "DESC" if (request.args.get("order", "desc").lower() == "desc") else "ASC"

    sort_map = {
        "created": "created_date", "created_date": "created_date",
        "from": "start_date", "to": "end_date",
        "expiry": "expiry_date", "expiry_date": "expiry_date",
        "id": "id", "employee": "staff_name", "staff_name": "staff_name"
    }
    sort_col = sort_map.get(sort_by, "created_date")

    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cur = conn.cursor(dictionary=True)

        where = ["supervisor_name = %s"]
        params = [sup]
        if status:
            where.append("approval_status = %s"); params.append(status)
        if staff:
            where.append("LOWER(staff_name) = LOWER(%s)"); params.append(staff)

        sql = f"""
            SELECT
                id,
                staff_name,
                supervisor_name,
                request_type,
                approval_status,
                created_date,
                start_date,
                end_date,
                start_time,
                end_time,
                expiry_date,
                hours_earned,
                hours_to_clear_num,

                -- derived hours for UI
                CASE WHEN COALESCE(is_application, 0) = 1
                     THEN ABS(COALESCE(hours_to_clear_num, 0))
                     ELSE NULL
                END AS used_hours,
                CASE WHEN COALESCE(is_application, 0) = 0
                     THEN COALESCE(hours_earned, 0)
                     ELSE NULL
                END AS earned_hours,

                leave_description,

                -- attachment presence
                attachment_name,
                CASE
                    WHEN attachment_content IS NULL OR attachment_content = '' THEN 0
                    ELSE 1
                END AS has_attachment

                -- NOTE: do NOT select attachment_path (column doesn't exist in your schema)
            FROM time_off_records
            WHERE {" AND ".join(where)}
            ORDER BY {sort_col} {order}
        """

        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        conn.close()

        def iso_dt(x):
            if x is None: return None
            if isinstance(x, datetime): return x.isoformat(sep=" ")
            if isinstance(x, date):     return x.isoformat()
            return str(x)

        def hhmm(x):
            if x is None: return None
            if isinstance(x, time): return x.strftime("%H:%M")
            s = str(x)
            for fmt in ("%H:%M:%S", "%H:%M"):
                try: return datetime.strptime(s, fmt).strftime("%H:%M")
                except Exception: pass
            return None

        out = []
        for r in rows:
            # description
            desc = (r.get("leave_description") or
                    r.get("reason") or
                    r.get("duty_description") or
                    r.get("remarks") or
                    "")

            req = (r.get("request_type") or "").lower()
            used_hours = abs(float(r["hours_to_clear_num"])) if ("apply" in req and r.get("hours_to_clear_num") is not None) else None
            earned_hours = float(r["hours_earned"]) if ("record" in req and r.get("hours_earned") is not None) else None

            # Always expose a streaming URL when an attachment exists
            att_url = f"/api/records/{r['id']}/attachment" if r.get("has_attachment") else None

            out.append({
                "id": r.get("id"),
                "staff_name": r.get("staff_name"),
                "supervisor_name": r.get("supervisor_name"),
                "request_type": r.get("request_type"),
                "approval_status": r.get("approval_status"),

                "created_date": iso_dt(r.get("created_date")),
                "start_date": iso_dt(r.get("start_date")),
                "end_date": iso_dt(r.get("end_date")),
                "expiry_date": iso_dt(r.get("expiry_date")),
                "start_time": hhmm(r.get("start_time")),
                "end_time": hhmm(r.get("end_time")),

                "hours_earned": float(r["hours_earned"]) if r.get("hours_earned") is not None else None,
                "hours_to_clear_num": float(r["hours_to_clear_num"]) if r.get("hours_to_clear_num") is not None else None,

                "used_hours": used_hours,
                "earned_hours": earned_hours,

                "leave_description": str(desc).strip(),
                "attachment_name": r.get("attachment_name"),
                "has_attachment": bool(r.get("has_attachment", 0)),
                "attachment_url": att_url,     # <-- frontend uses this
            })

        return jsonify(out), 200

    except Exception as e:
        try:
            if conn and conn.is_connected(): conn.close()
        except Exception:
            pass
        return jsonify({"error": "internal error", "detail": str(e)}), 500

@app.route("/api/supervisor/approved", methods=["GET"])
# @role_required('supervisor')
def api_supervisor_approved():
    """
    Returns APPROVED 'Apply for time off' records for the logged-in supervisor's team,
    filtered to those that OVERLAP the provided date window (?start=YYYY-MM-DD&end=YYYY-MM-DD).

    Output columns match what the frontend expects:
      id, staff_name, supervisor_name, request_type, approval_status,
      start_date, end_date, hours_to_clear_num AS hours_to_clear
    """
    # who is logged in
    supervisor_name = session.get("username")
    if not supervisor_name:
        return jsonify({"error": "Not authenticated"}), 401

    start = (request.args.get("start") or "").strip()
    end   = (request.args.get("end") or "").strip()
    if not start or not end:
        return jsonify({"error": "Missing start/end"}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cur = conn.cursor(dictionary=True)

        # Only return rows we can draw on a calendar:
        # - approved (case-insensitive)
        # - request_type == 'Apply for time off'  (ignore "Record time off" rows with NULL dates)
        # - non-NULL dates
        # - overlap filter: start_date <= :end AND end_date >= :start
        # - belong to this supervisor (exact match)
        sql = """
            SELECT
                id,
                staff_name,
                supervisor_name,
                request_type,
                approval_status,
                start_date,
                end_date,
                hours_to_clear_num AS hours_to_clear
            FROM time_off_records
            WHERE LOWER(approval_status) = 'approved'
              AND request_type = 'Apply for time off'
              AND start_date IS NOT NULL
              AND end_date   IS NOT NULL
              AND start_date <= %s
              AND end_date   >= %s
              AND supervisor_name = %s
            ORDER BY start_date, end_date, id
        """
        params = (end, start, supervisor_name)

        # Optional: quick debug so you can see what the session is
        # print(f"[api_supervisor_approved] user={supervisor_name} start={start} end={end}")

        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(rows)

    except Exception as e:
        try:
            if conn and conn.is_connected():
                conn.close()
        except Exception:
            pass
        return jsonify({"error": str(e)}), 500

#NEW
def _guess_mime_from_magic(data: bytes) -> str | None:
    # Minimal magic-number sniffing as fallback
    if len(data) >= 4:
        h4 = data[:4]
        if h4.startswith(b"%PDF"):
            return "application/pdf"
        if h4 == b"\x89PNG":
            return "image/png"
        if h4[:3] == b"\xFF\xD8\xFF":
            return "image/jpeg"
        if h4[:3] == b"GIF":
            return "image/gif"
        if h4 == b"PK\x03\x04":  # zip container (docx/xlsx/pptx, etc.)
            # keep octet-stream; browsers don't render these inline anyway
            return "application/octet-stream"
    return None
#NEW
@app.route("/api/records/<int:record_id>/attachment", methods=["GET", "HEAD"])
def api_get_attachment(record_id: int):
    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT attachment_name, attachment_content
            FROM time_off_records
            WHERE id = %s
            LIMIT 1
        """, (record_id,))
        row = cur.fetchone()
        cur.close(); conn.close()

        print(f"[ATTACH] record_id={record_id} found={bool(row)} has_blob={bool(row and row.get('attachment_content'))}")

        if request.method == "HEAD":
            # return 200 only if an attachment exists
            return ("", 200 if row and row.get("attachment_content") else 404)

        if not row or not row.get("attachment_content"):
            return jsonify({"error": "No attachment"}), 404
        
        name = (row.get("attachment_name") or "attachment").strip() or "attachment"
        blob = row["attachment_content"]

        # --- Normalize to bytes without double-decoding ---
        if isinstance(blob, (bytes, bytearray)):
            data = bytes(blob)
        else:
            # Might be base64 stored as TEXT/longtext
            try:
                data = base64.b64decode(blob, validate=True)
            except Exception:
                # Fallback: treat as utf-8 text bytes (last resort)
                data = str(blob).encode("utf-8")

        # --- Pick a mimetype: filename -> magic -> default ---
        mime = mimetypes.guess_type(name)[0]
        if not mime:
            mime = _guess_mime_from_magic(data) or "application/octet-stream"

        # --- Inline vs download ---
        as_attachment = request.args.get("inline") not in ("1", "true", "yes")

        # Flask 2 vs 3 compatibility for cache disabling
        kwargs = dict(
            mimetype=mime,
            download_name=name,
            as_attachment=as_attachment,
        )
        try:
            return send_file(BytesIO(data), max_age=0, **kwargs)   # Flask ≥3
        except TypeError:
            return send_file(BytesIO(data), cache_timeout=0, **kwargs)  # Flask <3

    except Exception as e:
        try:
            if conn and conn.is_connected():
                conn.close()
        except Exception:
            pass
        return jsonify({"error": str(e)}), 500

##@app.route("/api/supervisor/fullview", methods=["GET"])
### @role_required('supervisor')
##def api_supervisor_fullview():
##    """All records visible to THIS supervisor, with optional filters/sort."""
##    supervisor_name = session.get('username') 
##    status  = (request.args.get("status") or "").strip()
##    staff   = (request.args.get("staff") or "").strip()
##    sort_by = (request.args.get("sort_by") or "expiry_date").strip().lower()
##    order   = "DESC" if request.args.get("order","asc").lower() == "desc" else "ASC"
##
##    sort_map = {
##        "created": "created_date", "created_date": "created_date",
##        "from": "start_date", "to": "end_date",
##        "expiry": "expiry_date", "expiry_date": "expiry_date",
##        "id": "id", "employee": "staff_name", "staff_name": "staff_name"
##    }
##    sort_col = sort_map.get(sort_by, "expiry_date")
##
##    conn = get_db_connection()
##    if not conn:
##        return jsonify({"error": "Database connection failed"}), 500
##
##    try:
##        cur = conn.cursor(dictionary=True)
##        where = ["supervisor_name = %s"]
##        params = [supervisor_name]
##        if status:
##            where.append("approval_status = %s"); params.append(status)
##        if staff:
##            where.append("LOWER(staff_name) = LOWER(%s)"); params.append(staff)
##
##        sql = f"""
##            SELECT
##                id,
##                staff_name,
##                supervisor_name,
##                request_type,
##                approval_status,
##                created_date,
##                start_date,
##                end_date,
##                expiry_date,
##                hours_earned,
##                hours_to_clear_num AS hours_to_clear,
##                leave_description
##            FROM time_off_records
##            WHERE {' AND '.join(where)}
##            ORDER BY {sort_col} {order}
##        """
##        cur.execute(sql, params)
##        rows = cur.fetchall()
##        cur.close(); conn.close()
##        return jsonify(_jsonify_rows(rows))
##    except Exception as e:
##        if conn and conn.is_connected(): conn.close()
##        return jsonify({"error": str(e)}), 500
##
##@app.route("/api/supervisor/utilisation", methods=["GET"])
### @role_required('supervisor')
##def api_supervisor_utilisation():
##    """Utilisation summary for THIS supervisor's team."""
##    supervisor_name = session.get('username')
##    conn = get_db_connection()
##    if not conn:
##        return jsonify({"error": "Database connection failed"}), 500
##    try:
##        cur = conn.cursor(dictionary=True)
##        cur.execute("""
##            SELECT
##              supervisor_name AS name,
##              SUM(CASE WHEN request_type='Record time off'
##                        AND approval_status='Approved'
##                       THEN COALESCE(hours_earned,0) ELSE 0 END) AS earned_hours,
##              SUM(CASE WHEN request_type='Apply for time off'
##                        AND approval_status='Approved'
##                       THEN COALESCE(hours_to_clear_num,0) ELSE 0 END) AS used_hours
##            FROM time_off_records
##            WHERE supervisor_name = %s
##            GROUP BY supervisor_name
##        """, (supervisor_name,))
##        rows = cur.fetchall()
##        for r in rows:
##            e = float(r.get("earned_hours") or 0)
##            u = float(r.get("used_hours") or 0)
##            r["cleared_hours"]   = max(0.0, e - u)
##            r["available_hours"] = r["cleared_hours"]
##            r["utilisation_rate"] = (u / e * 100.0) if e > 0 else 0.0
##        cur.close(); conn.close()
##        return jsonify(_jsonify_rows(rows))
##    except Exception as e:
##        if conn and conn.is_connected(): conn.close()
##        return jsonify({"error": str(e)}), 500

@app.route("/api/supervisor/history", methods=["GET"])
def supervisor_history():
    """
    Build supervisor History from time_off_records (non-Pending),
    with Actioned At / Status / Remarks taken from the LATEST action
    in supervisor_action_history for each record (via scalar subqueries).

    Required:
      supervisor : name or email (matched case-insensitively against supervisor_name OR supervisor_email)

    Optional:
      type, employee, status, from, to, q  (same semantics as before)
    """
    sup = (request.args.get("supervisor") or "").strip()
    if not sup:
        return jsonify({"error": "Missing supervisor"}), 400

    type_f   = request.args.get("type")
    emp_f    = request.args.get("employee")
    status_f = request.args.get("status")
    dt_from  = request.args.get("from")
    dt_to    = request.args.get("to")
    q        = request.args.get("q")

    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cur = conn.cursor(dictionary=True)

        # Scalar subqueries for latest action on this record (no JOIN needed)
        latest_ts = """
            (SELECT sah.action_timestamp
             FROM supervisor_action_history sah
             WHERE sah.record_id = tor.id
               AND sah.action_type IN ('Approved','Rejected','Auto Extended','Auto Rejected','Cancelled')
             ORDER BY sah.action_timestamp DESC
             LIMIT 1)
        """
        latest_type = """
            (SELECT sah.action_type
             FROM supervisor_action_history sah
             WHERE sah.record_id = tor.id
               AND sah.action_type IN ('Approved','Rejected','Auto Extended','Auto Rejected','Cancelled')
             ORDER BY sah.action_timestamp DESC
             LIMIT 1)
        """
        latest_reason = """
            (SELECT sah.action_reason
             FROM supervisor_action_history sah
             WHERE sah.record_id = tor.id
               AND sah.action_type IN ('Approved','Rejected','Auto Extended','Auto Rejected','Cancelled')
             ORDER BY sah.action_timestamp DESC
             LIMIT 1)
        """

        sql = f"""
            SELECT
                tor.id                   AS req_id,
                tor.staff_name           AS employee,
                tor.request_type         AS type,
                tor.leave_description    AS leave_description,
                tor.start_date           AS from_dt,
                tor.end_date             AS to_dt,
                tor.expiry_date          AS expiry,
                tor.created_date         AS created,
                {latest_ts}              AS actioned_at,
                COALESCE({latest_type}, tor.approval_status)  AS status,
                COALESCE({latest_reason}, '')                  AS supervisor_remarks,
                tor.attachment_name      AS attachment
            FROM time_off_records tor
            WHERE (LOWER(tor.supervisor_name) = LOWER(%s)
                   OR LOWER(tor.supervisor_email) = LOWER(%s))
              AND tor.approval_status IS NOT NULL
              AND tor.approval_status <> 'Pending'
        """
        params = [sup, sup]

        # Filters
        if status_f:
            sql += f" AND COALESCE({latest_type}, tor.approval_status) = %s"
            params.append(status_f)
        if type_f:
            sql += " AND tor.request_type = %s"
            params.append(type_f)
        if emp_f:
            sql += " AND tor.staff_name = %s"
            params.append(emp_f)
        if q:
            sql += " AND tor.leave_description LIKE %s"
            params.append(f"%{q}%")
        if dt_from:
            sql += f" AND DATE(COALESCE({latest_ts}, tor.created_date)) >= %s"
            params.append(dt_from)
        if dt_to:
            sql += f" AND DATE(COALESCE({latest_ts}, tor.created_date)) <= %s"
            params.append(dt_to)

        sql += f" ORDER BY COALESCE({latest_ts}, tor.created_date) DESC, tor.id DESC LIMIT 1000"

        cur.execute(sql, tuple(params))
        rows = cur.fetchall()
        cur.close(); conn.close()

        # Map to frontend headers
        out = [{
            "Req ID": r["req_id"],
            "Employee": r["employee"],
            "Type": r["type"],
            "Leave Description": r["leave_description"] or "",
            "From": r["from_dt"],
            "To": r["to_dt"],
            "Expiry": r["expiry"],
            "Created": r["created"],
            "Actioned At": r["actioned_at"],            # true action time (latest)
            "Status": r["status"],
            "Supervisor Remarks": r["supervisor_remarks"] or "None",
            "Attachment": r["attachment"] or "None",
        } for r in rows]

        return jsonify({"rows": out})

    except Exception as e:
        try: cur.close()
        except Exception: pass
        conn.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/supervisor/self/records", methods=["GET"])
# @role_required('supervisor')
def api_supervisor_self_records():
    """All time-off records that belong to the *logged-in* supervisor (by staff_name = session.username)."""
    staff_name = session.get("username")
    if not staff_name:
        return jsonify({"error": "Not authenticated"}), 401

    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT
                id,
                staff_name,
                supervisor_name,
                request_type,
                approval_status,
                created_date,
                start_date,
                end_date,
                expiry_date,
                hours_earned,
                hours_to_clear_num AS hours_to_clear,
                leave_description,
                attachment_name
            FROM time_off_records
            WHERE LOWER(staff_name) = LOWER(%s)
            ORDER BY COALESCE(CAST(start_date AS DATETIME), created_date) DESC, id DESC
            """,
            (staff_name,),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(_jsonify_rows(rows))
    except Exception as e:
        try:
            if conn and conn.is_connected():
                conn.close()
        except Exception:
            pass
        return jsonify({"error": str(e)}), 500

def _normalize_user_from_session() -> dict:
    """
    Return {"username": "...", "role": "...", "email": "..."} from session.
    Accepts dict, JSON string, or plain username string. Falls back to
    session["username"]/["role"]/["email"] if present.
    """
    import json
    u = session.get("user")
    if not u:
        return {
            "username": session.get("username"),
            "role": session.get("role"),
            "email": session.get("email"),
        }
    if isinstance(u, dict):
        return u
    if isinstance(u, str):
        try:
            parsed = json.loads(u)
            return parsed if isinstance(parsed, dict) else {"username": u}
        except Exception:
            return {"username": u}
    return {}

def _list_staff_under_supervisor(supervisor_name: str, q_substring: str | None = None) -> list[str]:
    """
    Returns distinct staff_name reporting to supervisor_name using time_off_records.supervisor_name.
    If you have a 'staff' table, switch to that for accuracy.
    """
    conn = get_db_connection()
    if not conn:
        return []
    try:
        cur = conn.cursor()
        sql = """
            SELECT DISTINCT staff_name
            FROM time_off_records
            WHERE staff_name IS NOT NULL AND staff_name <> ''
              AND LOWER(supervisor_name) = LOWER(%s)
        """
        params = [supervisor_name]
        if q_substring:
            sql += " AND LOWER(staff_name) LIKE LOWER(%s)"
            params.append(f"%{q_substring}%")
        cur.execute(sql, tuple(params))
        rows = cur.fetchall()
        cur.close(); conn.close()
        return [r[0] for r in rows]
    except Exception as e:
        print(f"[WARN] _list_staff_under_supervisor: {e}")
        try:
            if conn and conn.is_connected(): conn.close()
        except Exception:
            pass
        return []

def _get_staff_balance_dict(staff_name: str) -> dict:
    """
    Call your existing per-staff balance function and coerce Flask Response -> dict.
    Assumes get_staff_balance(staff_name) exists (FIFO + admin-config expiry).
    """
    resp = get_staff_balance(staff_name)
    if isinstance(resp, tuple):
        r, code = resp
        data = r.get_json(silent=True) if hasattr(r, "get_json") else {}
        return data if code == 200 else {}
    return resp.get_json(silent=True) if hasattr(resp, "get_json") else {}

def get_admin_expiry_months(default_value: int = 3) -> int:
    """
    1) Try DB global_settings(setting_key='expiry_months')
    2) Fallback to config file written by /api/management/config
    3) Fallback to ENV EXPIRY_MONTHS
    4) Default=3
    """
    # 1) DB
    try:
        conn = get_db_connection()
        if conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT CAST(setting_value AS UNSIGNED)
                FROM global_settings
                WHERE setting_key='expiry_months'
                LIMIT 1
            """)
            row = cur.fetchone()
            cur.close(); conn.close()
            if row and row[0] is not None:
                return max(0, int(row[0]))
    except Exception:
        pass

    # 2) config file
    try:
        cfg = _load_config_file()
        if "expiry_months" in cfg:
            return max(0, int(cfg["expiry_months"]))
    except Exception:
        pass

    # 3) ENV
    try:
        return max(0, int(os.getenv("EXPIRY_MONTHS", default_value)))
    except Exception:
        return default_value

def _add_months(d: date | datetime | None, months: int) -> date | None:
    if not d: return None
    if isinstance(d, datetime):
        d = d.date()
    if relativedelta:
        return d + relativedelta(months=months)
    # naive fallback
    return d + timedelta(days=30 * months)

@app.route("/api/supervisor/self/team/balances", methods=["GET"])
def api_supervisor_self_team_balances():
    sup = (_normalize_user_from_session().get("username")
           or _normalize_user_from_session().get("email"))
    if not sup:
        return jsonify({"error": "Not authenticated"}), 401

    q = (request.args.get("q") or "").strip()
    include_breakdown = str(request.args.get("include_breakdown") or "false").lower() in ("1","true","yes","y","on")

    staff_names = _list_staff_under_supervisor(sup, q_substring=q)
    items = []
    for name in staff_names:
        data = _get_staff_balance_dict(name) or {}
        if not include_breakdown:
            data.pop("fifo_breakdown", None)
        if data:
            data["staff_name"] = name
            items.append(data)
    return jsonify({"items": items})


#########################################
#   Management Dashboard API Endpoints  #
#########################################

@app.route("/api/management/statistics", methods=["GET"])
# @role_required('admin')
def get_management_statistics():
    """
    Returns high-level KPI statistics:
    - approved_count
    - pending_count
    - rejected_count
    - utilisation_rate (%)
    """
    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        # --- Approved count ---
        cursor.execute("""
            SELECT COUNT(is_application) AS approved_count
            FROM time_off_records
            WHERE is_application = 1 AND approval_status = 'Approved';
        """)
        approved = cursor.fetchone()["approved_count"]

        # --- Pending count ---
        cursor.execute("""
            SELECT COUNT(is_application) AS pending_count
            FROM time_off_records
            WHERE is_application = 1 AND approval_status = 'Pending';
        """)
        pending = cursor.fetchone()["pending_count"]

        # --- Rejected count ---
        cursor.execute("""
            SELECT COUNT(is_application) AS rejected_count
            FROM time_off_records
            WHERE is_application = 1 AND approval_status = 'Rejected';
        """)
        rejected = cursor.fetchone()["rejected_count"]

        # --- Utilisation rate ---
        cursor.execute("""
            SELECT 
                ROUND(approved.approved_count / total.total_count * 100, 1) AS utilisation_rate
            FROM 
                (SELECT COUNT(is_application) AS approved_count
                 FROM time_off_records
                 WHERE is_application = 1 AND approval_status = 'Approved') AS approved,
                (SELECT COUNT(is_application) AS total_count
                 FROM time_off_records
                 WHERE is_application = 1) AS total;
        """)
        utilisation = cursor.fetchone()["utilisation_rate"]

        cursor.close()
        connection.close()

        return jsonify({
            "approved_count": approved,
            "pending_count": pending,
            "rejected_count": rejected,
            "utilisation_rate": utilisation
        })

    except Exception as e:
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/management/utilisation/supervisor", methods=["GET"])
# @role_required('admin')
def get_utilisation_by_supervisor():
    """
    Returns total earned vs taken hours per supervisor.
    
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT 
                supervisor_name AS name,
                SUM(CASE 
                        WHEN request_type = 'Record time off' 
                             AND approval_status = 'Approved' 
                        THEN hours_earned 
                        ELSE 0 
                    END) AS total_earned,
                SUM(CASE 
                        WHEN request_type = 'Apply for time off' 
                             AND approval_status = 'Approved' 
                        THEN hours_to_clear_num 
                        ELSE 0 
                    END) AS total_taken
            FROM time_off_records
            GROUP BY supervisor_name
            HAVING name != ''
            ORDER BY name;
        """

        cursor.execute(query)
        rows = cursor.fetchall()

        # utilisation rate
        for row in rows:
            earned = float(row["total_earned"] or 0)
            taken = float(row["total_taken"] or 0)
            row["utilisation_rate"] = round((taken / earned) * 100, 1) if earned > 0 else 0.0

        cursor.close()
        connection.close()

        return jsonify(rows)

    except Exception as e:
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/management/utilisation/staff", methods=["GET"])
# @role_required('admin')
def get_utilisation_by_staff():
    """
    Returns total earned vs taken hours per staff.
    
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT 
                staff_name AS name,
                SUM(CASE 
                        WHEN request_type = 'Record time off' 
                             AND approval_status = 'Approved' 
                        THEN hours_earned 
                        ELSE 0 
                    END) AS total_earned,
                SUM(CASE 
                        WHEN request_type = 'Apply for time off' 
                             AND approval_status = 'Approved' 
                        THEN hours_to_clear_num 
                        ELSE 0 
                    END) AS total_taken
            FROM time_off_records
            GROUP BY staff_name
            HAVING name != ''
            ORDER BY name;
        """

        cursor.execute(query)
        rows = cursor.fetchall()

        # utilisation rate
        for row in rows:
            earned = float(row["total_earned"] or 0)
            taken = float(row["total_taken"] or 0)
            row["utilisation_rate"] = round((taken / earned) * 100, 1) if earned > 0 else 0.0

        cursor.close()
        connection.close()

        return jsonify(rows)

    except Exception as e:
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

## expiry breakdown
    
@app.route("/api/management/claim_status_summary", methods=["GET"])
# @role_required('admin')
def get_claim_status_summary():
    """
    Returns count of records grouped by claim_status.
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("""
            SELECT 
                CASE
                    WHEN approval_status = 'Approved' 
                         AND expiry_date < CURDATE() THEN 'Expired'
                    WHEN approval_status = 'Approved' 
                         AND expiry_date >= CURDATE() THEN 'Active'
                    WHEN approval_status = 'Pending' THEN 'Pending'
                    WHEN approval_status = 'Rejected' THEN 'Rejected'
                    ELSE 'Unknown'
                END AS claim_status,
                COUNT(*) AS count
            FROM time_off_records
            WHERE request_type = 'Record time off'
            GROUP BY claim_status
            ORDER BY count DESC;
        """)
        rows = cursor.fetchall()
        cursor.close()
        connection.close()
        return jsonify(rows)
    except Exception as e:
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/management/timeoff_per_month", methods=["GET"])
# @role_required('admin')
def get_timeoff_per_month():
    """
    Returns approved time-off requests per month (grouped by year and month).
    Uses the 'title' column as the date field (request date).
    
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT 
                MONTH(title) AS month, 
                YEAR(title) AS year,
                COUNT(*) AS approved_request_per_month
            FROM time_off_records
            WHERE request_type = 'Apply for time off'
              AND approval_status = 'Approved'
            GROUP BY year, month
            ORDER BY month;
        """

        cursor.execute(query)
        rows = cursor.fetchall()

        # Optionally add month name for easier frontend display
        for row in rows:
            try:
                month_num = int(row["month"])
                row["month_name"] = date(1900, month_num, 1).strftime("%B")
            except Exception:
                row["month_name"] = None

        cursor.close()
        connection.close()

        return jsonify(rows)

    except Exception as e:
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/management/pending_count", methods=["GET"])
# @role_required('admin')
def get_pending_count_by_supervisor():
    """
    Returns the count of pending requests per supervisor.
    
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT 
                COUNT(approval_status) AS pending_count, 
                supervisor_name
            FROM time_off_records
            WHERE approval_status = 'Pending' 
              AND supervisor_name != ''
            GROUP BY supervisor_name;
        """

        cursor.execute(query)
        rows = cursor.fetchall()

        cursor.close()
        connection.close()

        return jsonify(rows)

    except Exception as e:
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/management/config", methods=["GET", "POST"]) #NEWLY ADDED
def manage_config():
    """
    Manage global settings for admin configuration.
    Works with existing table: global_settings(setting_key, setting_value)
    GET  → return config dict (typed ints)
    POST → update one or multiple settings
    """
    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = conn.cursor(dictionary=True)

        # --- GET configurations ---
        if request.method == "GET":
            cursor.execute("SELECT setting_key, setting_value FROM global_settings")
            rows = cursor.fetchall() or []

            # convert to dict
            settings = {r["setting_key"]: r["setting_value"] for r in rows}

            # convert numeric strings to int
            def _i(x, d):
                try:
                    return int(x)
                except Exception:
                    return d

            result = {
                "min_hours":     _i(settings.get("min_hours", 1), 1),
                "max_staff_day": _i(settings.get("max_staff_day", 3), 3),
                "expiry_months": _i(settings.get("expiry_months", 3), 3),
                "notify_days":   _i(settings.get("notify_days", 14), 14),
            }

            cursor.close()
            conn.close()
            return jsonify(result), 200

        # --- POST update ---
        elif request.method == "POST":
            data = request.get_json() or {}

            # Accept either single {setting_key, setting_value} or full dict
            if "setting_key" in data and "setting_value" in data:
                k, v = data["setting_key"], str(data["setting_value"])
                cursor.execute(
                    "UPDATE global_settings SET setting_value=%s WHERE setting_key=%s",
                    (v, k),
                )
            else:
                for k in ("min_hours", "max_staff_day", "expiry_months", "notify_days"):
                    if k in data:
                        cursor.execute(
                            "UPDATE global_settings SET setting_value=%s WHERE setting_key=%s",
                            (str(data[k]), k),
                        )

            conn.commit()
            cursor.close()
            conn.close()
            return jsonify({"message": "Settings updated successfully"}), 200

    except Exception as e:
        if conn and conn.is_connected():
            conn.close()
        return jsonify({"error": str(e)}), 500

##
##@app.route("/api/management/config", methods=["GET", "POST"])
### @role_required('admin')
##def manage_config():
##    """
##    Update configuration - Save new configurations eg max staff per day = 3
##    GET  → Fetch all system configurations
##    POST → Update or create configuration (e.g., max staff per day)
##    """
##
##    connection = get_db_connection()
##    if not connection:
##        return jsonify({"error": "Database connection failed"}), 500
##
##    try:
##        cursor = connection.cursor(dictionary=True)
##
##        # --- GET configurations ---
##        if request.method == "GET":
##            cursor.execute("SELECT setting_key, setting_value, updated_at FROM global_settings")
##            rows = cursor.fetchall()
##            cursor.close()
##            connection.close()
##            return jsonify(rows)
##
##        # --- POST (update/create config) ---
##        elif request.method == "POST":
##            data = request.get_json()
##            if not data or "setting_key" not in data or "setting_value" not in data:
##                return jsonify({"error": "Missing setting_key or setting_value"}), 400
##
##            config_key = data["setting_key"]
##            config_value = str(data["setting_value"])
##
##            # Upsert logic
##            cursor.execute("""
##                INSERT INTO global_settings (setting_key, setting_value)
##                VALUES (%s, %s)
##                ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value);
##            """, (setting_key, setting_value))
##
##            connection.commit()
##            cursor.close()
##            connection.close()
##
##            return jsonify({"message": f"Configuration '{setting_key}' updated to {setting_value}"}), 200
##
##    except Error as e:
##        if connection.is_connected():
##            connection.close()
##        return jsonify({"error": str(e)}), 500
##
@app.route("/api/management/mappings", methods=["GET"])
# @role_required('admin')
def get_staff_supervisor_mappings():
    """
    Returns the mapping between staff and supervisors.
    
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT DISTINCT 
                staff_name, 
                supervisor_name
            FROM time_off_records
            WHERE staff_name != '' AND supervisor_name != ''
            ORDER BY supervisor_name, staff_name;
        """

        cursor.execute(query)
        mappings = cursor.fetchall()

        cursor.close()
        connection.close()

        # Optional: group by supervisor for easier frontend rendering
        grouped = {}
        for row in mappings:
            sup = row["supervisor_name"]
            staff = row["staff_name"]
            grouped.setdefault(sup, []).append(staff)

        return jsonify(grouped)

    except Error as e:
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500
    
@app.route("/api/management/timeoff_trends", methods=["GET"])
def get_timeoff_trends():
    """
    Returns staff time-off trends grouped by:
      - Day of week
      - Week of month

    Used for the Management Dashboard heatmap.
    """
    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT
                DAYNAME(start_date) AS day_of_week,
                CEIL(DAYOFMONTH(start_date) / 7) AS week_of_month,
                SUM(cumulative_balance - balance_after_claim) AS total_hours_taken,
                COUNT(DISTINCT staff_name) AS unique_staff
            FROM time_off_records
            WHERE approval_status = 'Approved'
              AND start_date IS NOT NULL
            GROUP BY day_of_week, week_of_month
            ORDER BY 
                FIELD(day_of_week, 'Monday','Tuesday','Wednesday','Thursday','Friday'),
                week_of_month;
        """

        cursor.execute(query)
        rows = cursor.fetchall()

        formatted = []
        for row in rows:
            formatted.append({
                "day_of_week": row["day_of_week"],
                "week_of_month": int(row["week_of_month"]),
                "total_hours_taken": float(row["total_hours_taken"]) if row["total_hours_taken"] is not None else 0.0,
                "unique_staff": int(row["unique_staff"]) if row["unique_staff"] is not None else 0
            })

        return jsonify(formatted)

    except Exception as e:
        print(f"Error fetching time-off trends: {e}")
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        connection.close()

@app.route("/api/management/stats", methods=["GET"])
def get_management_summary():
    """
    Returns high-level summary metrics for the Management Dashboard:
    - avg_utilisation (%)
    - total_hours_taken
    - pending_requests
    - approval_rate (%)

    Dynamically incorporates Admin configuration from global_settings.
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

    
        expiry_months   = get_admin_config_value("expiry_months")
        notify_days     = get_admin_config_value("notify_days")
        max_staff_day   = get_admin_config_value("max_staff_day")
        min_hours       = get_admin_config_value("min_hours")

     
        missing = [k for k, v in {
            "expiry_months": expiry_months,
            "notify_days": notify_days,
            "max_staff_day": max_staff_day,
            "min_hours": min_hours
        }.items() if v is None]

        if missing:
            return jsonify({"error": f"Missing configuration in global_settings: {', '.join(missing)}"}), 500

        cursor.execute("""
            SELECT
                ROUND(SUM(
                    CASE 
                        WHEN request_type='Apply for time off' 
                             AND approval_status='Approved' 
                        THEN hours_to_clear_num 
                        ELSE 0 END
                ) / 
                SUM(
                    CASE 
                        WHEN request_type='Record time off' 
                             AND approval_status='Approved' 
                        THEN hours_earned 
                        ELSE 0 END
                ) * 100, 1) AS avg_utilisation,

                SUM(CASE 
                        WHEN request_type='Apply for time off' 
                             AND approval_status='Approved' 
                        THEN hours_to_clear_num 
                        ELSE 0 END) AS total_hours_taken,

                SUM(CASE WHEN approval_status='Pending' THEN 1 ELSE 0 END) AS pending_requests,

                ROUND(
                    SUM(CASE WHEN approval_status='Approved' THEN 1 ELSE 0 END) / 
                    COUNT(*) * 100, 1
                ) AS approval_rate
            FROM time_off_records;
        """)
        result = cursor.fetchone()

    
        data = {
            "avg_utilisation": float(result["avg_utilisation"] or 0),
            "total_hours_taken": float(result["total_hours_taken"] or 0),
            "pending_requests": int(result["pending_requests"] or 0),
            "approval_rate": float(result["approval_rate"] or 0),
            "config": {
                "expiry_months": expiry_months,
                "notify_days": notify_days,
                "max_staff_day": max_staff_day,
                "min_hours": min_hours
            }
        }

        cursor.close()
        connection.close()
        return jsonify(data), 200

    except Exception as e:
        print("Error in get_management_summary:", e)
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/management/timeoff_density", methods=["GET"])
def get_timeoff_density():
    """
    Returns total time-off hours and unique staff counts per month.
    Used for 'Time-Off Density by Month' bar chart.
    """
    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT
                YEAR(start_date) AS yr,
                MONTH(start_date) AS mth,
                MONTHNAME(start_date) AS month_name,
                SUM(cumulative_balance - balance_after_claim) AS total_hours_taken,
                COUNT(DISTINCT staff_name) AS unique_staff
            FROM time_off_records
            WHERE approval_status = 'Approved'
              AND start_date IS NOT NULL
            GROUP BY yr, mth, month_name
            ORDER BY yr, mth;
        """

        cursor.execute(query)
        rows = cursor.fetchall()

        formatted = []
        for row in rows:
            formatted.append({
                "year": int(row["yr"]),
                "month_number": int(row["mth"]),
                "month_name": row["month_name"],
                "total_hours_taken": float(row["total_hours_taken"]) if row["total_hours_taken"] else 0.0,
                "unique_staff": int(row["unique_staff"]) if row["unique_staff"] else 0
            })

        return jsonify(formatted)

    except Exception as e:
        print(f"Error fetching time-off density: {e}")
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        connection.close()


@app.route("/api/management/expiry_timeline", methods=["GET"])
def get_expiry_timeline():
    """
    Returns expiry and at-risk (≤ N days) leave hour trends by month.
    Dynamically uses:
      - expiry_months from global_settings to compute expiry_date
      - notify_days from global_settings as default window size
    Optional query param:
      - window (int): override number of days ahead to consider as 'at risk'
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        expiry_months = get_admin_config_value("expiry_months")
        notify_days = get_admin_config_value("notify_days")

        if expiry_months is None or notify_days is None:
            return jsonify({"error": "Missing required admin config (expiry_months or notify_days)."}), 500

        # Determine window (param overrides admin default)
        window = int(request.args.get("window", notify_days))

        cursor.execute("""
            SELECT 
                staff_name,
                date_earned,
                hours_earned,
                approval_status,
                request_type
            FROM time_off_records
            WHERE request_type = 'Record time off'
              AND approval_status = 'Approved'
              AND date_earned IS NOT NULL;
        """)
        records = cursor.fetchall()
        cursor.close()
        connection.close()

        today = datetime.today().date()
        at_risk_cutoff = today + timedelta(days=window)

        expiry_summary = {}
        at_risk_total = 0.0

        for r in records:
            date_earned = r["date_earned"]
            if isinstance(date_earned, datetime):
                date_earned = date_earned.date()

            # Compute expiry dynamically
            expiry_date = date_earned + relativedelta(months=expiry_months)
            month_key = expiry_date.strftime("%Y-%m-01")

            # Aggregate expiring hours per month
            expiry_summary.setdefault(month_key, {
                "expiry_month": month_key,
                "year": expiry_date.year,
                "month_name": expiry_date.strftime("%B"),
                "hours_expiring": 0.0
            })
            expiry_summary[month_key]["hours_expiring"] += float(r["hours_earned"] or 0)

            # Count as at-risk if expiring within window
            if today <= expiry_date <= at_risk_cutoff:
                at_risk_total += float(r["hours_earned"] or 0)

        formatted = []
        for month_key, data in sorted(expiry_summary.items()):
            data["at_risk_hours"] = at_risk_total if month_key == today.strftime("%Y-%m-01") else 0.0
            formatted.append(data)

        return jsonify(formatted), 200

    except Exception as e:
        print("Error in get_expiry_timeline:", e)
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/management/lot_breakdown", methods=["GET"])
def get_lot_breakdown():
    """
    Returns detailed per-lot breakdown for either:
      - Active & Non-Expired   → view=active
      - Historical (Expired)   → view=historical

    Uses time_off_records table.
    Dynamically computes:
      - expiry_date = date_earned + expiry_months (from global_settings)
      - hours_used = cumulative_balance - balance_after_claim
    """

    view = request.args.get("view", "active").lower()
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        
        expiry_months = get_admin_config_value("expiry_months")

        if expiry_months is None:
            return jsonify({
                "error": "Missing configuration: expiry_months not found in global_settings."
            }), 500

        cursor.execute("""
            SELECT 
                staff_name,
                cumulative_balance,
                balance_after_claim,
                hours_earned,
                date_earned
            FROM time_off_records
            WHERE request_type = 'Record time off'
              AND date_earned IS NOT NULL;
        """)
        all_records = cursor.fetchall()

        today = datetime.today().date()
        results = []

        
        for r in all_records:
            # Normalize date_earned
            date_earned = r["date_earned"]
            if isinstance(date_earned, datetime):
                date_earned = date_earned.date()

            # Compute expiry
            expiry_date = date_earned + relativedelta(months=expiry_months)
            days_to_expire = (expiry_date - today).days
            expiry_status = "Expired" if expiry_date < today else "Active"

            # Compute usage
            cumulative_balance = float(r["cumulative_balance"] or 0)
            balance_after_claim = float(r["balance_after_claim"] or 0)
            hours_used = cumulative_balance - balance_after_claim
            hours_remaining = balance_after_claim  

            record = {
                "staff_name": r["staff_name"],
                "hours_used": round(hours_used, 2),
                "hours_remaining": round(hours_remaining, 2),
                "hours_earned": round(float(r["hours_earned"] or 0), 2),
                "expiry_date": expiry_date.strftime("%Y-%m-%d"),
                "expiry_status": expiry_status,
                "days_to_expire": max(days_to_expire, 0)
            }

            # Filter by requested view
            if view == "active" and expiry_status == "Active":
                results.append(record)
            elif view == "historical" and expiry_status == "Expired":
                results.append(record)

        results.sort(
            key=lambda x: x["expiry_date"],
            reverse=(view == "historical")
        )

        return jsonify(results), 200

    except Exception as e:
        print("Error fetching lot breakdown:", e)
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()

@app.route("/api/management/overview", methods=["GET"])
def get_management_overview():
    """
    Returns all time_off_records with dynamically computed:
      - expiry_date = date_earned + expiry_months (from global_settings)
      - hours_used = cumulative_balance - balance_after_claim

    Columns returned:
      approval_status, date_earned, expiry_date, hours_earned,
      hours_used, leave_description, request_type, staff_name, supervisor_name
    """

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

    
        expiry_months = get_admin_config_value("expiry_months")
        if expiry_months is None:
            return jsonify({"error": "Missing required admin config: expiry_months"}), 500

      
        cursor.execute("""
            SELECT 
                approval_status,
                date_earned,
                hours_earned,
                leave_description,
                request_type,
                staff_name,
                supervisor_name,
                cumulative_balance,
                balance_after_claim
            FROM time_off_records
            WHERE request_type = 'Record time off'
              AND date_earned IS NOT NULL;
        """)
        rows = cursor.fetchall()

        cursor.close()
        connection.close()

        formatted = []
        for row in rows:
            date_earned = row["date_earned"]
            if isinstance(date_earned, datetime):
                date_earned = date_earned.date()

            # Dynamic expiry computation
            expiry_date = date_earned + relativedelta(months=expiry_months)

            # Compute hours_used as cumulative_balance - balance_after_claim
            cum_bal = float(row["cumulative_balance"] or 0)
            after_claim = float(row["balance_after_claim"] or 0)
            hours_used = cum_bal - after_claim

            formatted.append({
                "approval_status": row["approval_status"],
                "date_earned": date_earned.strftime("%Y-%m-%d") if date_earned else None,
                "expiry_date": expiry_date.strftime("%Y-%m-%d"),
                "hours_earned": f"{row['hours_earned']:.2f}" if row["hours_earned"] is not None else "0.00",
                "hours_used": f"{hours_used:.2f}",
                "leave_description": row["leave_description"],
                "request_type": row["request_type"],
                "staff_name": row["staff_name"],
                "supervisor_name": row["supervisor_name"].strip() if row["supervisor_name"] else None
            })

        return jsonify(formatted), 200

    except Exception as e:
        print("Error in get_management_overview:", e)
        if connection.is_connected():
            connection.close()
        return jsonify({"error": str(e)}), 500


#Create endpoint for getting or saving admin settings
@app.route('/admin/settings', methods=['GET', 'POST'])
# @role_required('admin')
def admin_settings():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if request.method == 'POST':
            data = request.get_json()

            if not data:
                return jsonify({"error": "No data provided"}), 400

            min_hours = data.get('min_hours')
            max_staff_day = data.get('max_staff_day')
            expiry_months = data.get('expiry_months')
            notify_days = data.get('notify_days')

            try:
                # Use an "UPDATE" query to save each setting
                cursor.execute("UPDATE global_settings SET setting_value = %s WHERE setting_key = %s", 
                            (min_hours, 'min_hours'))
                cursor.execute("UPDATE global_settings SET setting_value = %s WHERE setting_key = %s", 
                            (max_staff_day, 'max_staff_day'))
                cursor.execute("UPDATE global_settings SET setting_value = %s WHERE setting_key = %s", 
                            (expiry_months, 'expiry_months'))
                cursor.execute("UPDATE global_settings SET setting_value = %s WHERE setting_key = %s", 
                            (notify_days, 'notify_days'))
                # Apply all the queries
                conn.commit()
                flash('Settings updated successfully!', 'success')
            except Error as e:
                flash(f'Error saving settings: {e}', 'danger')
            finally:
                cursor.close()
                conn.close()
            
        elif request.method == 'GET':
            #Select all the settings and values from table
            cursor.execute("SELECT setting_key, setting_value FROM global_settings")
            #Executes select query and returns a list of tuples
            settings_list = cursor.fetchall()
            # Ensure that the table actually had data
            if not settings_list:
                return jsonify({"error": "No settings found or settings not defined yet"}), 400
            # Convert the list of tuples into dict, but note that this only works if it's tuples of 2
            settings_dict = dict(settings_list)
            return jsonify(settings_dict)
            cursor.close()
            conn.close()

    except Error as e:
        conn.close()
        return jsonify({"error": str(e)}), 500
    
    return jsonify({'message':'executed without error'
    }), 200

def get_admin_config_value(key):
    """
    Retrieve a configuration value from global_settings by its 'setting_key'.
    Returns int if numeric, otherwise raw string.
    """
    conn = get_db_connection()
    if not conn:
        return None

    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT setting_value FROM global_settings WHERE setting_key = %s", (key,))
    row = cursor.fetchone()
    conn.close()

    if row and row["setting_value"] is not None:
        val = row["setting_value"]
        # convert numeric strings to int automatically
        try:
            return int(val)
        except ValueError:
            return val
    return None


if __name__ == "__main__":
    app.run(debug=True, port=8000)
