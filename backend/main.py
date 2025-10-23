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
                start_time,
                end_time,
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

@app.route("/api/staff/<staff_name>/balance", methods=["GET"])
def get_staff_balance(staff_name):
    connection = get_db_connection()
    
    if not connection:
        # Fallback to CSV
        records = df[df["staff_name"].str.lower() == staff_name.lower()]
        
        if records.empty:
            return jsonify({"error": "No records found for this staff"}), 404
        
        earned = records[
            (records["request_type"].str.contains("Record", case=False, na=False)) &
            (records["approval_status"] == "Approved")
        ].copy()

        claims = records[
            (records["request_type"].str.contains("Apply", case=False, na=False)) &
            (records["approval_status"] == "Approved")
        ].copy()
    else:
        try:
            cursor = connection.cursor(dictionary=True)

            # Earned (approved extra work)
            cursor.execute("""
                SELECT date_earned, expiry_date, hours_earned
                FROM time_off_records
                WHERE LOWER(staff_name) = LOWER(%s)
                  AND request_type = 'Record time off'
                  AND approval_status = 'Approved'
                ORDER BY expiry_date ASC
            """, (staff_name,))
            earned = pd.DataFrame(cursor.fetchall())

            # Claimed (approved time off)
            cursor.execute("""
                SELECT start_date, hours_to_clear_num
                FROM time_off_records
                WHERE LOWER(staff_name) = LOWER(%s)
                  AND request_type = 'Apply for time off'
                  AND approval_status = 'Approved'
                ORDER BY start_date ASC
            """, (staff_name,))
            claims = pd.DataFrame(cursor.fetchall())

            cursor.close()
            connection.close()

        except Error as e:
            if connection.is_connected():
                connection.close()
            return jsonify({"error": f"Database query failed: {e}"}), 500
            
    if earned.empty:
        return jsonify({
            "earned_hours": 0,
            "used_hours": 0,
            "remaining_hours": 0,
            "expired_hours": 0,
            "fifo_breakdown": []
        })

    earned["remaining_hours"] = earned["hours_earned"].fillna(0)
    earned["expiry_date"] = pd.to_datetime(earned["expiry_date"], errors="coerce")

    used_total = 0
    results = []
    today = datetime.datetime.now().date()

    if not claims.empty:
        for _, claim in claims.iterrows():
            hours_to_clear = claim["hours_to_clear_num"]
            claim_date = claim["start_date"]

            for idx, row in earned.iterrows():
                if hours_to_clear <= 0:
                    break
                if pd.notna(row["expiry_date"]) and claim_date > row["expiry_date"]:
                    continue  # expired
                if earned.at[idx, "remaining_hours"] > 0:
                    deduct = min(earned.at[idx, "remaining_hours"], hours_to_clear)
                    earned.at[idx, "remaining_hours"] -= deduct
                    hours_to_clear -= deduct
                    used_total += deduct
                    results.append({
                        "date_earned": str(row["date_earned"]),
                        "expiry_date": str(row["expiry_date"]),
                        "hours_deducted": deduct,
                        "remaining_hours_after": earned.at[idx, "remaining_hours"]
                    })

    earned_total = earned["hours_earned"].sum()
    remaining_total = earned["remaining_hours"].sum()

    # expired (unused past expiry)
    expired = earned[
        (earned["remaining_hours"] > 0) &
        (earned["expiry_date"].notna()) &
        (earned["expiry_date"].dt.date < today)
    ]
    expired_total = expired["remaining_hours"].sum()

    # valid (still claimable)
    claimable_total = remaining_total - expired_total

    return jsonify({
        "earned_hours": float(earned_total),
        "used_hours": float(used_total),
        "remaining_hours": float(remaining_total),
        "expired_hours": float(expired_total),
        "claimable_hours": float(claimable_total),
        "fifo_breakdown": results
    })                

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
            hours_earned, date_earned, expiry_date, 
            leave_description, approval_status, approval_flag, 
            is_application, created_date, hours_to_clear_num, start_time, end_time)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Record time off",
            staff_id,
            data.get("supervisor_name", last_entry.get("supervisor_name", "")),
            data.get("supervisor_email", last_entry.get("supervisor_email", "")),
            data.get("responder_email", last_entry.get("responder_email", "")),
            data.get("hours_earned"),
            data.get("date_earned"),
            data.get("expiry_date"),
            data.get("leave_description", ""),
            "Pending",
            2,
            0,
            datetime.datetime.now(),
            None,
            data.get("start_time"),
            data.get("end_time")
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

        # Daily capacity check
        MAX_DAILY_TIME_OFF = 2  

        if start_date:
            cursor.execute("""
                SELECT COUNT(*) AS count
                FROM time_off_records
                WHERE start_date = %s
                  AND approval_status IN ('Pending', 'Approved')
            """, (start_date,))
            result = cursor.fetchone()

            if result and result["count"] >= MAX_DAILY_TIME_OFF:
                cursor.close()
                connection.close()
                return jsonify({
                    "error": f"Time-off limit reached for {start_date}. "
                             f"Maximum {MAX_DAILY_TIME_OFF} requests allowed per day."
                }), 400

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
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Apply for time off",
            data.get("hours_to_clear"),
            staff_id,
            data.get("supervisor_name", last_entry.get("supervisor_name", "")),
            data.get("supervisor_email", last_entry.get("supervisor_email", "")),
            data.get("responder_email", last_entry.get("responder_email", "")),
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
            balance_after_claim,
            data.get("start_time"),
            data.get("end_time")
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

@app.route("/api/staff/<staff_name>/cancel", methods=["PATCH"])
def cancel_pending_request(staff_name):
    data = request.get_json()
    if not data:
        return jsonify({"error": "Missing JSON body"}), 400

    request_type = data.get("request_type")
    created_date = data.get("created_date")
    leave_description = data.get("leave_description", "")

    if not request_type or not created_date:
        return jsonify({"error": "Missing 'request_type' or 'created_date'"}), 400

    connection = get_db_connection()
    if not connection:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        cursor = connection.cursor(dictionary=True)

        # Check if record exists and if status is pending
        cursor.execute("""
            SELECT approval_status 
            FROM time_off_records
            WHERE LOWER(staff_name) = LOWER(%s)
              AND request_type = %s
              AND created_date = %s
              AND COALESCE(leave_description, '') = %s
        """, (staff_name, request_type, created_date, leave_description))
        record = cursor.fetchone()

        if not record:
            cursor.close()
            connection.close()
            return jsonify({"error": "Record not found"}), 404

        if record["approval_status"].lower() != "pending":
            cursor.close()
            connection.close()
            return jsonify({"error": "Only pending requests can be cancelled"}), 400

        # Update status to cancelled
        cursor.execute("""
            UPDATE time_off_records
            SET approval_status = 'Cancelled'
            WHERE LOWER(staff_name) = LOWER(%s)
              AND request_type = %s
              AND created_date = %s
              AND COALESCE(leave_description, '') = %s
              AND approval_status = 'Pending'
        """, (staff_name, request_type, created_date, leave_description))
        connection.commit()

        cursor.close()
        connection.close()

        return jsonify({
            "message": f"Cancelled {request_type} entry created on {created_date}"
        }), 200

    except Error as e:
        if connection.is_connected():
            connection.close()
        return jsonify({"error": f"Failed to cancel record: {e}"}), 500


if __name__ == "__main__":
    app.run(debug=True, port=8000)