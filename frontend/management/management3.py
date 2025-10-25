import requests

BASE_URL = "http://localhost:8000"

# 1️⃣ Log in to backend
login_payload = {"username": "admin", "password": "yourpassword"}
session = requests.Session()  # maintains cookies between requests
res = session.post(f"{BASE_URL}/login", data=login_payload)

print("Login response:", res.status_code)
print(res.text[:200])  # show the first part of HTML page

# 2️⃣ Access a protected route (requires role)
api_res = session.get(f"{BASE_URL}/api/management/statistics")

print("Protected route status:", api_res.status_code)
print("Response JSON:", api_res.json() if api_res.ok else api_res.text)
