from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from functools import wraps
from flask_sqlalchemy import SQLAlchemy
from data_structures import Stack, Queue  # still used for undo & registration queue

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'

# ─────────────────────────────────────────────
#  MySQL (XAMPP) Configuration
#  Default XAMPP: username=root, password=(empty), host=localhost, port=3306
#  Make sure you create the database in phpMyAdmin first:
#  CREATE DATABASE student_management;
# ─────────────────────────────────────────────
app.config['SQLALCHEMY_DATABASE_URI'] = (
    'mysql+pymysql://root:@localhost:3306/student_management'
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ─────────────────────────────────────────────
#  Database Model
# ─────────────────────────────────────────────
class Student(db.Model):
    __tablename__ = 'students'

    student_id = db.Column(db.String(20), primary_key=True)
    name       = db.Column(db.String(100), nullable=False)
    program    = db.Column(db.String(100), nullable=False)
    year       = db.Column(db.String(10),  nullable=False)

    def to_dict(self):
        return {
            'student_id': self.student_id,
            'name':       self.name,
            'program':    self.program,
            'year':       self.year
        }

# ─────────────────────────────────────────────
#  In-memory structures (undo & queue still use data_structures.py)
# ─────────────────────────────────────────────
undo_stack         = Stack()
registration_queue = Queue()

# ─────────────────────────────────────────────
#  User credentials
# ─────────────────────────────────────────────
USERS = {
    'admin': 'admin123',
    'user':  'user123'
}

# ─────────────────────────────────────────────
#  Login required decorator
# ─────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            flash('Please login to access this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# ─────────────────────────────────────────────
#  Auth Routes
# ─────────────────────────────────────────────
@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'username' in session:
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username in USERS and USERS[username] == password:
            session['username'] = username
            flash(f'Welcome back, {username}!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password!', 'error')

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('username', None)
    flash('You have been logged out successfully.', 'success')
    return redirect(url_for('login'))

# ─────────────────────────────────────────────
#  Web Interface Routes
# ─────────────────────────────────────────────
@app.route('/')
@login_required
def index():
    students    = Student.query.all()
    queue_count = len(registration_queue.get_all())
    return render_template('index.html', students=[s.to_dict() for s in students], queue_count=queue_count)


@app.route('/students')
@login_required
def students():
    all_students = Student.query.all()
    return render_template('students.html', students=[s.to_dict() for s in all_students])


@app.route('/add', methods=['GET', 'POST'])
@login_required
def add_student():
    if request.method == 'POST':
        student_id = request.form['student_id']
        name       = request.form['name']
        program    = request.form['program']
        year       = request.form['year']

        existing = Student.query.get(student_id)
        if existing:
            flash('Student ID already exists!', 'error')
        else:
            new_student = Student(student_id=student_id, name=name, program=program, year=year)
            db.session.add(new_student)
            db.session.commit()
            flash('Student added successfully!', 'success')
            return redirect(url_for('index'))

    return render_template('add_student.html')


@app.route('/search', methods=['GET', 'POST'])
@login_required
def search_student():
    student = None
    if request.method == 'POST':
        student_id = request.form['student_id']
        s = Student.query.get(student_id)
        if s:
            student = s.to_dict()
        else:
            flash('Student not found!', 'error')

    return render_template('search_student.html', student=student)


@app.route('/update/<student_id>', methods=['GET', 'POST'])
@login_required
def update_student(student_id):
    s = Student.query.get(student_id)
    if not s:
        flash('Student not found!', 'error')
        return redirect(url_for('index'))

    if request.method == 'POST':
        s.name    = request.form['name']
        s.program = request.form['program']
        s.year    = request.form['year']
        db.session.commit()
        flash('Student updated successfully!', 'success')
        return redirect(url_for('index'))

    return render_template('update_student.html', student=s.to_dict())


@app.route('/delete/<student_id>')
@login_required
def delete_student(student_id):
    s = Student.query.get(student_id)
    if s:
        # Save to undo stack before deleting
        undo_stack.push(s.to_dict())
        db.session.delete(s)
        db.session.commit()
        flash('Student deleted successfully!', 'success')
    else:
        flash('Student not found!', 'error')
    return redirect(url_for('index'))


@app.route('/undo')
@login_required
def undo_delete():
    student_data = undo_stack.pop()
    if student_data:
        existing = Student.query.get(student_data['student_id'])
        if not existing:
            restored = Student(
                student_id=student_data['student_id'],
                name=student_data['name'],
                program=student_data['program'],
                year=student_data['year']
            )
            db.session.add(restored)
            db.session.commit()
        flash('Delete operation undone!', 'success')
    else:
        flash('No delete operation to undo!', 'error')
    return redirect(url_for('index'))


@app.route('/queue')
@login_required
def view_queue():
    queue_items = registration_queue.get_all()
    return render_template('queue.html', queue_items=queue_items)


@app.route('/queue/add', methods=['POST'])
@login_required
def add_to_queue():
    student_id = request.form['student_id']
    registration_queue.enqueue(student_id)
    flash('Added to registration queue!', 'success')
    return redirect(url_for('view_queue'))


@app.route('/queue/process')
@login_required
def process_queue():
    processed = registration_queue.dequeue()
    if processed:
        flash(f'Processed registration for Student ID: {processed}', 'success')
    else:
        flash('Queue is empty!', 'error')
    return redirect(url_for('view_queue'))

# ─────────────────────────────────────────────
#  RESTful API Endpoints (return JSON)
# ─────────────────────────────────────────────

# GET /api/students — Fetch all students
@app.route('/api/students', methods=['GET'])
def api_get_students():
    students = Student.query.all()
    return jsonify({
        'success': True,
        'count':   len(students),
        'students': [s.to_dict() for s in students]
    }), 200


# GET /api/students/<id> — Fetch a single student
@app.route('/api/students/<student_id>', methods=['GET'])
def api_get_student(student_id):
    s = Student.query.get(student_id)
    if s:
        return jsonify({'success': True, 'student': s.to_dict()}), 200
    return jsonify({'success': False, 'error': f"Student with ID '{student_id}' not found"}), 404


# POST /api/students — Add a new student
@app.route('/api/students', methods=['POST'])
def api_add_student():
    data = request.get_json()

    required_fields = ['student_id', 'name', 'program', 'year']
    missing = [f for f in required_fields if not data or f not in data]
    if missing:
        return jsonify({
            'success': False,
            'error': f"Missing required fields: {', '.join(missing)}"
        }), 400

    if Student.query.get(data['student_id']):
        return jsonify({
            'success': False,
            'error': f"Student ID '{data['student_id']}' already exists"
        }), 409

    new_student = Student(
        student_id=data['student_id'],
        name=data['name'],
        program=data['program'],
        year=data['year']
    )
    db.session.add(new_student)
    db.session.commit()
    return jsonify({
        'success': True,
        'message': 'Student added successfully',
        'student': new_student.to_dict()
    }), 201


# PUT /api/students/<id> — Update a student
@app.route('/api/students/<student_id>', methods=['PUT'])
def api_update_student(student_id):
    s = Student.query.get(student_id)
    if not s:
        return jsonify({'success': False, 'error': f"Student with ID '{student_id}' not found"}), 404

    data = request.get_json()
    required_fields = ['name', 'program', 'year']
    missing = [f for f in required_fields if not data or f not in data]
    if missing:
        return jsonify({
            'success': False,
            'error': f"Missing required fields: {', '.join(missing)}"
        }), 400

    s.name    = data['name']
    s.program = data['program']
    s.year    = data['year']
    db.session.commit()
    return jsonify({
        'success': True,
        'message': 'Student updated successfully',
        'student': s.to_dict()
    }), 200


# DELETE /api/students/<id> — Delete a student
@app.route('/api/students/<student_id>', methods=['DELETE'])
def api_delete_student(student_id):
    s = Student.query.get(student_id)
    if not s:
        return jsonify({'success': False, 'error': f"Student with ID '{student_id}' not found"}), 404

    db.session.delete(s)
    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Student '{student_id}' deleted successfully"
    }), 200


# ─────────────────────────────────────────────
#  Create tables and run
# ─────────────────────────────────────────────
with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)
