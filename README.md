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
