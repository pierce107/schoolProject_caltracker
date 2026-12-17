from decimal import ROUND_HALF_UP, Decimal
import math
import os
from datetime import date, datetime, timedelta

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, url_for)
import mysql.connector

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-bitte-aendern')

db_host = os.environ.get('DB_HOST', 'localhost')
db_user = os.environ.get('DB_USER', 'root')
db_pass = os.environ.get('DB_PASS', '')
db_name = os.environ.get('DB_NAME', 'meine_datenbank')

meals = ['Frühstück', 'Mittagessen', 'Abendessen', 'Snacks']
genders = ['Männlich', 'Weiblich', 'Divers']
activities = [
    ('Wenig aktiv', 'Überwiegend sitzend'),
    ('Mäßig aktiv', '1–3 Trainings / Woche'),
    ('Sehr aktiv', '4+ Trainings / Woche'),
]
months = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli',
          'August', 'September', 'Oktober', 'November', 'Dezember']
weekdays = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag',
            'Samstag', 'Sonntag']

pal = {'Wenig aktiv': 1.4, 'Mäßig aktiv': 1.6, 'Sehr aktiv': 1.8}
protein_per_kg = {'Wenig aktiv': 1.6, 'Mäßig aktiv': 1.8, 'Sehr aktiv': 2.0}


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


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop('db', None)
    if db is not None and db.is_connected():
        db.close()


def calc_kcal(calories, amount_g):
    return int((Decimal(calories) * amount_g / 100).quantize(Decimal(1), ROUND_HALF_UP))


def calc_protein(protein, amount_g):
    return float((Decimal(str(protein)) * amount_g / 100).quantize(Decimal('0.1'), ROUND_HALF_UP))


def parse_number(raw):
    if raw is None:
        return None
    raw = str(raw).strip().replace(',', '.')
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def parse_int(raw):
    value = parse_number(raw)
    if value is None or value != int(value):
        return None
    return int(value)


def parse_date(raw):
    try:
        return datetime.strptime(raw, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return date.today()


def de_int(value):
    return f'{int(value):,}'.replace(',', '.')


def de_dec(value):
    text = f'{float(value):,.1f}'.replace(',', '§').replace('.', ',').replace('§', '.')
    return text[:-2] if text.endswith(',0') else text


def initials(name):
    parts = (name or '').split()
    if not parts:
        return '?'
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[1][0]).upper()


app.jinja_env.filters.update(de_int=de_int, de_dec=de_dec, initials=initials)


def date_long(d):
    return f'{weekdays[d.weekday()]}, {d.day}. {months[d.month - 1]} {d.year}'


def date_short(d):
    return f'{weekdays[d.weekday()][:2]}., {d.day}. {months[d.month - 1]}'


def get_food(food_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM food WHERE id = %s", (food_id,))
    row = cursor.fetchone()
    cursor.close()
    return row


def get_log_entry(log_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute(
        """SELECT l.id, l.food_id, l.meal, l.amount_g, l.date,
                  f.name, f.calories, f.protein
           FROM daily_log l
           JOIN food f ON f.id = l.food_id
           WHERE l.id = %s""",
        (log_id,),
    )
    row = cursor.fetchone()
    cursor.close()
    return row


def validate_food_form(form_data, exclude_id=None):
    name = form_data.get('name', '').strip()
    calories = parse_int(form_data.get('calories'))
    protein = parse_number(form_data.get('protein'))
    portion_raw = form_data.get('default_portion', '').strip()
    portion = parse_int(portion_raw) if portion_raw else None

    if not name:
        return None, 'Bitte eine Bezeichnung eingeben.'
    if len(name) > 100:
        return None, 'Die Bezeichnung darf höchstens 100 Zeichen lang sein.'
    if calories is None or not 0 <= calories <= 1000:
        return None, 'Kalorien müssen eine ganze Zahl zwischen 0 und 1000 sein.'
    if protein is None or not 0 <= protein <= 100:
        return None, 'Protein muss eine Zahl zwischen 0 und 100 g sein.'
    if portion_raw and (portion is None or not 1 <= portion <= 5000):
        return None, 'Die Standardportion muss zwischen 1 und 5000 g liegen.'

    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute(
        "SELECT id FROM food WHERE LOWER(name) = LOWER(%s) AND id != %s",
        (name, exclude_id or -1),
    )
    duplicate = cursor.fetchone()
    cursor.close()

    if duplicate:
        return None, f'Ein Lebensmittel „{name}“ existiert bereits.'
    return {
        'name': name,
        'calories': calories,
        'protein': round(protein, 1),
        'default_portion': portion,
    }, None


def validate_log_fields(meal, amount_raw):
    amount = parse_int(amount_raw)
    if meal not in meals:
        return None, 'Bitte eine gültige Mahlzeit auswählen.'
    if amount is None or not 1 <= amount <= 10000:
        return None, 'Ungültige Menge: bitte 1 bis 10 000 g eingeben.'
    return amount, None


def redirect_back(default_endpoint='index', **default_values):
    if request.form.get('back') == 'lebensmittel':
        return redirect(url_for('lebensmittel', q=request.form.get('q') or None))
    return redirect(url_for(default_endpoint, **default_values))


def load_foods_page(edit_item=None):
    query = request.args.get('q', '').strip()
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute('SELECT COUNT(*) AS total FROM food')
    total = cursor.fetchone()['total']
    if query:
        like = '%' + query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        cursor.execute("SELECT * FROM food WHERE name LIKE %s ORDER BY LOWER(name)", (like,))
    else:
        cursor.execute('SELECT * FROM food ORDER BY LOWER(name)')
    foods = cursor.fetchall()
    cursor.close()
    return render_template(
        'lebensmittel.html',
        foods=foods,
        query=query,
        total=total,
        edit_item=edit_item,
        meal_names=meals,
        today_iso=date.today().isoformat(),
    )


def get_profile():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM profile ORDER BY id LIMIT 1")
    row = cursor.fetchone()
    cursor.close()
    return row


def suggest_goals(age, gender, height, weight, activity):
    offset = {'Männlich': 5, 'Weiblich': -161}.get(gender, -78)
    bmr = 10 * weight + 6.25 * height - 5 * age + offset
    kcal = int(bmr * pal[activity] / 10 + 0.5) * 10
    protein = int(weight * protein_per_kg[activity] + 0.5)
    return {'kcal': kcal, 'protein': protein}


def read_profile_personal(form_data):
    name = form_data.get('name', '').strip()
    age = parse_int(form_data.get('age'))
    height = parse_int(form_data.get('height'))
    weight = parse_number(form_data.get('weight'))
    gender = form_data.get('gender')
    activity = form_data.get('activity')
    if not name:
        return None, 'Bitte einen Anzeigenamen eingeben.'
    if age is None or not 10 <= age <= 120:
        return None, 'Das Alter muss zwischen 10 und 120 Jahren liegen.'
    if gender not in genders:
        return None, 'Bitte ein Geschlecht auswählen.'
    if height is None or not 100 <= height <= 250:
        return None, 'Die Größe muss zwischen 100 und 250 cm liegen.'
    if weight is None or not 30 <= weight <= 300:
        return None, 'Das Gewicht muss zwischen 30 und 300 kg liegen.'
    if activity not in dict(activities):
        return None, 'Bitte ein Aktivitätslevel auswählen.'
    return {
        'name': name[:100],
        'age': age,
        'gender': gender,
        'height': height,
        'weight': round(weight, 1),
        'activity': activity,
    }, None


def save_profile(profile_id, personal, kcal, prot):
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        """UPDATE profile SET name=%s, age=%s, gender=%s, height=%s, weight=%s, activity=%s,
           target_calories=%s, target_protein=%s WHERE id=%s""",
        (
            personal['name'],
            personal['age'],
            personal['gender'],
            personal['height'],
            personal['weight'],
            personal['activity'],
            kcal,
            prot,
            profile_id,
        ),
    )
    db.commit()
    cursor.close()


@app.route('/')
@app.route('/index.html')
def index():
    current = parse_date(request.args.get('date'))
    today = date.today()
    db = get_db()
    profile = get_profile()

    cursor = db.cursor(dictionary=True)
    cursor.execute(
        """SELECT l.id, l.meal, l.amount_g, f.id AS food_id, f.name,
                  f.calories, f.protein
           FROM daily_log l JOIN food f ON f.id = l.food_id
           WHERE l.date = %s ORDER BY l.id""",
        (current.isoformat(),),
    )
    rows = cursor.fetchall()

    meal_groups = {m: {'name': m, 'logs': [], 'kcal': 0, 'protein': 0.0} for m in meals}
    for r in rows:
        entry = dict(r)
        entry['kcal'] = calc_kcal(r['calories'], r['amount_g'])
        entry['prot'] = calc_protein(r['protein'], r['amount_g'])
        group = meal_groups.get(r['meal'])
        if group is None:
            continue
        group['logs'].append(entry)
        group['kcal'] += entry['kcal']
        group['protein'] = round(group['protein'] + entry['prot'], 1)

    consumed_kcal = sum(m['kcal'] for m in meal_groups.values())
    consumed_prot = round(sum(m['protein'] for m in meal_groups.values()), 1)

    def stat(consumed, target):
        pct = round(consumed / target * 100) if target else 0
        return {
            'consumed': consumed,
            'target': target,
            'pct': pct,
            'bar': min(100, pct),
            'diff': round(target - consumed, 1),
            'over': consumed > target,
        }

    cursor.execute("SELECT * FROM food ORDER BY LOWER(name)")
    foods = cursor.fetchall()

    cursor.execute(
        """SELECT f.id, f.name, f.default_portion, l.meal, l.amount_g
           FROM daily_log l JOIN food f ON f.id = l.food_id
           WHERE l.id IN (
               SELECT max_id FROM (
                   SELECT MAX(id) AS max_id FROM daily_log GROUP BY food_id
               ) AS tmp
           )
           ORDER BY l.id DESC LIMIT 8"""
    )
    recent = cursor.fetchall()
    cursor.close()

    quick = [
        {'id': r['id'], 'name': r['name'], 'meal': r['meal'], 'amount': r['amount_g']}
        for r in recent
    ]
    has_history = bool(quick)
    if not quick:
        quick = [
            {
                'id': f['id'],
                'name': f['name'],
                'meal': 'Snacks',
                'amount': f['default_portion'] or 100,
            }
            for f in foods[:6]
        ]

    foods_json = [
        {
            'id': f['id'],
            'name': f['name'],
            'kcal': f['calories'],
            'protein': f['protein'],
            'portion': f['default_portion'],
        }
        for f in foods
    ]

    selected_meal = request.args.get('meal')
    if selected_meal not in meals:
        selected_meal = meals[0]

    delta = (current - today).days
    heading = {0: 'Heute', -1: 'Gestern', 1: 'Morgen'}.get(delta, 'Tagesübersicht')

    return render_template(
        'index.html',
        heading=heading,
        is_today=current == today,
        date_long=date_long(current),
        date_short=date_short(current),
        current_date=current.isoformat(),
        prev_date=(current - timedelta(days=1)).isoformat(),
        next_date=(current + timedelta(days=1)).isoformat(),
        profile=profile,
        kcal=stat(consumed_kcal, profile['target_calories']),
        prot=stat(consumed_prot, profile['target_protein']),
        meals=list(meal_groups.values()),
        meal_names=meals,
        quick=quick,
        has_history=has_history,
        foods_json=foods_json,
        selected_meal=selected_meal,
    )


@app.route('/lebensmittel')
@app.route('/lebensmittel.html')
def lebensmittel():
    return load_foods_page()


@app.route('/add_food', methods=['POST'])
def add_food():
    data, error = validate_food_form(request.form)
    if error:
        flash(f'Fehler beim Speichern: {error}', 'danger')
        return redirect(url_for('lebensmittel'))
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        'INSERT INTO food (name, calories, protein, default_portion) VALUES (%s,%s,%s,%s)',
        (data['name'], data['calories'], data['protein'], data['default_portion']),
    )
    db.commit()
    cursor.close()
    flash(f'Lebensmittel „{data["name"]}“ wurde erfolgreich gespeichert.', 'success')
    return redirect(url_for('lebensmittel'))


@app.route('/edit_food/<int:food_id>', methods=['GET', 'POST'])
def edit_food(food_id):
    food = get_food(food_id)
    if food is None:
        abort(404)
    values = dict(food)
    if request.method == 'POST':
        data, error = validate_food_form(request.form, exclude_id=food_id)
        if error:
            flash(f'Fehler beim Speichern: {error}', 'danger')
            values.update(request.form.to_dict())
            values['id'] = food_id
        else:
            db = get_db()
            cursor = db.cursor()
            cursor.execute(
                'UPDATE food SET name=%s, calories=%s, protein=%s, default_portion=%s WHERE id=%s',
                (data['name'], data['calories'], data['protein'],
                 data['default_portion'], food_id),
            )
            db.commit()
            cursor.close()
            flash('Änderungen wurden erfolgreich übernommen.', 'success')
            return redirect(url_for('lebensmittel'))
    return load_foods_page(edit_item=values)


@app.route('/delete_food/<int:food_id>', methods=['GET', 'POST'])
def delete_food(food_id):
    food = get_food(food_id)
    if food is None:
        abort(404)
    db = get_db()
    cursor = db.cursor(dictionary=True)
    if request.method == 'GET':
        cursor.execute('SELECT COUNT(*) AS cnt FROM daily_log WHERE food_id = %s', (food_id,))
        used = cursor.fetchone()['cnt']
        cursor.close()
        return render_template('delete_log.html', food=food, used=used)
    cursor.execute('DELETE FROM daily_log WHERE food_id = %s', (food_id,))
    cursor.execute('DELETE FROM food WHERE id = %s', (food_id,))
    db.commit()
    cursor.close()
    flash(f'„{food["name"]}“ wurde erfolgreich gelöscht.', 'success')
    return redirect(url_for('lebensmittel'))


@app.route('/eintragen/<int:food_id>')
def eintragen(food_id):
    food = get_food(food_id)
    if food is None:
        abort(404)
    hour = datetime.now().hour
    meal = 'Frühstück' if hour < 10 else 'Mittagessen' if hour < 15 else \
        'Snacks' if hour < 17 else 'Abendessen'
    amount = food['default_portion'] or 100
    return render_template(
        'add_log.html',
        food=food,
        foods=[],
        log_date=date.today().isoformat(),
        meal_names=meals,
        selected_meal=meal,
        amount=amount,
        q=request.args.get('q', ''),
        preview={
            'kcal': calc_kcal(food['calories'], amount),
            'protein': calc_protein(food['protein'], amount),
        },
    )


@app.route('/profil', methods=['GET', 'POST'])
@app.route('/profil.html', methods=['GET', 'POST'])
def profil():
    profile = get_profile()
    values = dict(profile)
    if request.method == 'POST':
        form_data = request.form
        personal, error = read_profile_personal(form_data)
        kcal = parse_int(form_data.get('target_calories'))
        prot = parse_int(form_data.get('target_protein'))
        if not error:
            if kcal is None or kcal <= 0 or prot is None or prot <= 0:
                error = 'Ziele für Kalorien und Protein müssen positive Zahlen sein.'
            elif kcal > 10000 or prot > 500:
                error = 'Die Zielwerte sind unrealistisch hoch (max. 10 000 kcal / 500 g).'
        if error:
            flash(f'Fehler: {error}', 'danger')
            values.update(form_data.to_dict())
        else:
            save_profile(profile['id'], personal, kcal, prot)
            flash('Profildaten und Ziele wurden erfolgreich gespeichert.', 'success')
            return redirect(url_for('profil'))

    suggestion = suggest_goals(
        profile['age'],
        profile['gender'],
        profile['height'],
        profile['weight'],
        profile['activity'],
    )
    return render_template(
        'profil.html',
        v=values,
        genders=genders,
        activities=activities,
        suggestion=suggestion,
    )


@app.route('/profil/vorschlag', methods=['POST'])
def profil_vorschlag():
    profile = get_profile()
    personal, error = read_profile_personal(request.form)
    if error:
        flash(f'Fehler: {error}', 'danger')
        return redirect(url_for('profil'))
    s = suggest_goals(
        personal['age'],
        personal['gender'],
        personal['height'],
        personal['weight'],
        personal['activity'],
    )
    save_profile(profile['id'], personal, s['kcal'], s['protein'])
    flash(
        f'Vorschlag übernommen: {de_int(s["kcal"])} kcal und {s["protein"]} g Protein.',
        'success',
    )
    return redirect(url_for('profil'))


@app.route('/add_log', methods=['GET', 'POST'])
def add_log():
    if request.method == 'GET':
        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute('SELECT * FROM food ORDER BY LOWER(name)')
        foods = cursor.fetchall()
        cursor.close()
        selected_meal = request.args.get('meal')
        if selected_meal not in meals:
            selected_meal = meals[0]
        return render_template(
            'add_log.html',
            food=None,
            foods=foods,
            log_date=parse_date(request.args.get('date')).isoformat(),
            meal_names=meals,
            selected_meal=selected_meal,
            amount=100,
            q='',
            preview=None,
        )

    form_data = request.form
    log_date = parse_date(form_data.get('date'))
    food_item = None
    db = get_db()
    cursor = db.cursor(dictionary=True)

    if form_data.get('food_id'):
        food_item = get_food(parse_int(form_data.get('food_id')) or -1)
    elif form_data.get('food_name'):
        cursor.execute(
            "SELECT * FROM food WHERE LOWER(name) = LOWER(%s)",
            (form_data.get('food_name').strip(),),
        )
        food_item = cursor.fetchone()

    amount, error = validate_log_fields(form_data.get('meal'), form_data.get('amount'))

    if food_item is None:
        flash('Fehler: Bitte ein gespeichertes Lebensmittel auswählen.', 'danger')
    elif error:
        flash(f'Fehler beim Hinzufügen: {error}', 'danger')
    else:
        cursor.execute(
            "INSERT INTO daily_log (food_id, meal, amount_g, date) VALUES (%s,%s,%s,%s)",
            (food_item['id'], form_data['meal'], amount, log_date.isoformat()),
        )
        db.commit()
        flash(
            f'{food_item["name"]} ({amount} g) zu {form_data["meal"]} hinzugefügt – '
            f'{de_int(calc_kcal(food_item["calories"], amount))} kcal, '
            f'{de_dec(calc_protein(food_item["protein"], amount))} g Protein.',
            'success',
        )
    cursor.close()
    return redirect_back('index', date=log_date.isoformat())


@app.route('/edit_log/<int:log_id>', methods=['GET', 'POST'])
def edit_log(log_id):
    entry = get_log_entry(log_id)
    if entry is None:
        abort(404)

    log_date = entry['date']
    log_date_str = log_date.isoformat() if hasattr(log_date, 'isoformat') else str(log_date)

    values = {
        'meal': entry['meal'],
        'amount': entry['amount_g'],
    }

    if request.method == 'POST':
        form_data = request.form
        amount, error = validate_log_fields(form_data.get('meal'), form_data.get('amount'))
        values.update({
            'meal': form_data.get('meal') or entry['meal'],
            'amount': form_data.get('amount') if form_data.get('amount') is not None else entry['amount_g'],
        })
        if error:
            flash(f'Fehler beim Aktualisieren: {error}', 'danger')
        else:
            db = get_db()
            cursor = db.cursor()
            cursor.execute(
                "UPDATE daily_log SET meal = %s, amount_g = %s WHERE id = %s",
                (form_data['meal'], amount, log_id),
            )
            db.commit()
            cursor.close()
            flash(
                f'{entry["name"]} ({amount} g) in {form_data["meal"]} aktualisiert – '
                f'{de_int(calc_kcal(entry["calories"], amount))} kcal, '
                f'{de_dec(calc_protein(entry["protein"], amount))} g Protein.',
                'success',
            )
            return redirect(url_for('index', date=log_date_str))

    amount_for_preview = parse_int(values['amount']) or entry['amount_g']
    preview = {
        'kcal': calc_kcal(entry['calories'], amount_for_preview),
        'protein': calc_protein(entry['protein'], amount_for_preview),
    }

    return render_template(
        'edit_log.html',
        log={
            'id': entry['id'],
            'name': entry['name'],
            'calories': entry['calories'],
            'protein': entry['protein'],
            'date': log_date_str,
        },
        v=values,
        meal_names=meals,
        preview=preview,
    )


@app.route('/delete_log/<int:log_id>', methods=['GET', 'POST'])
def delete_log(log_id):
    entry = get_log_entry(log_id)
    if entry is None:
        abort(404)

    log_date = entry['date']
    log_date_str = log_date.isoformat() if hasattr(log_date, 'isoformat') else str(log_date)

    if request.method == 'GET':
        return render_template(
            'delete_log.html',
            log=entry,
            food=None,
            used=0,
            log_id=log_id,
            back_date=log_date_str,
        )

    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM daily_log WHERE id = %s", (log_id,))
    db.commit()
    cursor.close()
    flash(f'{entry["name"]} ({entry["amount_g"]} g) wurde aus dem Tagesprotokoll entfernt.', 'success')
    return redirect(url_for('index', date=log_date_str))


if __name__ == '__main__':
    app.run(debug=True)