# dsa3101-2510-uci-04

## To run the full application

1. Clone the repository
```
git clone https://github.com/vincentgoh0902/dsa3101-2510-uci-04.git
cd dsa3101-2510-uci-04
```

2. Build and start all services
```
docker compose up --build -d
```


## Backend
- For now, it looks like we just need MySQL for backend, so we will just write one Dockerfile for that
- If it turns out we need to use both MySQL and python together, docker compose file (see the docker file with long name) will set up both the MySQL and python containers and then connect them


### How to set up and view MySQL Database

1. Start the MySQL container
- Run **Docker Desktop**
- Open terminal and navigate to MySQL container directory
```
cd backend/'MySQL container'
```
- Build and start container
```
docker compose up -d --build
```

2. Import cleaned data into MySQL
- Once the container is running, access MySQL Container:
```
docker exec -it uci-db bash
```
- Log in to MySQL:
```
mysql -u root -p
```
- Key in `password`
- Run import script:
```
SOURCE /var/lib/mysql-files/import_cleaned_data.sql;
```
- Creates two tables: `time_off_records` and `earned_claim_status`
- Loaded cleaned CSV data from `exports/`

3. Connect using MySQL Workbench
- Open MySQL Workbench
- Click the `+` icon next to *MySQL Connections*
- Configure the connection as follows:
  - Connection Name: UCI Time Off DB
  - Hostname: `localhost`
  - Port: `5003`
  - Username: `root`
  - Password: `password`
- Click Test Connection --> it should say *"Successfully made the MySQL connection"*
- Click **OK** to save the connection and then open it  
- Once inside the db on MySQL Workbench, remember to run `USE uci` first before running any queries
 
## Data Cleaning and Feature Engineering

The raw OTS data contained inconsistent column names, mixed date formats, and textual descriptions for time-off duration.  
The data cleaning process standardised and transformed the file into two structured datasets used for database loading and API development.

### Outputs
- `cleaned_time_off_data.csv` - cleaned and standardised transactional data (earned and claimed records)
- `earned_claim_status.csv` - summarised earned vs claimed balances with expiry and usage status

### Key Transformations
- Renamed and standardised column names to lowercase snake_case
- Converted textual durations (eg. "Full Day", "Half Day") into numeric hours (`hours_to_clear_num`)
- Parsed inconsistent date formats (mixed DMY/MDY) into uniform datetime objects
- Added derived columns for balance, claim tracking, and expiry calculations
- Implemented FIFO matching between earned and claimed records to simulate how time-off is consumed
- Classified each record according to its status (eg. Fully Claimed Before Expiry, Expired Unused, Unclaimed Still Valid)

### Engineered Columns
| Column | Description |
| ------- | ------------ |
| `hours_to_clear_num` | Numeric representation of time-off duration (eg. 4 or 8 hours) |
| `leave_duration_days` | Number of calendar days between start and end dates |
| `cumulative_balance` | Running total of available time-off per staff member |
| `remaining_hours` | Remaining balance after matching claims |
| `claim_status` | Summary label of each earned record’s usage and expiry outcome |

The full implementation can be found in `backend/data_cleaning.ipynb`.

## Frontend

The frontend is built with Streamlit, providing an interactive web interface for staff, supervisors, and management to manage and review time-off requests.

### How to Run the Frontend

1. Set up and activate a virtual environment

2. Open terminal and navigate to the frontend directory
```
cd frontend
```
3. Create and activate a virtual environment
```
python3 -m venv .venv
source .venv/bin/activate      # For macOS / Linux
(For Windows: use .venv\Scripts\activate instead)
```
4. Install dependencies
Make sure the required Python libraries are installed
```
pip install -r requirements.txt
```
5. Ensure the backend is running. The frontend connects to the backend API (default: http://localhost:8000)
Make sure the Flask backend and MySQL database are both running before launching Streamlit.

6. Run the Streamlit application
```
streamlit run combined.py
```

7. Access the application.
The app will automatically open in your default browser. If not, manually go to http://localhost:8501

8. Stop the server
To stop the app, press Ctrl + C in the terminal
