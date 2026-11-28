import os
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get('SECRET_KEY', 'dev-key-change-me'),
        SQLALCHEMY_DATABASE_URI=os.environ.get('DATABASE_URL', 'sqlite:///ecotrace.db'),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    if test_config:
        app.config.update(test_config)
    db = SQLAlchemy(app)

    class User(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        name = db.Column(db.String(100), nullable=False)
        email = db.Column(db.String(150), unique=True, nullable=False)
        password_hash = db.Column(db.String(255), nullable=False)
        role = db.Column(db.String(20), default='user', nullable=False)
        reports = db.relationship('Report', backref='owner', lazy=True)

    class Report(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        item_name = db.Column(db.String(120), nullable=False)
        category = db.Column(db.String(50), nullable=False)
        quantity = db.Column(db.Integer, nullable=False, default=1)
        condition = db.Column(db.String(30), nullable=False)
        address = db.Column(db.String(250), nullable=False)
        description = db.Column(db.String(500), default='')
        status = db.Column(db.String(30), default='Submitted', nullable=False)
        created_at = db.Column(db.DateTime, default=datetime.utcnow)
        user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

    app.db = db
    app.User = User
    app.Report = Report

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get('user_id'):
                flash('Please log in to continue.', 'warning')
                return redirect(url_for('login'))
            return fn(*args, **kwargs)
        return wrapper

    def admin_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if session.get('role') != 'admin':
                flash('Administrator access required.', 'danger')
                return redirect(url_for('dashboard'))
            return fn(*args, **kwargs)
        return wrapper

    @app.route('/')
    def index():
        return render_template('index.html')

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            name = request.form.get('name', '').strip()
            email = request.form.get('email', '').strip().lower()
            password = request.form.get('password', '')
            if not name or not email or len(password) < 8:
                flash('Enter your name, email and a password with at least 8 characters.', 'danger')
                return render_template('register.html')
            if User.query.filter_by(email=email).first():
                flash('That email is already registered.', 'danger')
                return render_template('register.html')
            user = User(name=name, email=email, password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            flash('Account created. Please log in.', 'success')
            return redirect(url_for('login'))
        return render_template('register.html')

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            email = request.form.get('email', '').strip().lower()
            password = request.form.get('password', '')
            user = User.query.filter_by(email=email).first()
            if user and check_password_hash(user.password_hash, password):
                session.clear()
                session['user_id'] = user.id
                session['name'] = user.name
                session['role'] = user.role
                flash('Welcome back!', 'success')
                return redirect(url_for('dashboard'))
            flash('Invalid email or password.', 'danger')
        return render_template('login.html')

    @app.route('/logout')
    def logout():
        session.clear()
        flash('You have been logged out.', 'info')
        return redirect(url_for('index'))

    @app.route('/dashboard')
    @login_required
    def dashboard():
        if session.get('role') == 'admin':
            reports = Report.query.order_by(Report.created_at.desc()).all()
            stats = {
                'total': Report.query.count(),
                'submitted': Report.query.filter_by(status='Submitted').count(),
                'collected': Report.query.filter_by(status='Collected').count(),
                'completed': Report.query.filter_by(status='Recycled').count(),
            }
            return render_template('admin_dashboard.html', reports=reports, stats=stats)
        reports = Report.query.filter_by(user_id=session['user_id']).order_by(Report.created_at.desc()).all()
        return render_template('dashboard.html', reports=reports)

    @app.route('/report', methods=['GET', 'POST'])
    @login_required
    def report():
        if request.method == 'POST':
            item_name = request.form.get('item_name', '').strip()
            category = request.form.get('category', '')
            quantity = request.form.get('quantity', '1')
            condition = request.form.get('condition', '')
            address = request.form.get('address', '').strip()
            description = request.form.get('description', '').strip()
            categories = ['Mobile Phone', 'Laptop/Computer', 'Battery', 'TV/Monitor', 'Charger/Cable', 'Other']
            conditions = ['Working', 'Damaged', 'Not Working']
            try:
                qty = int(quantity)
            except ValueError:
                qty = 0
            if not item_name or category not in categories or condition not in conditions or not address or qty < 1 or qty > 100:
                flash('Please check the form. Quantity must be between 1 and 100.', 'danger')
                return render_template('report.html')
            new_report = Report(item_name=item_name, category=category, quantity=qty, condition=condition,
                               address=address, description=description, user_id=session['user_id'])
            db.session.add(new_report)
            db.session.commit()
            flash('Your e-waste report was submitted successfully.', 'success')
            return redirect(url_for('dashboard'))
        return render_template('report.html')

    @app.route('/admin/report/<int:report_id>/status', methods=['POST'])
    @login_required
    @admin_required
    def update_status(report_id):
        record = db.session.get(Report, report_id)
        if not record:
            flash('Report not found.', 'danger')
            return redirect(url_for('dashboard'))
        allowed = ['Submitted', 'Scheduled', 'Collected', 'Recycled']
        new_status = request.form.get('status')
        if new_status not in allowed:
            flash('Invalid status selected.', 'danger')
        else:
            record.status = new_status
            db.session.commit()
            flash(f'Report #{record.id} status updated to {new_status}.', 'success')
        return redirect(url_for('dashboard'))

    @app.cli.command('create-admin')
    def create_admin():
        """Create or promote the default demo administrator."""
        email = os.environ.get('ADMIN_EMAIL', 'admin@ecotrace.local')
        password = os.environ.get('ADMIN_PASSWORD', 'Admin12345')
        user = User.query.filter_by(email=email).first()
        if not user:
            user = User(name='EcoTrace Admin', email=email, password_hash=generate_password_hash(password), role='admin')
            db.session.add(user)
        else:
            user.role = 'admin'
        db.session.commit()
        print(f'Admin ready: {email}')

    with app.app_context():
        db.create_all()

    return app

app = create_app()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
