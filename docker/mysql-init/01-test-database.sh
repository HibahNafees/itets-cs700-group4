#!/bin/bash
# Runs once on first container start (empty data volume):
#  * creates the separate pytest database and gives the admin user full rights on it
#  * creates the restricted app user (SELECT/INSERT/UPDATE/DELETE only — no DROP, TRUNCATE, ALTER)
#  * creates the scratch database used by scripts/restore_test.sh (admin user only)
set -euo pipefail
TEST_DB="${MYSQL_TEST_DATABASE:-itets_test}"
mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" <<SQL
CREATE DATABASE IF NOT EXISTS \`${TEST_DB}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
GRANT ALL PRIVILEGES ON \`${TEST_DB}\`.* TO '${MYSQL_USER}'@'%';
CREATE DATABASE IF NOT EXISTS \`itets_restore\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
GRANT ALL PRIVILEGES ON \`itets_restore\`.* TO '${MYSQL_USER}'@'%';
CREATE USER IF NOT EXISTS '${DB_APP_USER}'@'%' IDENTIFIED BY '${DB_APP_PASSWORD}';
GRANT SELECT, INSERT, UPDATE, DELETE ON \`${MYSQL_DATABASE}\`.* TO '${DB_APP_USER}'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON \`${TEST_DB}\`.* TO '${DB_APP_USER}'@'%';
FLUSH PRIVILEGES;
SQL
