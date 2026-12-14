import pytest
import mysql.connector
import app as caltracker_app


def _connect_db():
    return mysql.connector.connect(
        host=caltracker_app.db_host,
        user=caltracker_app.db_user,
        password=caltracker_app.db_pass,
        database=caltracker_app.db_name,
        charset="utf8mb4",
    )


def _fetch_one(conn, query, params=None):
    conn.commit()
    cur = conn.cursor(dictionary=True)
    cur.execute(query, params or ())
    row = cur.fetchone()
    cur.close()
    return row


def _fetch_all(conn, query, params=None):
    conn.commit()
    cur = conn.cursor(dictionary=True)
    cur.execute(query, params or ())
    rows = cur.fetchall()
    cur.close()
    return rows


def _exec(conn, query, params=None):
    cur = conn.cursor()
    cur.execute(query, params or ())
    conn.commit()
    cur.close()


@pytest.fixture
def client():
    """Uses the configured MySQL database directly and restores its previous state after each test."""
    db = _connect_db()

    # Backup existing rows so tests do not permanently alter your database
    saved_profiles = _fetch_all(db, "SELECT * FROM profile ORDER BY id")
    saved_foods = _fetch_all(db, "SELECT * FROM food ORDER BY id")
    saved_logs = _fetch_all(db, "SELECT * FROM daily_log ORDER BY id")

    # Seed clean test baseline
    _exec(db, "SET FOREIGN_KEY_CHECKS = 0")
    _exec(db, "TRUNCATE TABLE daily_log")
    _exec(db, "TRUNCATE TABLE food")
    _exec(db, "TRUNCATE TABLE profile")
    _exec(db, "SET FOREIGN_KEY_CHECKS = 1")

    _exec(
        db,
        """
        INSERT INTO profile (id, name, age, gender, height, weight, activity, target_calories, target_protein)
        VALUES (1, 'Testnutzer', 23, 'Weiblich', 168, 62.0, 'Mäßig aktiv', 2000, 130)
        """,
    )
    cur = db.cursor()
    cur.executemany(
        """
        INSERT INTO food (name, calories, protein, default_portion)
        VALUES (%s, %s, %s, %s)
        """,
        [
            ("Skyr natur", 62, 11.0, 150),
            ("Haferflocken", 372, 13.5, 60),
        ],
    )
    db.commit()
    cur.close()

    caltracker_app.app.config["TESTING"] = True
    caltracker_app.app.config["SECRET_KEY"] = "test-secret-key"

    try:
        with caltracker_app.app.test_client() as test_client:
            yield test_client, db
    finally:
        # Restore original database rows after test finishes
        _exec(db, "SET FOREIGN_KEY_CHECKS = 0")
        _exec(db, "TRUNCATE TABLE daily_log")
        _exec(db, "TRUNCATE TABLE food")
        _exec(db, "TRUNCATE TABLE profile")
        _exec(db, "SET FOREIGN_KEY_CHECKS = 1")

        if saved_profiles:
            cur = db.cursor()
            cur.executemany(
                """
                INSERT INTO profile (id, name, age, gender, height, weight, activity, target_calories, target_protein)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        p["id"],
                        p["name"],
                        p["age"],
                        p["gender"],
                        p["height"],
                        p["weight"],
                        p["activity"],
                        p["target_calories"],
                        p["target_protein"],
                    )
                    for p in saved_profiles
                ],
            )
            db.commit()
            cur.close()

        if saved_foods:
            cur = db.cursor()
            cur.executemany(
                """
                INSERT INTO food (id, name, calories, protein, default_portion)
                VALUES (%s, %s, %s, %s, %s)
                """,
                [
                    (f["id"], f["name"], f["calories"], f["protein"], f["default_portion"])
                    for f in saved_foods
                ],
            )
            db.commit()
            cur.close()

        if saved_logs:
            cur = db.cursor()
            cur.executemany(
                """
                INSERT INTO daily_log (id, food_id, meal, amount_g, date)
                VALUES (%s, %s, %s, %s, %s)
                """,
                [
                    (l["id"], l["food_id"], l["meal"], l["amount_g"], l["date"])
                    for l in saved_logs
                ],
            )
            db.commit()
            cur.close()

        db.close()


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
            "gender": "Weiblich",
            "height": "168",
            "weight": "60.5",
            "activity": "Sehr aktiv",
            "target_calories": "2100",
            "target_protein": "140",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    row = _fetch_one(db, "SELECT * FROM profile WHERE id = 1")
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
            "gender": "Weiblich",
            "height": "168",
            "weight": "62.0",
            "activity": "Mäßig aktiv",
            "target_calories": "2000",
            "target_protein": "130",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    row = _fetch_one(db, "SELECT target_calories, target_protein FROM profile WHERE id = 1")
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
            "gender": "Weiblich",
            "height": "168",
            "weight": "62.0",
            "activity": "Mäßig aktiv",
            "target_calories": "-500",
            "target_protein": "0",
        },
        follow_redirects=True,
    )
    row = _fetch_one(db, "SELECT target_calories, target_protein FROM profile WHERE id = 1")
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
    food = _fetch_one(db, "SELECT * FROM food WHERE name = %s", ("Magerquark",))
    assert food is not None
    assert food["calories"] == 67
    assert "Magerquark".encode("utf-8") in res.data


# FT-06: Edit and delete a food item
def test_ft06_edit_and_delete_food(client):
    test_client, db = client
    food = _fetch_one(db, "SELECT id FROM food WHERE name = %s", ("Skyr natur",))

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
    updated = _fetch_one(db, "SELECT * FROM food WHERE id = %s", (food["id"],))
    assert updated["name"] == "Skyr Vanille"
    assert updated["calories"] == 75

    res_del = test_client.post(
        f"/delete_food/{food['id']}",
        follow_redirects=True,
    )
    assert res_del.status_code == 200
    deleted = _fetch_one(db, "SELECT * FROM food WHERE id = %s", (food["id"],))
    assert deleted is None


# FT-07, FT-08 & FT-09: Log a meal (/add_log & /eintragen/<id>), calculate macros & check daily overview
def test_ft07_ft08_ft09_add_log_and_calculate_totals(client):
    test_client, db = client
    skyr = _fetch_one(db, "SELECT id FROM food WHERE name = %s", ("Skyr natur",))

    res_page = test_client.get(f"/eintragen/{skyr['id']}")
    assert res_page.status_code == 200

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
    log = _fetch_one(db, "SELECT * FROM daily_log WHERE date = %s", ("2026-12-09",))
    assert log is not None
    assert log["amount_g"] == 150
    assert log["meal"] == "Frühstück"

    overview = test_client.get("/?date=2026-12-09")
    assert overview.status_code == 200
    assert "Haferflocken".encode("utf-8") in overview.data
    assert b"558" in overview.data


# FT-10: Edit (/edit_log/<id>) and delete (/delete_log/<id>) a meal entry
def test_ft10_edit_and_delete_log(client):
    test_client, db = client
    food = _fetch_one(db, "SELECT id FROM food WHERE name = %s", ("Skyr natur",))
    _exec(
        db,
        "INSERT INTO daily_log (food_id, meal, amount_g, date) VALUES (%s, %s, %s, %s)",
        (food["id"], "Snacks", 100, "2026-12-09"),
    )
    log = _fetch_one(db, "SELECT id FROM daily_log LIMIT 1")

    res_edit = test_client.post(
        f"/edit_log/{log['id']}",
        data={"meal": "Abendessen", "amount": "200"},
        follow_redirects=True,
    )
    assert res_edit.status_code == 200
    edited = _fetch_one(db, "SELECT * FROM daily_log WHERE id = %s", (log["id"],))
    assert edited["meal"] == "Abendessen"
    assert edited["amount_g"] == 200

    res_del = test_client.post(f"/delete_log/{log['id']}", follow_redirects=True)
    assert res_del.status_code == 200
    assert _fetch_one(db, "SELECT * FROM daily_log WHERE id = %s", (log["id"],)) is None


# FT-11: Search foods
def test_ft11_search_food(client):
    test_client, _ = client
    res_hit = test_client.get("/lebensmittel?q=Skyr")
    assert res_hit.status_code == 200
    assert "Skyr natur".encode("utf-8") in res_hit.data
    assert "Haferflocken".encode("utf-8") not in res_hit.data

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