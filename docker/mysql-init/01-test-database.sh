#!/bin/bash
# Runs once on first container start: creates the separate pytest database
# and gives the app user the same rights on it as on the main database.
set -euo pipefail
TEST_DB="${MYSQL_TEST_DATABASE:-itets_test}"
mysql -uroot -p"${MYSQL_ROOT_PASSWORD}" <<SQL
CREATE DATABASE IF NOT EXISTS \`${TEST_DB}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
GRANT ALL PRIVILEGES ON \`${TEST_DB}\`.* TO '${MYSQL_USER}'@'%';
FLUSH PRIVILEGES;
SQL
