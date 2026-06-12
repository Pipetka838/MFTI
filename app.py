from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import re

app = Flask(__name__)
app.secret_key = 'secret_key_for_study_project'
DB_NAME = 'requests.db'

PHONE_PATTERN = re.compile(r'^\+7 \d{3} \d{3}-\d{2}-\d{2}$')
ALLOWED_CHAT_PREFIXES = (
    'https://t.me/',
    'https://vk.com/',
    'https://wa.me/',
    'https://discord.gg/',
    'https://discord.com/',
)


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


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
    cols = [row[1] for row in conn.execute('PRAGMA table_info(requests)').fetchall()]
    if 'student_id' not in cols:
        conn.execute('ALTER TABLE requests ADD COLUMN student_id INTEGER')
    if 'room' not in cols:
        conn.execute('ALTER TABLE requests ADD COLUMN room TEXT')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            group_name TEXT NOT NULL,
            room TEXT NOT NULL,
            phone TEXT NOT NULL,
            login TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            author_name TEXT NOT NULL,
            room TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            chat_link TEXT,
            event_date TEXT,
            created_at TEXT NOT NULL
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS news (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            text TEXT NOT NULL,
            is_important INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()


def format_request_number(request_id):
    return f'DH-{request_id:04d}'


def parse_request_id(value):
    value = value.strip().upper()
    if value.startswith('DH-'):
        try:
            return int(value[3:])
        except ValueError:
            return None
    try:
        return int(value)
    except ValueError:
        return None


def validate_phone(phone):
    return bool(PHONE_PATTERN.match(phone.strip()))


def validate_chat_link(link):
    if not link or not link.strip():
        return True
    link = link.strip()
    return any(link.startswith(prefix) for prefix in ALLOWED_CHAT_PREFIXES)


def get_current_student():
    if not session.get('student_id'):
        return None
    conn = get_db()
    student = conn.execute(
        'SELECT * FROM students WHERE id = ?', (session['student_id'],)
    ).fetchone()
    conn.close()
    return student


@app.context_processor
def inject_student():
    student = None
    if session.get('student_id'):
        conn = get_db()
        student = conn.execute(
            'SELECT * FROM students WHERE id = ?', (session['student_id'],)
        ).fetchone()
        conn.close()
    return dict(current_student=student, format_request_number=format_request_number)


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form['full_name'].strip()
        group_name = request.form['group_name'].strip()
        room = request.form['room'].strip()
        phone = request.form['phone'].strip()
        login = request.form['login'].strip()
        password = request.form['password']
        password2 = request.form['password2']
        if not all([full_name, group_name, room, phone, login, password, password2]):
            flash('Заполните все поля')
            return render_template('register.html')
        if password != password2:
            flash('Пароли не совпадают')
            return render_template('register.html')
        if not validate_phone(phone):
            flash('Телефон должен быть в формате +7 XXX XXX-XX-XX')
            return render_template('register.html')
        conn = get_db()
        existing = conn.execute(
            'SELECT id FROM students WHERE login = ?', (login,)
        ).fetchone()
        if existing:
            conn.close()
            flash('Логин уже занят')
            return render_template('register.html')
        date = datetime.now().strftime('%d.%m.%Y %H:%M')
        hashed = generate_password_hash(password)
        conn.execute(
            'INSERT INTO students (full_name, group_name, room, phone, login, password, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (full_name, group_name, room, phone, login, hashed, date)
        )
        conn.commit()
        conn.close()
        flash('Регистрация успешна')
        return redirect(url_for('student_login'))
    return render_template('register.html')


@app.route('/student-login', methods=['GET', 'POST'])
def student_login():
    if request.method == 'POST':
        login = request.form['login'].strip()
        password = request.form['password']
        conn = get_db()
        student = conn.execute(
            'SELECT * FROM students WHERE login = ?', (login,)
        ).fetchone()
        conn.close()
        if student and check_password_hash(student['password'], password):
            session['student_id'] = student['id']
            session['student_login'] = student['login']
            return redirect(url_for('index'))
        flash('Неверный логин или пароль')
    return render_template('student_login.html')


@app.route('/student-logout')
def student_logout():
    session.pop('student_id', None)
    session.pop('student_login', None)
    return redirect(url_for('index'))


@app.route('/repair', methods=['GET', 'POST'])
def repair():
    if request.method == 'POST':
        if not session.get('student_id'):
            flash('Для отправки заявки нужно войти в аккаунт')
            return redirect(url_for('student_login'))
        full_name = request.form['full_name'].strip()
        group_name = request.form['group_name'].strip()
        room = request.form['room'].strip()
        phone = request.form['phone'].strip()
        building = request.form['building'].strip()
        location = request.form['location'].strip()
        category = request.form['category']
        urgency = request.form['urgency']
        description = request.form['description'].strip()
        if not validate_phone(phone):
            flash('Телефон должен быть в формате +7 XXX XXX-XX-XX')
            return render_template('repair.html', student=get_current_student())
        conn = get_db()
        date = datetime.now().strftime('%d.%m.%Y %H:%M')
        conn.execute('''
            INSERT INTO requests
            (student_id, full_name, group_name, room, contact, building, location,
             category, urgency, description, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Новая', ?)
        ''', (
            session['student_id'], full_name, group_name, room, phone,
            building, location, category, urgency, description, date
        ))
        number = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        conn.commit()
        conn.close()
        flash('Заявка отправлена')
        return render_template('submit_success.html', number=number)
    student = get_current_student()
    return render_template('repair.html', student=student)


@app.route('/submit', methods=['GET', 'POST'])
def submit():
    return repair()


@app.route('/status', methods=['GET', 'POST'])
def status():
    zayavka = None
    if request.method == 'POST':
        raw_id = request.form['request_id'].strip()
        request_id = parse_request_id(raw_id)
        if request_id is None:
            flash('Заявка не найдена')
        else:
            conn = get_db()
            zayavka = conn.execute(
                'SELECT * FROM requests WHERE id = ?', (request_id,)
            ).fetchone()
            conn.close()
            if zayavka is None:
                flash('Заявка не найдена')
    return render_template('status.html', zayavka=zayavka)


@app.route('/posts')
def posts():
    conn = get_db()
    all_posts = conn.execute(
        'SELECT * FROM posts ORDER BY created_at DESC'
    ).fetchall()
    conn.close()
    return render_template('posts.html', posts=all_posts)


@app.route('/posts/add', methods=['GET', 'POST'])
def posts_add():
    if not session.get('student_id'):
        flash('Для добавления публикации нужно войти в аккаунт')
        return redirect(url_for('student_login'))
    student = get_current_student()
    if request.method == 'POST':
        title = request.form['title'].strip()
        category = request.form['category']
        description = request.form['description'].strip()
        event_date = request.form.get('event_date', '').strip()
        chat_link = request.form.get('chat_link', '').strip()
        if not title or not description:
            flash('Заполните обязательные поля')
            return render_template('posts_add.html')
        if chat_link and not validate_chat_link(chat_link):
            flash('Ошибка в ссылке на чат')
            return render_template('posts_add.html')
        conn = get_db()
        date = datetime.now().strftime('%d.%m.%Y %H:%M')
        conn.execute('''
            INSERT INTO posts
            (student_id, author_name, room, title, category, description, chat_link, event_date, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            student['id'], student['full_name'], student['room'],
            title, category, description,
            chat_link if chat_link else None,
            event_date if event_date else None,
            date
        ))
        conn.commit()
        conn.close()
        flash('Публикация добавлена')
        return redirect(url_for('posts'))
    return render_template('posts_add.html')


@app.route('/posts/delete/<int:id>', methods=['POST'])
def posts_delete(id):
    conn = get_db()
    post = conn.execute('SELECT * FROM posts WHERE id = ?', (id,)).fetchone()
    if not post:
        conn.close()
        flash('Запись не найдена')
        return redirect(url_for('posts'))
    is_admin = session.get('admin')
    is_owner = session.get('student_id') == post['student_id']
    if not is_admin and not is_owner:
        conn.close()
        flash('Нет доступа')
        return redirect(url_for('posts'))
    conn.execute('DELETE FROM posts WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    flash('Запись удалена')
    if is_admin:
        return redirect(url_for('admin_panel'))
    return redirect(url_for('posts'))


@app.route('/news')
def news():
    conn = get_db()
    all_news = conn.execute(
        'SELECT * FROM news ORDER BY is_important DESC, created_at DESC'
    ).fetchall()
    conn.close()
    return render_template('news.html', news_list=all_news)


@app.route('/info')
def info():
    return render_template('info.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if request.form['login'] == 'admin' and request.form['password'] == 'admin123':
            session['admin'] = True
            return redirect(url_for('admin_panel'))
        flash('Неверный логин или пароль')
    return render_template('admin_login.html')


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    return login()


@app.route('/logout')
def logout():
    session.pop('admin', None)
    return redirect(url_for('index'))


@app.route('/admin/logout')
def admin_logout():
    return logout()


@app.route('/admin')
def admin_panel():
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    zayavki = conn.execute('SELECT * FROM requests ORDER BY id DESC').fetchall()
    all_posts = conn.execute('SELECT * FROM posts ORDER BY created_at DESC').fetchall()
    all_news = conn.execute('SELECT * FROM news ORDER BY created_at DESC').fetchall()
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
        completed_zayavki=completed_zayavki,
        posts=all_posts,
        news_list=all_news
    )


@app.route('/admin/update/<int:id>', methods=['POST'])
def admin_update(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    conn.execute(
        'UPDATE requests SET status = ?, admin_comment = ? WHERE id = ?',
        (request.form['status'], request.form['admin_comment'], id)
    )
    conn.commit()
    conn.close()
    flash('Статус заявки обновлён')
    return redirect(url_for('admin_panel'))


@app.route('/admin/delete/<int:id>', methods=['POST'])
def admin_delete(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    conn.execute('DELETE FROM requests WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    flash('Запись удалена')
    return redirect(url_for('admin_panel'))


@app.route('/admin/news/add', methods=['POST'])
def admin_news_add():
    if not session.get('admin'):
        return redirect(url_for('login'))
    title = request.form['title'].strip()
    text = request.form['text'].strip()
    is_important = 1 if request.form.get('is_important') == '1' else 0
    if not title or not text:
        flash('Заполните заголовок и текст новости')
        return redirect(url_for('admin_panel'))
    conn = get_db()
    date = datetime.now().strftime('%d.%m.%Y %H:%M')
    conn.execute(
        'INSERT INTO news (title, text, is_important, created_at) VALUES (?, ?, ?, ?)',
        (title, text, is_important, date)
    )
    conn.commit()
    conn.close()
    flash('Новость добавлена')
    return redirect(url_for('admin_panel'))


@app.route('/admin/news/delete/<int:id>', methods=['POST'])
def admin_news_delete(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    conn.execute('DELETE FROM news WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    flash('Запись удалена')
    return redirect(url_for('admin_panel'))


@app.route('/admin/posts/delete/<int:id>', methods=['POST'])
def admin_posts_delete(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    conn.execute('DELETE FROM posts WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    flash('Запись удалена')
    return redirect(url_for('admin_panel'))


if __name__ == '__main__':
    init_db()
    app.run(debug=True)