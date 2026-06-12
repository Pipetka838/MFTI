from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'secret_key_for_study_project'
DB_NAME = 'requests.db'

def init_db():

    conn = sqlite3.connect(DB_NAME)

    conn.execute('''
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            group_name TEXT NOT NULL,
            contact TEXT NOT NULL,
            building TEXT NOT NULL,
            location TEXT NOT NULL,
            category TEXT NOT NULL,
            urgency TEXT NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Новая',
            admin_comment TEXT,
            created_at TEXT NOT NULL
        )
    ''')

    conn.commit()

    conn.close()

@app.route('/')

def index():

    return render_template('index.html')

@app.route('/submit', methods=['GET', 'POST'])

def submit():

    if request.method == 'POST':
        conn = sqlite3.connect(DB_NAME)
        date = datetime.now().strftime('%d.%m.%Y %H:%M')
        conn.execute('''
            INSERT INTO requests
            (full_name, group_name, contact, building, location,
             category, urgency, description, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Новая', ?)
        ''', (
            request.form['full_name'],
            request.form['group_name'],
            request.form['contact'],
            request.form['building'],
            request.form['location'],
            request.form['category'],
            request.form['urgency'],
            request.form['description'],
            date
        ))
        number = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        conn.commit()
        conn.close()
        return render_template('submit_success.html', number=number)
    return render_template('submit.html')

@app.route('/status', methods=['GET', 'POST'])

def status():
    zayavka = None
    if request.method == 'POST':
        number = request.form['request_id']
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        zayavka = conn.execute(
            'SELECT * FROM requests WHERE id = ?', (number,)
        ).fetchone()
        conn.close()
        if zayavka is None:
            flash('Заявка не найдена')
    return render_template('status.html', zayavka=zayavka)

@app.route('/admin/login', methods=['GET', 'POST'])

def admin_login():

    if request.method == 'POST':
        if request.form['login'] == 'admin' and request.form['password'] == 'admin123':
            session['admin'] = True
            return redirect(url_for('admin_panel'))
        flash('Неверный логин или пароль')
    return render_template('admin_login.html')

@app.route('/admin/logout')

def admin_logout():
    session.pop('admin', None)
    return redirect(url_for('index'))

@app.route('/admin')

def admin_panel():
    if not session.get('admin'):
        return redirect(url_for('admin_login'))
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    zayavki = conn.execute('SELECT * FROM requests ORDER BY id DESC').fetchall()
    conn.close()
    active_zayavki = []
    completed_zayavki = []

    for z in zayavki:
        if z['status'] in ('Выполнена', 'Отклонена'):
            completed_zayavki.append(z)
        else:
            active_zayavki.append(z)
    return render_template(
        'admin_panel.html',
        zayavki=zayavki,
        active_zayavki=active_zayavki,
        completed_zayavki=completed_zayavki
    )

@app.route('/admin/update/<int:id>', methods=['POST'])

def admin_update(id):
    if not session.get('admin'):
        return redirect(url_for('admin_login'))
    conn = sqlite3.connect(DB_NAME)

    conn.execute(
        'UPDATE requests SET status = ?, admin_comment = ? WHERE id = ?',
        (request.form['status'], request.form['admin_comment'], id)

    )

    conn.commit()
    conn.close()
    return redirect(url_for('admin_panel'))

@app.route('/admin/delete/<int:id>', methods=['POST'])

def admin_delete(id):

    if not session.get('admin'):

        return redirect(url_for('admin_login'))
    conn = sqlite3.connect(DB_NAME)
    conn.execute('DELETE FROM requests WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_panel'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)