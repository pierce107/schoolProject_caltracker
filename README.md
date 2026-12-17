# Kalorien- & Proteinzähler

Eine einfache Webanwendung (**Flask + MySQL/MariaDB + Bootstrap 5**) zum Verwalten eigener Lebensmittel, Erfassen von Mahlzeiten und Verfolgen täglicher Kalorien- und Proteinziele.

## Voraussetzungen

- **Python 3**
- **MySQL** oder **MariaDB**

## Installation & Einrichtung

### 1. Projekt öffnen & Virtual Environment anlegen

```bash
cd ~/Github/schoolProject_caltracker
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install flask mysql-connector-python
```

### 2. Datenbank & Benutzer anlegen

MariaDB/MySQL starten (falls noch nicht aktiv):

```bash
sudo systemctl start mariadb
```

Mit `sudo mysql` anmelden und folgende Befehle ausführen:

```sql
CREATE DATABASE IF NOT EXISTS meine_datenbank
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'caluser'@'localhost' IDENTIFIED BY 'calpass123';
GRANT ALL PRIVILEGES ON meine_datenbank.* TO 'caluser'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

### 3. Tabellen & Standardprofil anlegen

```bash
mysql -u caluser -pcalpass123 meine_datenbank
```

```sql
CREATE TABLE IF NOT EXISTS profile (
  id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(100) DEFAULT 'Max Mustermann',
  target_calories INT DEFAULT 2400,
  target_protein INT DEFAULT 150,
  age INT DEFAULT 28,
  gender VARCHAR(20) DEFAULT 'Männlich',
  height INT DEFAULT 182,
  weight FLOAT DEFAULT 80,
  activity VARCHAR(50) DEFAULT 'Mäßig aktiv',
  PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS food (
  id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(100) NOT NULL UNIQUE,
  calories INT NOT NULL,
  protein FLOAT NOT NULL,
  default_portion INT DEFAULT NULL,
  PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS daily_log (
  id INT NOT NULL AUTO_INCREMENT,
  food_id INT NOT NULL,
  meal VARCHAR(50) NOT NULL,
  amount_g INT NOT NULL DEFAULT 100,
  date DATE NOT NULL,
  PRIMARY KEY (id),
  KEY food_id (food_id),
  CONSTRAINT daily_log_ibfk_1 FOREIGN KEY (food_id) REFERENCES food (id) ON DELETE CASCADE
);

INSERT INTO profile (id) VALUES (1);
EXIT;
```

### 4. Zugangsdaten in `app.py` prüfen

In `get_db()` müssen die Zugangsdaten mit dem angelegten Benutzer übereinstimmen:

```python
def get_db():
    if 'db' not in g:
        g.db = mysql.connector.connect(
            host='localhost',
            user='caluser',
            password='calpass123',
            database='meine_datenbank',
            charset='utf8mb4',
        )
    return g.db
```

## Anwendung starten

```bash
source venv/bin/activate
python app.py
```

Danach die angezeigte Adresse (z. B. `http://127.0.0.1:5000`) im Browser öffnen.

## Tests ausführen (optional)

1. `pytest` installieren (falls noch nicht vorhanden):

   ```bash
   pip install pytest
   ```

2. In `tests/test.py` sicherstellen, dass bei `mysql.connector.connect(...)` ebenfalls `user='caluser'`, `password='calpass123'` und `database='meine_datenbank'` eingetragen sind (nicht `root`).

3. Tests aus dem Hauptordner starten:

   ```bash
   python -m pytest -v tests/test.py
   ```