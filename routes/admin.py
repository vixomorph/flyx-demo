from flask import Blueprint, render_template, request, redirect, url_for, flash
from routes.auth import login_required, role_required
from models import User
from extensions import db

admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/admin/users')
@login_required
@role_required('admin')
def user_list():
    users = User.query.order_by(User.role, User.username).all()
    
    stats = {
        'admin': User.query.filter_by(role='admin').count(),
        'manager': User.query.filter_by(role='manager').count(),
        'lead': User.query.filter_by(role='lead').count(),
        'tech': User.query.filter_by(role='tech').count()
    }
    
    return render_template('admin/users.html', users=users, stats=stats)

@admin_bp.route('/admin/users/<int:user_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    
    if request.method == 'POST':
        user.full_name = request.form.get('full_name')
        user.role = request.form.get('role')
        
        new_password = request.form.get('new_password')
        if new_password:
            user.set_password(new_password)
        
        db.session.commit()
        flash('User updated successfully', 'success')
        return redirect(url_for('admin.user_list'))
    
    return render_template('admin/edit_user.html', user=user)

@admin_bp.route('/admin/users/create', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def create_user():
    if request.method == 'POST':
        username = request.form.get('username')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'error')
            return redirect(url_for('admin.create_user'))
        
        user = User(
            username=username,
            full_name=request.form.get('full_name'),
            role=request.form.get('role')
        )
        user.set_password(request.form.get('password'))
        
        db.session.add(user)
        db.session.commit()
        
        flash('User created successfully', 'success')
        return redirect(url_for('admin.user_list'))
    
    return render_template('admin/create_user.html')
