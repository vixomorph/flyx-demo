from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from routes.auth import login_required, role_required
from models import Task, User, Skill, TaskDependency, Block, Event
from extensions import db
from datetime import datetime
import json

tasks_bp = Blueprint('tasks', __name__)

@tasks_bp.route('/tasks')
@login_required
def task_list():
    role = session.get('role')
    user_id = session.get('user_id')
    
    query = Task.query
    
    if role == 'lead':
        query = query.filter_by(created_by=user_id)
    elif role == 'tech':
        query = query.filter_by(assigned_to=user_id)
    
    workflow = request.args.get('workflow')
    status = request.args.get('status')
    lead_id = request.args.get('lead_id', type=int)
    tech_id = request.args.get('tech_id', type=int)
    violation = request.args.get('violation')
    
    if workflow:
        query = query.filter_by(workflow_type=workflow)
    if status:
        query = query.filter_by(status=status)
    if lead_id and role in ['admin', 'manager']:
        query = query.filter_by(created_by=lead_id)
    if tech_id and role in ['admin', 'manager']:
        query = query.filter_by(assigned_to=tech_id)
    if violation == 'true':
        query = query.filter_by(dependency_violation=True)
    
    tasks = query.order_by(Task.ready_at.desc()).all()
    
    leads = User.query.filter_by(role='lead').all() if role in ['admin', 'manager'] else []
    techs = User.query.filter_by(role='tech').all() if role in ['admin', 'manager'] else []
    workflows = ['Network', 'Optical', 'Rack', 'Power', 'Security']
    statuses = ['New', 'Ready', 'In Progress', 'Blocked', 'Done', 'Rework', 'Closed']
    
    return render_template('tasks/list.html',
                         tasks=tasks,
                         leads=leads,
                         techs=techs,
                         workflows=workflows,
                         statuses=statuses)

@tasks_bp.route('/tasks/<int:task_id>')
@login_required
def task_detail(task_id):
    task = Task.query.get_or_404(task_id)
    skill = Skill.query.get(task.skill_required)
    events = Event.query.filter_by(task_id=task_id).order_by(Event.event_time.desc()).all()
    
    return render_template('tasks/detail.html', task=task, skill=skill, events=events)

@tasks_bp.route('/tasks/<int:task_id>/start', methods=['POST'])
@login_required
def start_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    if task.assigned_to != user_id and session.get('role') not in ['admin', 'manager']:
        flash('You are not assigned to this task', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    if not task.dependency_gate_passed or not task.check_dependencies_met():
        task.dependency_violation = True
        event = Event(
            task_id=task_id,
            event_type='DependencyViolation',
            actor_user_id=user_id,
            payload_json=json.dumps({'attempted_action': 'start'})
        )
        db.session.add(event)
        db.session.commit()
        flash('Cannot start task: dependencies not met. Violation recorded.', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    task.status = 'In Progress'
    task.started_at = datetime.utcnow()
    
    event = Event(task_id=task_id, event_type='Started', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    flash('Task started successfully', 'success')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/block', methods=['POST'])
@login_required
def block_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    reason = request.form.get('reason', 'Unknown')
    
    task.status = 'Blocked'
    
    block = Block(task_id=task_id, blocked_reason=reason)
    db.session.add(block)
    
    if reason == 'ValidationFail':
        task.status = 'Rework'
        task.reopened_count += 1
        event = Event(task_id=task_id, event_type='Reopened', actor_user_id=user_id,
                     payload_json=json.dumps({'reason': 'ValidationFail'}))
        db.session.add(event)
    
    event = Event(task_id=task_id, event_type='Blocked', actor_user_id=user_id,
                 payload_json=json.dumps({'reason': reason}))
    db.session.add(event)
    db.session.commit()
    
    flash('Task blocked', 'warning')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/unblock', methods=['POST'])
@login_required
def unblock_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    active_block = Block.query.filter_by(task_id=task_id, blocked_end=None).first()
    if active_block:
        active_block.blocked_end = datetime.utcnow()
    
    task.status = 'In Progress'
    
    event = Event(task_id=task_id, event_type='Unblocked', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    flash('Task unblocked', 'success')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/complete', methods=['POST'])
@login_required
def complete_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    task.status = 'Done'
    task.completed_at = datetime.utcnow()
    
    event = Event(task_id=task_id, event_type='Completed', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    flash('Task completed', 'success')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/accept', methods=['POST'])
@login_required
@role_required('admin', 'manager', 'lead')
def accept_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    task.status = 'Closed'
    task.accepted_at = datetime.utcnow()
    
    event = Event(task_id=task_id, event_type='Accepted', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    flash('Task accepted and closed', 'success')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/reopen', methods=['POST'])
@login_required
@role_required('admin', 'manager')
def reopen_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    comment = request.form.get('comment', '')
    
    task.status = 'Rework'
    task.reopened_count += 1
    task.completed_at = None
    task.accepted_at = None
    
    event = Event(task_id=task_id, event_type='Reopened', actor_user_id=user_id,
                 payload_json=json.dumps({'comment': comment}))
    db.session.add(event)
    db.session.commit()
    
    flash('Task reopened for rework', 'warning')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/override', methods=['POST'])
@login_required
@role_required('admin', 'manager')
def override_dependency(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    comment = request.form.get('comment', '')
    
    if not comment:
        flash('Comment is required for dependency override', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    task.dependency_gate_passed = True
    
    for dep in task.dependencies:
        if not dep.is_met:
            dep.is_met = True
            dep.met_at = datetime.utcnow()
    
    event = Event(task_id=task_id, event_type='DependencyViolation', actor_user_id=user_id,
                 payload_json=json.dumps({'action': 'override', 'comment': comment}))
    db.session.add(event)
    db.session.commit()
    
    flash('Dependencies overridden', 'warning')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/create', methods=['GET', 'POST'])
@login_required
@role_required('admin', 'manager', 'lead')
def create_task():
    if request.method == 'POST':
        user_id = session.get('user_id')
        
        skill = Skill.query.get(request.form.get('skill_required'))
        
        task = Task(
            created_by=user_id,
            workflow_type=request.form.get('workflow_type'),
            skill_required=int(request.form.get('skill_required')),
            complexity_level=int(request.form.get('complexity_level')),
            site=request.form.get('site'),
            room=request.form.get('room'),
            notes=request.form.get('notes'),
            status='Ready',
            ready_at=datetime.utcnow()
        )
        db.session.add(task)
        db.session.flush()
        
        event = Event(task_id=task.id, event_type='Created', actor_user_id=user_id)
        db.session.add(event)
        event = Event(task_id=task.id, event_type='Ready', actor_user_id=user_id)
        db.session.add(event)
        
        db.session.commit()
        flash('Task created successfully', 'success')
        return redirect(url_for('tasks.task_list'))
    
    skills = Skill.query.all()
    workflows = ['Network', 'Optical', 'Rack', 'Power', 'Security']
    sites = ['DC-East', 'DC-West', 'DC-Central']
    rooms = ['Room-A', 'Room-B']
    
    return render_template('tasks/create.html', skills=skills, workflows=workflows, sites=sites, rooms=rooms)
