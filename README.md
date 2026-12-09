# Kalorien- & Proteinzähler (`schoolProject_caltracker`)

Eine **responsive Webanwendung** auf Basis von **Python (Flask)**, **MySQL / MariaDB** und **Bootstrap 5.3**, mit der tägliche Kalorien- und Proteinziele verfolgt, eigene Lebensmittel verwaltet und Mahlzeiten protokolliert werden können.

---

## Funktionen

- **Tagesübersicht & Datumsnavigation:** Übersicht der konsumierten Kalorien und Proteine inklusive Fortschrittsbalken, Rest-/Überschussanzeige und Navigation zwischen verschiedenen Tagen.
- **Mahlzeiten erfassen & verwalten:** Einträge nach Mahlzeit (`Frühstück`, `Mittagessen`, `Abendessen`, `Snack`) und Gramm-Menge erfassen, bearbeiten oder löschen – inklusive Schnellauswahl.
- **Lebensmitteldatenbank:** Eigene Lebensmittel mit Nährwerten pro 100 g und optionaler Standardportion anlegen, durchsuchen, bearbeiten und löschen.
- **Profil & Zielberechnung:** Persönliche Daten pflegen, individuelle Kalorien- und Proteinziele festlegen oder einen berechneten Zielvorschlag übernehmen.
- **Responsive Oberfläche:** Optimiert für Desktop und Smartphone (mit Bottom-Navigation) auf Basis von Bootstrap 5.3 und Bootstrap Icons.

---

## Projektstruktur

```text
schoolProject_caltracker/
├── app.py                 # Flask-Anwendung, Routen & Datenbanklogik
├── requirements.txt       # Python-Abhängigkeiten
├── README.md              # Projektdokumentation & Installationsanleitung
├── static/
│   └── style.css          # Eigenes Styling & Bootstrap-5-Anpassungen
├── templates/
│   ├── base.html          # Basis-Layout (Topbar, Mobile-Bottomnav, Flash-Messages)
│   ├── index.html         # Tagesübersicht & Schnellerfassung
│   ├── lebensmittel.html  # Lebensmittelverwaltung & Suche
│   ├── profil.html        # Profil & Tagesziele
│   ├── add_log.html       # Mahlzeiteneintrag hinzufügen
│   ├── edit_log.html      # Mahlzeiteneintrag bearbeiten
│   └── delete_log.html    # Löschbestätigung für Einträge
└── tests/
    └── test.py            # Automatisierte Funktionstests (pytest)
```

---

## Voraussetzungen

- **Python 3.10+**
- **MySQL** oder **MariaDB** Server (z. B. lokal über XAMPP, Laragon oder einen nativen MySQL-Dienst)
- **pip** (Python-Paketmanager)

---

## Schritt-für-Schritt-Installation & Start

### 1. Repository klonen und in das Projektverzeichnis wechseln
```bash
git clone <repository-url>
cd schoolProject_caltracker
```

### 2. Virtuelle Umgebung erstellen und aktivieren
```bash
python -m venv .venv

# Linux / macOS:
source .venv/bin/activate

# Windows (PowerShell / CMD):
.venv\Scripts\activate
```

### 3. Abhängigkeiten installieren (`requirements.txt`)
Stelle sicher, dass in deiner `requirements.txt` mindestens folgende Pakete enthalten sind:
```txt
Flask>=3.0.0
mysql-connector-python>=9.0.0
pytest>=8.0.0
```
Installiere alle Pakete mit:
```bash
pip install -r requirements.txt
```

### 4. MySQL- / MariaDB-Datenbank einrichten
1. Starte deinen lokalen MySQL-/MariaDB-Server.
2. Erstelle eine neue Datenbank (z. B. `caltracker`) und lege die Tabellen gemäß dem ER-Modell an:

```sql
CREATE DATABASE IF NOT EXISTS caltracker
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE caltracker;

CREATE TABLE profile (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    age INT NOT NULL,
    gender VARCHAR(20) NOT NULL,
    height INT NOT NULL,
    weight DECIMAL(5,1) NOT NULL,
    activity VARCHAR(50) NOT NULL,
    target_calories INT NOT NULL,
    target_protein INT NOT NULL
);

CREATE TABLE food (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    calories INT NOT NULL,
    protein DECIMAL(6,2) NOT NULL,
    default_portion INT
);

CREATE TABLE daily_log (
    id INT AUTO_INCREMENT PRIMARY KEY,
    food_id INT NOT NULL,
    meal VARCHAR(50) NOT NULL,
    amount_g INT NOT NULL,
    date DATE NOT NULL,
    CONSTRAINT fk_daily_log_food
        FOREIGN KEY (food_id) REFERENCES food(id)
        ON DELETE CASCADE
);
```

3. Hinterlege deine MySQL-Zugangsdaten (Host, Benutzer, Passwort, Datenbankname) in `app.py` bzw. in deiner `.env`-Konfiguration.

### 5. Anwendung starten
```bash
python app.py
```
Die Webanwendung ist anschließend im Browser unter **`http://127.0.0.1:5000`** erreichbar.

---

## Automatisierte Funktionstests

Die Funktionstests (`FT-01` bis `FT-14`) decken alle zentralen User Stories (Profilverwaltung, Tagesziele, Lebensmittel-CRUD, Mahlzeitenerfassung, Nährwertberechnung, Suche, Datumsnavigation und Bootstrap-5-UI) ab und laufen isoliert gegen eine In-Memory-Testdatenbank:

```bash
pytest -v
```