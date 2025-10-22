import datetime
from flask import Flask, jsonify, request
import pandas as pd
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)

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
            return jsonify([])  # return empty list instead of 404 so FE can render

        existing = [c for c in desired_cols if c in records.columns]
        out = records[existing].fillna("")
        return jsonify(out.to_dict(orient="records"))

    try:
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT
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
                created_date,
                responder_email,
                supervisor_email
            FROM time_off_records
            WHERE LOWER(staff_name) = LOWER(%s)
            ORDER BY COALESCE(start_date, date_earned, created_date) DESC
        """
        cursor.execute(query, (staff_name,))
        records = cursor.fetchall()

        cursor.close()
        connection.close()

        return jsonify(records or [])

    except Error as e:
        if connection:
            connection.close()
        return jsonify({"error": str(e)}), 500

# @app.route("/api/staff/<staff_name>/records", methods=["GET"])
# def get_staff_records(staff_name):
#     connection = get_db_connection()
    
#     if not connection:
#         # Fallback to CSV
#         df["staff_name"] = df["staff_name"].astype(str).str.strip()
#         records = df[df["staff_name"].str.lower() == staff_name.lower()]
        
#         if records.empty:
#             return jsonify({"error": "No records found for this staff"}), 404
        
#         records = records[[
#             "request_type", "date_earned", "approval_status", "expiry_date",
#             "supervisor_name", "hours_earned", "leave_description"
#         ]].fillna("")

#         return jsonify(records.to_dict(orient="records"))
    
#     try:
#         cursor = connection.cursor(dictionary=True)
#         query = """
#             SELECT 
#                 request_type,
#                 date_earned,
#                 approval_status,
#                 expiry_date,
#                 supervisor_name,
#                 hours_earned,
#                 leave_description
#             FROM time_off_records
#             WHERE LOWER(staff_name) = LOWER(%s)
#             ORDER BY date_earned DESC
#         """
#         cursor.execute(query, (staff_name,))
#         records = cursor.fetchall()
        
#         cursor.close()
#         connection.close()
        
#         if not records:
#             return jsonify({"error": "No records found for this staff"}), 404
        
#         return jsonify(records)
        
#     except Error as e:
#         connection.close()
#         return jsonify({"error": str(e)}), 500

@app.route("/api/staff/<staff_name>/balance", methods=["GET"])
def get_staff_balance(staff_name):
    connection = get_db_connection()
    
    if not connection:
        # Fallback to CSV
        records = df[df["staff_name"].str.lower() == staff_name.lower()]
        
        if records.empty:
            return jsonify({"error": "No records found for this staff"}), 404
        
        earned_hours = records["hours_earned"].fillna(0).sum()
        used_hours = records["hours_to_clear_num"].fillna(0).sum()
        balance = earned_hours - used_hours
        
        return jsonify({
            "earned_hours": float(earned_hours),
            "used_hours": float(used_hours),
            "balance": float(balance)
        })
    
    try:
        cursor = connection.cursor()
        query = """
            SELECT 
                COALESCE(SUM(hours_earned), 0) as earned_hours,
                COALESCE(SUM(CASE WHEN approval_status = 'Approved' THEN hours_to_clear_num ELSE 0 END), 0) as used_hours
            FROM time_off_records 
            WHERE LOWER(staff_name) = LOWER(%s)
        """
        cursor.execute(query, (staff_name,))
        result = cursor.fetchone()
        
        cursor.close()
        connection.close()
        
        if not result:
            return jsonify({"error": "No records found for this staff"}), 404
        
        earned_hours = float(result[0])
        used_hours = float(result[1])
        balance = earned_hours - used_hours
        
        return jsonify({
            "earned_hours": earned_hours,
            "used_hours": used_hours,
            "balance": balance
        })
        
    except Error as e:
        connection.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/staff/<staff_id>/extra_work", methods=["POST"])
def create_extra_work(staff_id):
    """Create a new extra work/earned hours entry for a staff member"""

    last_entry = find_last_entry(staff_id)
    data = request.get_json()

    if not data:
        return jsonify({"error": "No data provided"}), 400

    # required_fields = ["hours_earned", "date_earned"]
    required_fields = ["hours_to_clear_num", "start_date"]
    missing_fields = [field for field in required_fields if field not in data]
    if missing_fields:
        return jsonify({"error": f"Missing required fields: {missing_fields}"}), 400

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor()

        insert_query = """
            INSERT INTO time_off_records 
            (title, request_type, staff_name, supervisor_name, supervisor_email, responder_email,
             leave_type, hours_earned, date_earned, expiry_date, 
             leave_description, approval_status, approval_flag, 
             is_application, created_date, hours_to_clear_num)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Record time off",
            staff_id,
            data.get("supervisor_name", last_entry.get("supervisor_name", "")),
            data.get("supervisor_email", last_entry.get("supervisor_email", "")),
            data.get("responder_email", last_entry.get("responder_email", "")),
            "Extra Work",
            data.get("hours_earned"),
            data.get("date_earned"),
            data.get("expiry_date"),
            data.get("leave_description", ""),
            "Pending",
            2,
            0,
            datetime.datetime.now(),
            None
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

    except Error as e:
        connection.close()
        return jsonify({"error": f"Failed to create entry: {str(e)}"}), 500
     

@app.route("/api/staff/<staff_id>/time_off", methods=["POST"])
def create_time_off(staff_id):
    last_entry = find_last_entry(staff_id)
    data = request.get_json()

    if not data:
        return jsonify({"error": "No data provided"}), 400

    required_fields = ["hours_to_clear_num", "date_to_clear"]
    missing_fields = [field for field in required_fields if field not in data]
    if missing_fields:
        return jsonify({"error": f"Missing required fields: {missing_fields}"}), 400

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor()

        hours_str = data.get("hours_to_clear", "").lower()
        if hours_str == "full day":
            hours_to_clear_num = 8
        elif "am" in hours_str or "pm" in hours_str:
            hours_to_clear_num = 4
        else:
            hours_to_clear_num = int(str(data.get("hours_to_clear_num", "0")).replace(" Hours", ""))

        start_date = data.get("start_date", "")
        end_date = data.get("end_date", "")
        leave_duration_days = None
        if start_date and end_date:
            leave_duration_days = (
                datetime.datetime.strptime(end_date, "%Y-%m-%d").date() -
                datetime.datetime.strptime(start_date, "%Y-%m-%d").date()
            ).days

        balance_after_claim = -hours_to_clear_num

        insert_query = """
            INSERT INTO time_off_records 
            (title, request_type, hours_to_clear, staff_name, supervisor_name, supervisor_email, responder_email,
            leave_type, hours_earned, date_earned, expiry_date, 
            leave_description, approval_status, approval_flag, 
            is_application, created_date, hours_to_clear_num, start_date, end_date, leave_duration_days, balance_after_claim)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Apply for time off",
            data.get("hours_to_clear"),
            staff_id,
            data.get("supervisor_name", last_entry.get("supervisor_name", "")),
            data.get("supervisor_email", last_entry.get("supervisor_email", "")),
            data.get("responder_email", last_entry.get("responder_email", "")),
            "Time Off",
            None,
            None,
            None,
            None,
            "Pending",
            2,
            1,
            datetime.datetime.now(),
            hours_to_clear_num,
            start_date,
            end_date,
            leave_duration_days,
            balance_after_claim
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

    except Error as e:
        connection.close()
        return jsonify({"error": f"Failed to create entry: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(debug=True, port=8000)