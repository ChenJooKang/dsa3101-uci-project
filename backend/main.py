from flask import Flask, jsonify
import pandas as pd

app = Flask(__name__)

DATA = "../data/processed/cleaned_time_off_data.csv"
df = pd.read_csv(DATA)

@app.route("/supervisors", methods=["GET"])
def get_supervisors():
    supervisors = (
        df[["supervisor_name"]]
        .dropna(subset=["supervisor_name"])
        .drop_duplicates()
        .to_dict(orient="records")
    )
    return jsonify(supervisors)

@app.route("/api/staff/<staff_name>/records", methods=["GET"])
def get_staff_records(staff_name):
    df["staff_name"] = df["staff_name"].astype(str).str.strip()
    records = df[df["staff_name"].str.lower() == staff_name.lower()]

    if records.empty:
        return jsonify({"error": "No records found for this staff"}), 404

    earned_hours = records["hours_earned"].fillna(0).sum()
    time_off_claims = records["hours_to_clear_num"].fillna(0).sum()

    return jsonify({
        "earned_hours": earned_hours,
        "time_off_claims": time_off_claims
    })

@app.route("/api/staff/<staff_name>/balance", methods=["GET"])
def get_staff_balance(staff_name):
    records = df[df["staff_name"].str.lower() == staff_name.lower()]

    if records.empty:
        return jsonify({"error": "No records found for this staff"}), 404

    earned_hours = records["hours_earned"].fillna(0).sum()
    used_hours = records["hours_to_clear_num"].fillna(0).sum()
    balance = earned_hours - used_hours

    return jsonify({
        "earned_hours": earned_hours,
        "used_hours": used_hours,
        "balance": balance
    })

if __name__ == "__main__":
    app.run(debug=True, port=8000)
