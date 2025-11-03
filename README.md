**Running the Frontend Locally**

Docker offers a way to set up both backend and frontend systems in the correct order with just one command.
Run the following commands in a terminal from this path C:\where_you_downloaded_the_repo\dsa3101-2510-uci-04:

```
docker compose down -v #to stop and remove existing containers
docker compose up -d --build
```

**Using the Application (Step-by-Step)**

<img width="632" height="604" alt="Screenshot 2025-11-03 at 8 30 04 PM" src="https://github.com/user-attachments/assets/d2a71dd5-2274-4420-8edd-bcbb97c38a8c" />

1. Open the frontend webpage on your browser using the URL: http://localhost:8501
2. Open another tab on your browser to go to the following URL in the frontend sidebar, http://localhost:8000.
3. Click on the register tab to register yourself as a user. Enter your username, password and select your role: Staff, Supervisor, or Admin.
Take note that the user registered should exists in the database (e/g Staff 5, Staff 10). Password can set as you wish, but ensure that the username and password registered and logged in is the same, for login to be successful.
4. Go back to the frontend webpage and log in with your registered credentials. 
5. The app will route you to the correct interface based on the registered role settings.
To be able to see all 3 interfaces at once, register as an 'Admin' and login in http://localhost:8501 to view. Whereas, if registered as 'Supervisor', you will only be able to see 'Staff' and 'Supervisor' interfaces, and if registered as 'Staff', you are only limited to access 'Staff' interface. 
