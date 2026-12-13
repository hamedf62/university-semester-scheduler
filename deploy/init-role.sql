\getenv app_password SCHEDULER_DB_PASSWORD
CREATE ROLE scheduler LOGIN PASSWORD :'app_password';
ALTER DATABASE scheduler OWNER TO scheduler;
