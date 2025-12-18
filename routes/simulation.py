from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from routes.auth import login_required, role_required
from models import Task, User, Skill, TaskDependency, Block, Event, TechnicianSkill
from extensions import db
from datetime import datetime, timedelta
import random
import json

simulation_bp = Blueprint('simulation', __name__)

@simulation_bp.route('/simulation')
@login_required
@role_required('admin', 'manager')
def simulation_control():
    task_count = Task.query.count()
    ready_tasks = Task.query.filter_by(status='Ready').count()
    in_progress = Task.query.filter_by(status='In Progress').count()
    blocked = Task.query.filter_by(status='Blocked').count()
    completed = Task.query.filter_by(status='Completed').count()
    closed = Task.query.filter_by(status='Closed').count()
    rework = Task.query.filter_by(status='Rework').count()
    
    anomaly_count = Task.query.filter_by(timing_anomaly_flag=True).count()
    
    return render_template('simulation/control.html',
                         task_count=task_count,
                         ready_tasks=ready_tasks,
                         in_progress=in_progress,
                         blocked=blocked,
                         completed=completed,
                         closed=closed,
                         rework=rework,
                         anomaly_count=anomaly_count)

@simulation_bp.route('/simulation/generate-demand', methods=['POST'])
@login_required
@role_required('admin', 'manager')
def generate_demand():
    user_id = session.get('user_id')
    
    leads = User.query.filter_by(role='lead').all()
    selected_leads = random.sample(leads, 10)
    
    skills = Skill.query.all()
    skills_by_category = {}
    for skill in skills:
        if skill.category not in skills_by_category:
            skills_by_category[skill.category] = []
        skills_by_category[skill.category].append(skill)
    
    sites = ['DC-East', 'DC-West', 'DC-Central']
    rooms = ['Room-A', 'Room-B']
    dependency_types = ['Access', 'Config', 'PriorWork', 'Approval', 'Parts']
    dependency_names = {
        'Access': ['Badge Access', 'Security Clearance', 'Room Access'],
        'Config': ['Network Config', 'VLAN Setup', 'IP Assignment'],
        'PriorWork': ['Rack Install Complete', 'Power Available', 'Cabling Done'],
        'Approval': ['Change Approval', 'Safety Sign-off', 'Manager Approval'],
        'Parts': ['Server Delivered', 'Cables Available', 'Connectors Ready']
    }
    
    complexity_weights = [1, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 5]
    
    tasks_per_lead = [5] * 10
    
    now = datetime.utcnow()
    
    for i, lead in enumerate(selected_leads):
        for j in range(tasks_per_lead[i]):
            workflow = random.choice(list(skills_by_category.keys()))
            skill = random.choice(skills_by_category[workflow])
            complexity = random.choice(complexity_weights)
            
            ready_at = now - timedelta(days=random.uniform(0, 7), hours=random.uniform(0, 24))
            
            task = Task(
                created_by=lead.id,
                workflow_type=workflow,
                skill_required=skill.id,
                complexity_level=complexity,
                site=random.choice(sites),
                room=random.choice(rooms),
                status='Ready',
                ready_at=ready_at,
                dependency_gate_passed=False
            )
            db.session.add(task)
            db.session.flush()
            
            num_deps = random.randint(2, 5)
            dep_types = random.sample(dependency_types, min(num_deps, len(dependency_types)))
            
            has_required = False
            for dep_type in dep_types:
                dep_name = random.choice(dependency_names[dep_type])
                is_required = not has_required or random.random() < 0.3
                if is_required:
                    has_required = True
                
                is_met = random.random() < 0.7
                
                dep = TaskDependency(
                    task_id=task.id,
                    dependency_name=dep_name,
                    dependency_type=dep_type,
                    is_required=is_required,
                    is_met=is_met,
                    met_at=ready_at if is_met else None
                )
                db.session.add(dep)
            
            if task.check_dependencies_met():
                task.dependency_gate_passed = True
            
            event = Event(task_id=task.id, event_type='Created', actor_user_id=lead.id, event_time=ready_at)
            db.session.add(event)
            event = Event(task_id=task.id, event_type='Ready', actor_user_id=lead.id, event_time=ready_at)
            db.session.add(event)
    
    db.session.commit()
    
    run_assignment_engine()
    
    flash('Generated 50 task demands and ran assignment engine', 'success')
    return redirect(url_for('simulation.simulation_control'))

def run_assignment_engine():
    ready_tasks = Task.query.filter(
        Task.status == 'Ready',
        Task.assigned_to == None,
        Task.dependency_gate_passed == True
    ).all()
    
    for task in ready_tasks:
        qualified_techs = db.session.query(User, TechnicianSkill).join(
            TechnicianSkill, User.id == TechnicianSkill.user_id
        ).filter(
            User.role == 'tech',
            TechnicianSkill.skill_id == task.skill_required,
            TechnicianSkill.proficiency_level >= task.complexity_level
        ).all()
        
        candidates = []
        for user, tech_skill in qualified_techs:
            active_count = user.get_active_task_count()
            if active_count >= 3:
                continue
            
            days_since_used = 999
            if tech_skill.last_used_date:
                days_since_used = (datetime.utcnow() - tech_skill.last_used_date).days
            
            recency_score = 1 if days_since_used <= 30 else 0
            
            score = (tech_skill.proficiency_level * 10) + ((3 - active_count) * 5) + recency_score
            
            candidates.append((user, score, tech_skill))
        
        if candidates:
            candidates.sort(key=lambda x: x[1], reverse=True)
            best_tech = candidates[0][0]
            task.assigned_to = best_tech.id
            
            event = Event(
                task_id=task.id,
                event_type='Reassigned',
                payload_json=json.dumps({'assigned_to': best_tech.id})
            )
            db.session.add(event)
        else:
            task.needs_escalation = True
    
    db.session.commit()

@simulation_bp.route('/simulation/run-execution', methods=['POST'])
@login_required
@role_required('admin', 'manager')
def run_execution():
    user_id = session.get('user_id')
    blocked_reasons = ['Access', 'Config', 'WaitingOnOtherTeam', 'Parts', 'ValidationFail', 'Unknown']
    
    now = datetime.utcnow()
    
    for day in range(7):
        day_offset = 6 - day
        
        ready_tasks = Task.query.filter(
            Task.status == 'Ready',
            Task.assigned_to != None,
            Task.dependency_gate_passed == True
        ).all()
        
        for task in ready_tasks[:int(len(ready_tasks) * 0.6)]:
            task.status = 'In Progress'
            if task.ready_at:
                task.started_at = task.ready_at + timedelta(hours=random.uniform(0.5, 4))
            else:
                task.started_at = now - timedelta(days=day_offset, hours=-random.uniform(0, 8))
            
            task.evaluate_process_compliance()
            
            event = Event(task_id=task.id, event_type='Started', 
                         event_time=task.started_at, actor_user_id=task.assigned_to)
            db.session.add(event)
        
        db.session.commit()
        
        in_progress = Task.query.filter_by(status='In Progress').all()
        to_block = random.sample(in_progress, int(len(in_progress) * 0.25)) if in_progress else []
        
        for task in to_block:
            reason = random.choice(blocked_reasons)
            if task.started_at:
                block_time = task.started_at + timedelta(hours=random.uniform(0.5, 2))
            else:
                block_time = now - timedelta(days=day_offset) + timedelta(hours=random.uniform(0, 12))
            
            task.status = 'Blocked'
            block = Block(task_id=task.id, blocked_reason=reason, blocked_start=block_time)
            db.session.add(block)
            
            if reason == 'ValidationFail':
                task.status = 'Rework'
                task.reopened_count += 1
                event = Event(task_id=task.id, event_type='Reopened', 
                             event_time=block_time, actor_user_id=task.assigned_to,
                             payload_json=json.dumps({'reason': 'ValidationFail'}))
                db.session.add(event)
            
            event = Event(task_id=task.id, event_type='Blocked', 
                         event_time=block_time, actor_user_id=task.assigned_to,
                         payload_json=json.dumps({'reason': reason}))
            db.session.add(event)
        
        db.session.commit()
        
        blocked_tasks = Block.query.filter_by(blocked_end=None).all()
        for block in blocked_tasks:
            if random.random() < 0.6:
                unblock_hours = random.uniform(4, 16)
                block.blocked_end = block.blocked_start + timedelta(hours=unblock_hours)
                
                task = Task.query.get(block.task_id)
                if task.status == 'Blocked':
                    task.status = 'In Progress'
                
                event = Event(task_id=block.task_id, event_type='Unblocked', 
                             event_time=block.blocked_end, actor_user_id=task.assigned_to)
                db.session.add(event)
        
        db.session.commit()
        
        workable = Task.query.filter(Task.status.in_(['In Progress', 'Rework'])).all()
        to_complete = random.sample(workable, int(len(workable) * 0.4)) if workable else []
        
        for task in to_complete:
            if task.started_at:
                complete_time = task.started_at + timedelta(hours=random.uniform(2, 8))
            else:
                complete_time = now - timedelta(days=day_offset) + timedelta(hours=random.uniform(6, 20))
            
            if complete_time > now:
                complete_time = now - timedelta(hours=random.uniform(1, 4))
            
            task.status = 'Completed'
            task.completed_at = complete_time
            
            task.evaluate_process_compliance()
            
            event = Event(task_id=task.id, event_type='Completed', 
                         event_time=complete_time, actor_user_id=task.assigned_to)
            db.session.add(event)
        
        db.session.commit()
        
        completed_tasks = Task.query.filter_by(status='Completed').all()
        for task in completed_tasks:
            if task.completed_at and random.random() < 0.7:
                accept_lag = timedelta(hours=random.uniform(2, 12))
                accept_time = task.completed_at + accept_lag
                
                if accept_time > now:
                    accept_time = now
                
                task.status = 'Closed'
                task.accepted_at = accept_time
                
                task.evaluate_process_compliance()
                
                event = Event(task_id=task.id, event_type='Accepted', 
                             event_time=accept_time, actor_user_id=task.created_by)
                db.session.add(event)
        
        db.session.commit()
        
        closed_tasks = Task.query.filter_by(status='Closed').all()
        to_reopen = random.sample(closed_tasks, int(len(closed_tasks) * 0.08)) if closed_tasks else []
        
        for task in to_reopen:
            reopen_time = task.accepted_at + timedelta(hours=random.uniform(1, 4)) if task.accepted_at else day_start
            task.status = 'Rework'
            task.reopened_count += 1
            task.completed_at = None
            task.accepted_at = None
            
            event = Event(task_id=task.id, event_type='Reopened', 
                         event_time=reopen_time, actor_user_id=task.created_by,
                         payload_json=json.dumps({'reason': 'quality_issue'}))
            db.session.add(event)
        
        db.session.commit()
    
    flash('Simulated 7 days of execution', 'success')
    return redirect(url_for('simulation.simulation_control'))

@simulation_bp.route('/simulation/reset', methods=['POST'])
@login_required
@role_required('admin')
def reset_data():
    Event.query.delete()
    Block.query.delete()
    TaskDependency.query.delete()
    Task.query.delete()
    db.session.commit()
    
    flash('All task data has been reset', 'warning')
    return redirect(url_for('simulation.simulation_control'))
