# dsa3101-2510-uci-04

## Backend
- For now, it looks like we just need MySQL for backend, so we will just write one Dockerfile for that
- If it turns out we need to use both MySQL and python together, docker compose file (see the docker file with long name) will set up both the MySQL and python containers and then connect them


### How to run MySQL container
- Run docker desktop
- Target `MySQL container` directory using your terminal
```
docker compose up -d

docker exec -it uci-db bash

mysql -u root -p
```
- Type the password and hit Enter (you can find the password in the .env file)
- Launch MySQL Workbench
- Click the `+` button beside 'MySQL connections'
  - Set 'port' to the one defined in the .yml file (should be 5002)
 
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

