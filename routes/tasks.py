from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from routes.auth import login_required, role_required
from models import Task, User, Skill, TaskDependency, Block, Event, TechnicianSkill
from extensions import db
from datetime import datetime
import json

tasks_bp = Blueprint('tasks', __name__)

def log_unauthorized_attempt(task_id, attempted_action, reason):
    user_id = session.get('user_id')
    role = session.get('role')
    event = Event(
        task_id=task_id,
        event_type='UnauthorizedActionAttempt',
        actor_user_id=user_id,
        payload_json=json.dumps({
            'attempted_action': attempted_action,
            'role': role,
            'reason': reason
        })
    )
    db.session.add(event)
    db.session.commit()

def check_tech_execution_permission(task, action):
    user_id = session.get('user_id')
    role = session.get('role')
    
    if role != 'tech':
        log_unauthorized_attempt(task.id, action, f'{role} cannot perform execution actions')
        return False, f'Only technicians can {action} tasks'
    
    if task.assigned_to != user_id:
        log_unauthorized_attempt(task.id, action, 'Not assigned to this task')
        return False, 'You are not assigned to this task'
    
    return True, None

def check_lead_permission(task, action):
    user_id = session.get('user_id')
    role = session.get('role')
    
    if role != 'lead':
        log_unauthorized_attempt(task.id, action, f'{role} cannot perform lead actions')
        return False, f'Only build leads can {action}'
    
    if task.created_by != user_id:
        log_unauthorized_attempt(task.id, action, 'Not the task creator')
        return False, 'You can only manage tasks you created'
    
    return True, None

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
    
    anomaly = request.args.get('anomaly')
    if anomaly == 'true':
        query = query.filter_by(timing_anomaly_flag=True)
    
    tasks = query.order_by(Task.ready_at.desc()).all()
    
    leads = User.query.filter_by(role='lead').all() if role in ['admin', 'manager'] else []
    techs = User.query.filter_by(role='tech').all() if role in ['admin', 'manager', 'lead'] else []
    workflows = ['Network', 'Optical', 'Rack', 'Power', 'Security']
    statuses = ['New', 'Ready', 'In Progress', 'Blocked', 'Completed', 'Rework', 'Closed']
    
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
    techs = User.query.filter_by(role='tech').all()
    
    return render_template('tasks/detail.html', task=task, skill=skill, events=events, techs=techs)

@tasks_bp.route('/tasks/<int:task_id>/start', methods=['POST'])
@login_required
def start_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    allowed, error = check_tech_execution_permission(task, 'start')
    if not allowed:
        flash(error, 'error')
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
    task.evaluate_process_compliance()
    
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
    
    allowed, error = check_tech_execution_permission(task, 'block')
    if not allowed:
        flash(error, 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    task.status = 'Blocked'
    
    block = Block(task_id=task_id, blocked_reason=reason)
    db.session.add(block)
    
    event = Event(task_id=task_id, event_type='Blocked', actor_user_id=user_id,
                 payload_json=json.dumps({'reason': reason}))
    db.session.add(event)
    db.session.commit()
    
    flash('Task blocked', 'warning')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/resume-from-rework', methods=['POST'])
@login_required
def resume_from_rework(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    allowed, error = check_tech_execution_permission(task, 'resume from rework')
    if not allowed:
        flash(error, 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    if task.status != 'Rework':
        flash('Task is not in rework status', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    task.status = 'In Progress'
    task.started_at = datetime.utcnow()
    
    event = Event(task_id=task_id, event_type='ReworkStarted', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    flash('Rework started', 'success')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/unblock', methods=['POST'])
@login_required
def unblock_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    allowed, error = check_tech_execution_permission(task, 'resume')
    if not allowed:
        flash(error, 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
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
    
    allowed, error = check_tech_execution_permission(task, 'complete')
    if not allowed:
        flash(error, 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    task.status = 'Completed'
    task.completed_at = datetime.utcnow()
    task.evaluate_process_compliance()
    
    event = Event(task_id=task_id, event_type='Completed', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    flash('Task completed', 'success')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/accept', methods=['POST'])
@login_required
def accept_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    allowed, error = check_lead_permission(task, 'accept completed work')
    if not allowed:
        flash(error, 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    if task.status != 'Completed':
        flash('Can only accept completed tasks', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    task.status = 'Closed'
    task.accepted_at = datetime.utcnow()
    task.evaluate_process_compliance()
    
    event = Event(task_id=task_id, event_type='Accepted', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    flash('Task accepted and closed', 'success')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/reopen', methods=['POST'])
@login_required
def reopen_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    reason = request.form.get('reason', '')
    
    allowed, error = check_lead_permission(task, 'reopen tasks')
    if not allowed:
        flash(error, 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    if not reason:
        flash('Reason is required to reopen a task', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    if task.status not in ['Completed', 'Closed']:
        flash('Can only reopen completed or accepted tasks', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    task.status = 'Rework'
    task.reopened_count += 1
    task.completed_at = None
    task.accepted_at = None
    
    event = Event(task_id=task_id, event_type='Reopened', actor_user_id=user_id,
                 payload_json=json.dumps({'reason': reason}))
    db.session.add(event)
    db.session.commit()
    
    flash('Task reopened for rework', 'warning')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/override', methods=['POST'])
@login_required
def override_dependency(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    comment = request.form.get('comment', '')
    
    allowed, error = check_lead_permission(task, 'approve dependency overrides')
    if not allowed:
        flash(error, 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    if not comment:
        flash('Comment is required for dependency override', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    task.dependency_gate_passed = True
    
    for dep in task.dependencies:
        if not dep.is_met:
            dep.is_met = True
            dep.met_at = datetime.utcnow()
    
    event = Event(task_id=task_id, event_type='DependencyOverrideApproved', actor_user_id=user_id,
                 payload_json=json.dumps({'comment': comment}))
    db.session.add(event)
    db.session.commit()
    
    flash('Dependencies overridden with approval', 'warning')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/<int:task_id>/reassign', methods=['POST'])
@login_required
def reassign_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    new_tech_id = request.form.get('tech_id', type=int)
    
    allowed, error = check_lead_permission(task, 'reassign tasks')
    if not allowed:
        flash(error, 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    if not new_tech_id:
        flash('Must select a technician to reassign to', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    new_tech = User.query.filter_by(id=new_tech_id, role='tech').first()
    if not new_tech:
        flash('Invalid technician selected', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    if new_tech.get_active_task_count() >= 3:
        flash(f'{new_tech.full_name} already has 3 active tasks (WIP limit)', 'error')
        return redirect(url_for('tasks.task_detail', task_id=task_id))
    
    old_tech_id = task.assigned_to
    task.assigned_to = new_tech_id
    
    event = Event(task_id=task_id, event_type='Reassigned', actor_user_id=user_id,
                 payload_json=json.dumps({
                     'from_tech_id': old_tech_id,
                     'to_tech_id': new_tech_id
                 }))
    db.session.add(event)
    db.session.commit()
    
    flash(f'Task reassigned to {new_tech.full_name}', 'success')
    return redirect(url_for('tasks.task_detail', task_id=task_id))

@tasks_bp.route('/tasks/create', methods=['GET', 'POST'])
@login_required
@role_required('lead')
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
