from flask import Blueprint, jsonify, request, session
from routes.auth import login_required
from models import Task, User, Block, Event
from extensions import db
from datetime import datetime
import json

task_api_bp = Blueprint('task_api', __name__, url_prefix='/task')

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

def check_technician_permission(task, action):
    user_id = session.get('user_id')
    role = session.get('role')
    
    if role != 'tech':
        return False, f'Only technicians can {action}'
    
    if task.assigned_to != user_id:
        return False, 'You are not assigned to this task'
    
    return True, None

def get_tech_wip_count(user_id):
    return Task.query.filter(
        Task.assigned_to == user_id,
        Task.status.in_(['In Progress', 'Blocked', 'Rework'])
    ).count()

@task_api_bp.route('/<int:task_id>/start', methods=['POST'])
@login_required
def api_start_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    allowed, error = check_technician_permission(task, 'start work')
    if not allowed:
        log_unauthorized_attempt(task_id, 'start', error)
        return jsonify({'success': False, 'error': error}), 403
    
    if task.status not in ['Ready', 'Rework']:
        return jsonify({'success': False, 'error': f'Cannot start task in {task.status} status'}), 400
    
    wip_count = get_tech_wip_count(user_id)
    if wip_count >= 3:
        return jsonify({'success': False, 'error': 'WIP limit reached (3 active tasks maximum)'}), 400
    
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
        return jsonify({
            'success': False, 
            'error': 'Cannot start task: dependencies not met. Please contact your Build Lead for override approval.'
        }), 400
    
    task.status = 'In Progress'
    task.started_at = datetime.utcnow()
    task.evaluate_process_compliance()
    
    event = Event(task_id=task_id, event_type='Started', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Task started successfully', 'new_status': 'In Progress'})

@task_api_bp.route('/<int:task_id>/block', methods=['POST'])
@login_required
def api_block_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    allowed, error = check_technician_permission(task, 'block task')
    if not allowed:
        log_unauthorized_attempt(task_id, 'block', error)
        return jsonify({'success': False, 'error': error}), 403
    
    if task.status != 'In Progress':
        return jsonify({'success': False, 'error': 'Can only block tasks that are In Progress'}), 400
    
    data = request.get_json() or {}
    reason = data.get('reason', 'Unknown')
    
    valid_reasons = ['Access', 'Config', 'WaitingOnOtherTeam', 'Parts', 'ValidationFail', 'Other']
    if reason not in valid_reasons:
        return jsonify({'success': False, 'error': f'Invalid block reason. Must be one of: {", ".join(valid_reasons)}'}), 400
    
    task.status = 'Blocked'
    
    block = Block(task_id=task_id, blocked_reason=reason, blocked_start=datetime.utcnow())
    db.session.add(block)
    
    event = Event(task_id=task_id, event_type='Blocked', actor_user_id=user_id,
                 payload_json=json.dumps({'reason': reason}))
    db.session.add(event)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Task blocked', 'new_status': 'Blocked'})

@task_api_bp.route('/<int:task_id>/resume', methods=['POST'])
@login_required
def api_resume_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    allowed, error = check_technician_permission(task, 'resume work')
    if not allowed:
        log_unauthorized_attempt(task_id, 'resume', error)
        return jsonify({'success': False, 'error': error}), 403
    
    if task.status != 'Blocked':
        return jsonify({'success': False, 'error': 'Can only resume tasks that are Blocked'}), 400
    
    active_block = Block.query.filter_by(task_id=task_id, blocked_end=None).first()
    if active_block:
        active_block.blocked_end = datetime.utcnow()
    
    task.status = 'In Progress'
    
    event = Event(task_id=task_id, event_type='Resumed', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Work resumed', 'new_status': 'In Progress'})

@task_api_bp.route('/<int:task_id>/complete', methods=['POST'])
@login_required
def api_complete_task(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    
    allowed, error = check_technician_permission(task, 'complete task')
    if not allowed:
        log_unauthorized_attempt(task_id, 'complete', error)
        return jsonify({'success': False, 'error': error}), 403
    
    if task.status != 'In Progress':
        return jsonify({'success': False, 'error': 'Can only complete tasks that are In Progress'}), 400
    
    task.status = 'Completed'
    task.completed_at = datetime.utcnow()
    task.evaluate_process_compliance()
    
    event = Event(task_id=task_id, event_type='Completed', actor_user_id=user_id)
    db.session.add(event)
    db.session.commit()
    
    return jsonify({
        'success': True, 
        'message': 'Task completed. Awaiting Build Lead acceptance.',
        'new_status': 'Completed'
    })

@task_api_bp.route('/<int:task_id>/status', methods=['GET'])
@login_required
def api_task_status(task_id):
    task = Task.query.get_or_404(task_id)
    user_id = session.get('user_id')
    role = session.get('role')
    
    is_assigned = task.assigned_to == user_id
    wip_count = get_tech_wip_count(user_id) if role == 'tech' else 0
    
    can_start = (
        role == 'tech' and 
        is_assigned and 
        task.status in ['Ready', 'Rework'] and
        wip_count < 3 and
        task.dependency_gate_passed
    )
    
    can_block = role == 'tech' and is_assigned and task.status == 'In Progress'
    can_resume = role == 'tech' and is_assigned and task.status == 'Blocked'
    can_complete = role == 'tech' and is_assigned and task.status == 'In Progress'
    
    return jsonify({
        'task_id': task.id,
        'status': task.status,
        'dependency_gate_passed': task.dependency_gate_passed,
        'is_assigned': is_assigned,
        'wip_count': wip_count,
        'actions': {
            'can_start': can_start,
            'can_block': can_block,
            'can_resume': can_resume,
            'can_complete': can_complete
        }
    })
