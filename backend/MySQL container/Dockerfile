# Use official MySQL image as base
FROM mysql:8.0-debian

# Set environment variables for MySQL root password and default database
#ENV MYSQL_ROOT_PASSWORD=password
#ENV MYSQL_DATABASE=uci

COPY my.cnf /etc/mysql/my.cnf

#Create directories for UCI dataset
RUN apt update 
RUN mkdir /uci 
RUN cd /uci

#Might need to do this? idk
#RUN cat sakila-db/sakila-schema.sql sakila-db/sakila-data.sql > /docker-entrypoint-initdb.d/01-sakila.sql

# Expose MySQL port
EXPOSE 3306