import sqlite3
import pytest
import app as caltracker_app


class NonClosingConnection:
    """Wrapper to prevent app.py from closing the in-memory database after a request."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


@pytest.fixture
def client(monkeypatch):
    raw_conn = sqlite3.connect(":memory:")
    raw_conn.row_factory = sqlite3.Row
    raw_conn.execute("PRAGMA foreign_keys = ON;")

    # Create tables according to the ERD (FT-14)
    raw_conn.executescript(
        """
        CREATE TABLE profile (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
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
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name VARCHAR(100) NOT NULL UNIQUE,
            calories INT NOT NULL,
            protein DECIMAL(6,2) NOT NULL,
            default_portion INT
        );

        CREATE TABLE daily_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_id INT NOT NULL,
            meal VARCHAR(50) NOT NULL,
            amount_g INT NOT NULL,
            date DATE NOT NULL,
            FOREIGN KEY (food_id) REFERENCES food(id) ON DELETE CASCADE
        );

        INSERT INTO profile (name, age, gender, height, weight, activity, target_calories, target_protein)
        VALUES ('Testnutzer', 23, 'weiblich', 168, 62.0, 'Moderat', 2000, 130);

        INSERT INTO food (name, calories, protein, default_portion)
        VALUES ('Skyr natur', 62, 11.0, 150),
               ('Haferflocken', 372, 13.5, 60);
        """
    )
    raw_conn.commit()

    wrapped_conn = NonClosingConnection(raw_conn)

    # Redirect the database connection helper in app.py to the test database
    for fn_name in ("get_db", "get_db_connection", "connect_db"):
        if hasattr(caltracker_app, fn_name):
            monkeypatch.setattr(caltracker_app, fn_name, lambda: wrapped_conn)

    caltracker_app.app.config["TESTING"] = True
    caltracker_app.app.config["SECRET_KEY"] = "test-secret-key"

    with caltracker_app.app.test_client() as test_client:
        yield test_client, raw_conn

    raw_conn.close()


# FT-01 & FT-02: Load profile (/profil & /profil.html), update details & set daily targets
def test_ft01_ft02_update_profile_and_goals(client):
    test_client, db = client
    assert test_client.get("/profil").status_code == 200
    assert test_client.get("/profil.html").status_code == 200

    res = test_client.post(
        "/profil",
        data={
            "name": "Ikra",
            "age": "23",
            "gender": "weiblich",
            "height": "168",
            "weight": "60.5",
            "activity": "Aktiv",
            "target_calories": "2100",
            "target_protein": "140",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    row = db.execute("SELECT * FROM profile WHERE id = 1").fetchone()
    assert row["name"] == "Ikra"
    assert row["target_calories"] == 2100
    assert row["target_protein"] == 140


# Test target suggestion via /profil/vorschlag
def test_profile_suggestion_route(client):
    test_client, db = client
    res = test_client.post(
        "/profil/vorschlag",
        data={
            "name": "Testnutzer",
            "age": "23",
            "gender": "weiblich",
            "height": "168",
            "weight": "62.0",
            "activity": "Moderat",
            "target_calories": "2000",
            "target_protein": "130",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    row = db.execute("SELECT target_calories, target_protein FROM profile WHERE id = 1").fetchone()
    assert row["target_calories"] > 0
    assert row["target_protein"] > 0


# FT-03: Reject invalid target values
def test_ft03_reject_invalid_goals(client):
    test_client, db = client
    test_client.post(
        "/profil",
        data={
            "name": "Testnutzer",
            "age": "23",
            "gender": "weiblich",
            "height": "168",
            "weight": "62.0",
            "activity": "Moderat",
            "target_calories": "-500",
            "target_protein": "0",
        },
        follow_redirects=True,
    )
    row = db.execute("SELECT target_calories, target_protein FROM profile WHERE id = 1").fetchone()
    assert row["target_calories"] == 2000
    assert row["target_protein"] == 130


# FT-04 & FT-05: Add a new food item + verify user feedback
def test_ft04_ft05_add_food_and_feedback(client):
    test_client, db = client
    res = test_client.post(
        "/add_food",
        data={
            "name": "Magerquark",
            "calories": "67",
            "protein": "12.0",
            "default_portion": "250",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    food = db.execute("SELECT * FROM food WHERE name = 'Magerquark'").fetchone()
    assert food is not None
    assert food["calories"] == 67
    assert b"Magerquark" in res.data


# FT-06: Edit and delete a food item
def test_ft06_edit_and_delete_food(client):
    test_client, db = client
    food = db.execute("SELECT id FROM food WHERE name = 'Skyr natur'").fetchone()

    # Edit food item
    res_edit = test_client.post(
        f"/edit_food/{food['id']}",
        data={
            "name": "Skyr Vanille",
            "calories": "75",
            "protein": "9.5",
            "default_portion": "150",
        },
        follow_redirects=True,
    )
    assert res_edit.status_code == 200
    updated = db.execute("SELECT * FROM food WHERE id = ?", (food["id"],)).fetchone()
    assert updated["name"] == "Skyr Vanille"
    assert updated["calories"] == 75

    # Delete food item
    res_del = test_client.post(
        f"/delete_food/{food['id']}",
        follow_redirects=True,
    )
    assert res_del.status_code == 200
    deleted = db.execute("SELECT * FROM food WHERE id = ?", (food["id"],)).fetchone()
    assert deleted is None


# FT-07, FT-08 & FT-09: Log a meal (/add_log & /eintragen/<id>), calculate macros & check daily overview
def test_ft07_ft08_ft09_add_log_and_calculate_totals(client):
    test_client, db = client
    skyr = db.execute("SELECT id FROM food WHERE name = 'Skyr natur'").fetchone()

    # Check direct log form by food_id
    res_page = test_client.get(f"/eintragen/{skyr['id']}")
    assert res_page.status_code == 200

    # Log 150 g rolled oats via /add_log
    res = test_client.post(
        "/add_log",
        data={
            "food_name": "Haferflocken",
            "amount": "150",
            "meal": "Frühstück",
            "date": "2026-12-09",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    log = db.execute("SELECT * FROM daily_log WHERE date = '2026-12-09'").fetchone()
    assert log is not None
    assert log["amount_g"] == 150
    assert log["meal"] == "Frühstück"

    # Fetch daily overview for that date
    overview = test_client.get("/?date=2026-12-09")
    assert overview.status_code == 200
    assert b"Haferflocken" in overview.data
    assert b"558" in overview.data


# FT-10: Edit (/edit_log/<id>) and delete (/delete_log/<id>) a meal entry
def test_ft10_edit_and_delete_log(client):
    test_client, db = client
    food = db.execute("SELECT id FROM food WHERE name = 'Skyr natur'").fetchone()
    db.execute(
        "INSERT INTO daily_log (food_id, meal, amount_g, date) VALUES (?, 'Snack', 100, '2026-12-09')",
        (food["id"],),
    )
    db.commit()
    log = db.execute("SELECT id FROM daily_log").fetchone()

    # Edit log entry
    res_edit = test_client.post(
        f"/edit_log/{log['id']}",
        data={"meal": "Abendessen", "amount": "200"},
        follow_redirects=True,
    )
    assert res_edit.status_code == 200
    edited = db.execute("SELECT * FROM daily_log WHERE id = ?", (log["id"],)).fetchone()
    assert edited["meal"] == "Abendessen"
    assert edited["amount_g"] == 200

    # Delete log entry
    res_del = test_client.post(f"/delete_log/{log['id']}", follow_redirects=True)
    assert res_del.status_code == 200
    assert db.execute("SELECT * FROM daily_log WHERE id = ?", (log["id"],)).fetchone() is None


# FT-11: Search foods
def test_ft11_search_food(client):
    test_client, _ = client
    res_hit = test_client.get("/lebensmittel?q=Skyr")
    assert res_hit.status_code == 200
    assert b"Skyr natur" in res_hit.data
    assert b"Haferflocken" not in res_hit.data

    res_empty = test_client.get("/lebensmittel?q=NichtVorhandenXYZ")
    assert res_empty.status_code == 200
    assert "Keine Lebensmittel gefunden".encode("utf-8") in res_empty.data


# FT-12 & FT-13: Date navigation & Bootstrap 5 markup presence
def test_ft12_ft13_date_navigation_and_bootstrap_ui(client):
    test_client, _ = client
    res = test_client.get("/?date=2026-12-08")
    assert res.status_code == 200
    assert b"bootstrap@5.3.3" in res.data
    assert b"progress-bar" in res.data
    assert b"bottomnav" in res.data